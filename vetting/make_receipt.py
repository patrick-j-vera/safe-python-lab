"""Write a receipt for one wheel. Standard library only (Python 3.11+).

Usage: python make_receipt.py WHEEL DECISION "REASON" [--evaluation evaluation.json]
                              [--out receipt.json] [--override "who approved and why"]

DECISION is pass, reject, review or hold. If it differs from what evaluate.py suggested, you
must give --override: every exception is recorded with its reason.
"""
import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path


def tool_version(cmd: str) -> str:
    try:
        out = subprocess.run([cmd, "--version"], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        sys.exit(f"Cannot run '{cmd} --version'. Is the tools environment active? (source ~/vet/bin/activate)")
    return out.strip().splitlines()[0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("wheel", type=Path)
    ap.add_argument("decision", choices=["pass", "reject", "review", "hold"])
    ap.add_argument("reason")
    ap.add_argument("--evaluation", type=Path, default=Path("evaluation.json"))
    ap.add_argument("--out", type=Path, default=Path("receipt.json"))
    ap.add_argument("--override")
    args = ap.parse_args()

    try:
        evaluation = json.loads(args.evaluation.read_text())
    except (OSError, ValueError):
        sys.exit(f"No usable {args.evaluation}. Run scripts/vet-request.sh first: a receipt needs evidence.")
    if args.decision != evaluation["overall"] and not args.override:
        sys.exit(f"The checks suggest '{evaluation['overall']}' but you chose '{args.decision}'. "
                 "To record an exception, add --override \"who approved it, and why\".")
    info = evaluation["wheels"].get(args.wheel.name)
    if info is None:
        sys.exit(f"{args.wheel.name} is not in the evaluation. Was it downloaded by the same run?")

    with zipfile.ZipFile(args.wheel) as z:
        meta = z.read(next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))).decode()
    fields = dict(l.split(": ", 1) for l in meta.splitlines() if ": " in l)
    receipt = {
        "package": fields.get("Name", "unknown"), "version": fields.get("Version", "unknown"),
        "file": args.wheel.name, "sha256": hashlib.sha256(args.wheel.read_bytes()).hexdigest(),
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "policy_version": evaluation["policy_version"],
        "tools": {"osv-scanner": tool_version("osv-scanner"), "guarddog": tool_version("guarddog")},
        "results": {"checks": evaluation["checks"], **info},
        "suggested": evaluation["overall"], "decision": args.decision, "reason": args.reason,
    }
    if args.override:
        receipt["override"] = args.override
    args.out.write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"Wrote {args.out}: {args.decision} ({args.wheel.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
