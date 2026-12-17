"""Judge the evidence collected for one vetting request. Standard library only (Python 3.11+).

Usage: python evaluate.py WORKDIR [--metadata PATH] [--policy PATH]

It reads files that scripts/vet-request.sh left in WORKDIR, applies policy.toml, prints a table
and writes WORKDIR/evaluation.json. It never publishes or signs anything: a person decides.

Outcomes, strongest first: reject, hold, review, pass. Anything missing or unreadable counts
as an ERROR and holds the package: no result is not a pass ("fail closed").
Exit code: 0 pass, 10 review, 11 hold, 12 reject.
"""
import argparse
import datetime as dt
import json
import sys
import tomllib
import zipfile
from pathlib import Path

RANK = {"pass": 0, "review": 1, "hold": 2, "reject": 3}
EXIT = {"pass": 0, "review": 10, "hold": 11, "reject": 12}
HERE = Path(__file__).parent


class Report:
    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.overall = "pass"

    def add(self, check: str, status: str, detail: str, outcome: str = "pass") -> None:
        """status: OK, FLAG or ERROR. outcome is what a non-OK row asks for."""
        if status == "OK":
            outcome = "pass"
        self.rows.append({"check": check, "status": status, "detail": detail, "outcome": outcome})
        if RANK[outcome] > RANK[self.overall]:
            self.overall = outcome


def read_exit(path: Path) -> int | None:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError):
        return None


def wheel_facts(wheel: Path) -> dict:
    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
        meta_name = next((n for n in names if n.endswith(".dist-info/METADATA")), None)
        meta = z.read(meta_name).decode() if meta_name else ""
    license_id = "unknown"
    for line in meta.splitlines():
        if line.startswith(("License-Expression:", "License:")):
            license_id = line.split(":", 1)[1].strip() or "unknown"
            break
    return {"license": license_id, "pth": [n for n in names if n.endswith(".pth")]}


def judge(workdir: Path, metadata_path: Path, policy: dict, today: dt.date) -> tuple[Report, dict]:
    rep = Report()
    wheels_info: dict[str, dict] = {}

    code = read_exit(workdir / "denylist.exit")
    if code == 0:
        rep.add("Deny list", "OK", "no package on the list")
    elif code == 1:
        why = (workdir / "denylist.txt").read_text() if (workdir / "denylist.txt").exists() else ""
        denied = "; ".join(l for l in why.splitlines() if l.startswith("DENIED"))
        rep.add("Deny list", "FLAG", denied or "a package is denied", "reject")
    else:
        rep.add("Deny list", "ERROR", f"checker did not finish (exit {code})", "hold")

    code = read_exit(workdir / "osv.exit")
    osv_text = (workdir / "osv.txt").read_text(errors="replace") if (workdir / "osv.txt").exists() else ""
    # The scanner can print "could not load db" yet still exit 0. Never trust the exit code alone.
    broken = [m for m in ("could not load db", "unable to fetch OSV database", "error during extraction") if m in osv_text]
    if code in (0, 1) and broken:
        rep.add("Known flaws (OSV)", "ERROR", f"scanner reported '{broken[0]}' (exit {code}): the check did not really run", "hold")
    elif code == 0:
        rep.add("Known flaws (OSV)", "OK", "no advisories")
    elif code == 1:
        rep.add("Known flaws (OSV)", "FLAG", "advisory found: read osv.txt. CVSS 7.0+ or malware means reject", "review")
    else:
        rep.add("Known flaws (OSV)", "ERROR", f"scanner did not complete (exit {code}); read osv.txt", "hold")

    wheels = sorted((workdir / "staging").glob("*.whl"))
    if not wheels:
        rep.add("Downloaded files", "ERROR", "no wheel in staging/", "hold")
    try:
        uploaded = json.loads(metadata_path.read_text())
    except (OSError, ValueError):
        uploaded = None
        rep.add("Upload dates", "ERROR", f"cannot read {metadata_path}", "hold")

    for wheel in wheels:
        name = wheel.name
        try:
            facts = wheel_facts(wheel)
        except (OSError, zipfile.BadZipFile) as err:
            rep.add(f"{name}: readable", "ERROR", str(err), "hold")
            continue
        info = {"license": facts["license"], "pth_files": facts["pth"], "age_days": None, "behavior_issues": None}
        wheels_info[name] = info

        if uploaded is not None:
            if name not in uploaded:
                rep.add(f"{name}: age", "ERROR", "no upload date known", "hold")
            else:
                age = (today - dt.date.fromisoformat(uploaded[name])).days
                info["age_days"] = age
                if age < policy["min_age_days"]:
                    rep.add(f"{name}: age", "FLAG", f"{age} days old, minimum {policy['min_age_days']}", "hold")
                else:
                    rep.add(f"{name}: age", "OK", f"{age} days old")

        if facts["license"] in policy["allowed_licenses"]:
            rep.add(f"{name}: license", "OK", facts["license"])
        else:
            rep.add(f"{name}: license", "FLAG", f"{facts['license']} is not on the allowed list", "review")

        if facts["pth"]:
            rep.add(f"{name}: startup files", "FLAG", f"{', '.join(facts['pth'])} runs code at every Python start", "review")
        else:
            rep.add(f"{name}: startup files", "OK", "no .pth files")

        gd = workdir / "guarddog" / f"{name}.json"
        try:
            data = json.loads(gd.read_text())
            issues = data.get("issues")
            results = data.get("results") or {}
            found = issues if isinstance(issues, int) else sum(1 for v in results.values() if v)
            info["behavior_issues"] = found
            if found:
                rep.add(f"{name}: behavior (GuardDog)", "FLAG", f"{found} finding(s): {', '.join(k for k, v in results.items() if v)}", "review")
            else:
                rep.add(f"{name}: behavior (GuardDog)", "OK", "no findings")
        except (OSError, ValueError):
            rep.add(f"{name}: behavior (GuardDog)", "ERROR", "no usable result", "hold")
    return rep, wheels_info


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir", type=Path)
    ap.add_argument("--metadata", type=Path, default=Path.home() / "lab/fake-pypi/metadata.json")
    ap.add_argument("--policy", type=Path, default=HERE / "policy.toml")
    args = ap.parse_args()
    policy = tomllib.loads(args.policy.read_text())
    today = dt.datetime.now(dt.timezone.utc).date()
    rep, wheels = judge(args.workdir, args.metadata, policy, today)

    width = max((len(r["check"]) for r in rep.rows), default=10)
    for r in rep.rows:
        print(f"{r['status']:<5}  {r['check']:<{width}}  {r['detail']}")
    print(f"\nSuggested outcome: {rep.overall.upper()}  (policy version {policy['policy_version']})")
    (args.workdir / "evaluation.json").write_text(json.dumps(
        {"policy_version": policy["policy_version"], "overall": rep.overall,
         "checks": rep.rows, "wheels": wheels}, indent=2) + "\n")
    return EXIT[rep.overall]


if __name__ == "__main__":
    sys.exit(main())
