#!/usr/bin/env python3
"""Lab response tool: when a package turns out to be bad, find who has it, tell them, and escalate.

Run on lab-server as labadmin (standard library only, Python 3.11+):

  respond.py open --package lab-vuln --versions 2.0.0 --class vulnerable --safe-version 3.0.0 --advisory LAB-2026-0002
  respond.py show [CASE]            what is going on (all open cases, or one)
  respond.py tick                   move the escalation ladder forward (run it every hour)
  respond.py verify [CASE]          re-read the inventory and mark holders whose copy is gone as fixed
  respond.py claim CASE USER "I removed it"    record a person's claim (a claim is NOT a fix)
  respond.py ack CASE USER CODE     record that a person received a notice (the code is in their notice)
  respond.py decide CASE USER isolate|wait --by NAME --reason "..."   the security manager's decision
  respond.py exception CASE USER --signed-by MANAGER --reason "..." --until 2027-01-15T00:00:00Z   pause escalation (manager only)
  respond.py chase                  computers that have not reported (they cannot be verified)
  respond.py check-log              prove the Nexus log can be read and understood

Add  --now 2026-12-18T09:00:00Z  to any command to run with a simulated clock. Everything written then
is marked SIMULATED, so a demonstration can never be mistaken for a real incident.

Design (see docs/08-response.md):
  * Classes: notice (no risk, tell people), vulnerable (ladder 0/24/48/72 h), malicious (ladder skipped).
  * Who is told: only people who have a flagged version installed now (inventory) or downloaded it
    (repository log). Everyone else receives nothing.
  * A claim is not a fix. Only a later inventory scan that no longer shows the version closes it.
  * Hour 72 is a DECISION REQUEST for a person. This tool never isolates a laptop.
  * Notices are written as files in the outbox. A real organisation would send email; the logic is the same.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone

try:
    import tomllib
except ImportError:                      # Python older than 3.11
    tomllib = None

HOME = os.path.expanduser("~")
BASE = os.environ.get("RESPOND_HOME", os.path.join(HOME, "respond"))
DB_PATH = os.environ.get("RESPOND_DB", os.path.join(BASE, "respond.db"))
OUTBOX = os.environ.get("RESPOND_OUTBOX", os.path.join(BASE, "outbox"))
PEOPLE_PATH = os.environ.get("RESPOND_PEOPLE", os.path.join(BASE, "people.toml"))
INV = os.environ.get("RESPOND_INV", os.path.join(HOME, "bin", "inv"))
COMPOSE = os.environ.get("RESPOND_COMPOSE", os.path.join(HOME, "lab", "compose.yaml"))

CLASSES = ("notice", "vulnerable", "malicious")
# Escalation ladder for "vulnerable": hours after the case opens, and what happens.
LADDER = ((0, "notice"), (24, "manager"), (48, "formal"), (72, "decision"))
FORMAT = "%Y-%m-%dT%H:%M:%SZ"

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases(
  id TEXT PRIMARY KEY, package TEXT NOT NULL, versions TEXT NOT NULL, class TEXT NOT NULL, advisory TEXT,
  safe_version TEXT, opened_at TEXT NOT NULL, simulated INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open');
CREATE TABLE IF NOT EXISTS holders(
  case_id TEXT NOT NULL, user TEXT NOT NULL, computers TEXT, paths TEXT, found TEXT, source TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open', fixed_at TEXT, PRIMARY KEY(case_id, user));
CREATE TABLE IF NOT EXISTS notices(
  case_id TEXT NOT NULL, user TEXT NOT NULL, step TEXT NOT NULL, at TEXT NOT NULL, simulated INTEGER NOT NULL,
  file TEXT NOT NULL, code_hash TEXT, acked_at TEXT, PRIMARY KEY(case_id, user, step));
CREATE TABLE IF NOT EXISTS claims(
  case_id TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL, simulated INTEGER NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions(
  case_id TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL, simulated INTEGER NOT NULL,
  by TEXT NOT NULL, choice TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(case_id, user));
CREATE TABLE IF NOT EXISTS exceptions(
  case_id TEXT NOT NULL, user TEXT NOT NULL, at TEXT NOT NULL, simulated INTEGER NOT NULL,
  signed_by TEXT NOT NULL, reason TEXT NOT NULL, until TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, simulated INTEGER NOT NULL, case_id TEXT, event TEXT NOT NULL, detail TEXT);
"""


# ---------------------------------------------------------------- small helpers
def utcnow():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime(FORMAT)


def parse_time(text):
    return datetime.strptime(text, FORMAT).replace(tzinfo=timezone.utc)


def version_match(version, patterns):
    """Exact, or a pattern such as 3.10.* (every 3.10 patch release)."""
    return any(fnmatch.fnmatchcase(version, p) for p in patterns)


def norm_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def hash_code(code):
    return hashlib.sha256(code.encode()).hexdigest()


class Clock:
    """The real clock, or a simulated one. Anything written under a simulated clock is marked as such."""
    def __init__(self, now_text=None):
        self.simulated = bool(now_text)
        self.now = parse_time(now_text) if now_text else utcnow()


def connect(path=None):
    path = path or DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def log(con, clk, case_id, event, detail=""):
    con.execute("INSERT INTO log(at, simulated, case_id, event, detail) VALUES(?,?,?,?,?)",
                (iso(clk.now), int(clk.simulated), case_id, event, detail))


# ---------------------------------------------------------------- people
def load_people(path=None):
    path = path or PEOPLE_PATH
    if not os.path.exists(path):
        return {"users": {}, "security_manager": {"name": "Security Manager", "email": ""}}
    if tomllib is None:
        raise SystemExit("Python 3.11 or newer is needed to read people.toml")
    with open(path, "rb") as f:
        data = tomllib.load(f)
    return {"users": {k.lower(): v for k, v in data.get("users", {}).items()},
            "security_manager": data.get("roles", {}).get("security_manager", {"name": "Security Manager", "email": ""})}


def person(people, user):
    p = people["users"].get(user.lower(), {})
    return {"user": user, "name": p.get("name", user), "email": p.get("email", ""), "manager": p.get("manager", "")}


# ---------------------------------------------------------------- data sources
DOWNLOAD_LINE = re.compile(r'^(?P<ip>\S+) \S+ (?P<user>\S+) \[(?P<time>[^\]]+)\] "(?P<method>[A-Z]+) (?P<path>\S+)[^"]*" (?P<status>\d{3})')


def parse_download(line, package, versions):
    """Return {'user','ip','time','file'} if the line is a successful download of an affected file."""
    m = DOWNLOAD_LINE.match(line)
    if not m or m["method"] != "GET" or m["status"] != "200" or m["user"] in ("-", ""):
        return None
    filename = m["path"].split("?")[0].rsplit("/", 1)[-1].lower()
    # Package names treat - _ . as the same character; versions must match exactly (2.0.0 is not 2.0.10).
    name_re = r"[-_.]+".join(re.escape(part) for part in re.split(r"[-_.]+", norm_name(package)))
    for v in versions:
        if re.match(rf"^{name_re}-{re.escape(v.lower())}(?:-|\.)", filename):
            return {"user": m["user"], "ip": m["ip"], "time": m["time"], "file": m["path"].rsplit("/", 1)[-1]}
    return None


class LiveSources:
    """Reads the inventory through the 'inv' helper and the repository log through docker. Read-only."""
    def _run(self, args):
        r = subprocess.run(args, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            raise SystemExit(f"command failed ({' '.join(args[:4])} ...): {r.stderr.strip()[:300]}")
        return r.stdout

    def installed(self, package):
        return json.loads(self._run([INV, "who-has", package, "--json"]) or "[]")

    def log_lines(self):
        out = self._run(["sudo", "docker", "compose", "-f", COMPOSE, "exec", "-T", "nexus", "cat", "/nexus-data/log/request.log"])
        return out.splitlines()

    def stale(self, hours):
        return json.loads(self._run([INV, "stale", "--hours", str(hours), "--json"]) or "[]")


def find_holders(src, package, versions):
    """People with an affected version installed now, or who downloaded one. Keyed by user."""
    found = {}
    for r in src.installed(package):
        if r.get("removed_at") or not version_match(r["version"], versions):
            continue
        h = found.setdefault(r["user"], {"computers": set(), "paths": set(), "versions": set(), "source": set()})
        h["computers"].add(r["computer"]); h["paths"].add(r["path"]); h["versions"].add(r["version"]); h["source"].add("installed")
    for line in src.log_lines():
        d = parse_download(line, package, versions)
        if d:
            h = found.setdefault(d["user"], {"computers": set(), "paths": set(), "versions": set(), "source": set()})
            h["source"].add("downloaded")
            h["computers"].add("(seen from " + d["ip"] + ")") if "installed" not in h["source"] else None
    return found


def still_has(src, package, versions, user):
    return any(r["user"] == user and not r.get("removed_at") and version_match(r["version"], versions) for r in src.installed(package))


# ---------------------------------------------------------------- notices
def write_notice(con, clk, case, user, step, to, cc, subject, body, code=None):
    d = os.path.join(OUTBOX, case["id"])
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{user}-{step}.txt")
    banner = "*** SIMULATED TIME: this is a demonstration, not a real incident ***\n" if clk.simulated else ""
    text = (f"{banner}To: {to}\nCc: {cc}\nSubject: {subject}\nSent: {iso(clk.now)}\n\n{body}\n")
    with open(path, "w") as f:
        f.write(text)
    con.execute("INSERT INTO notices(case_id,user,step,at,simulated,file,code_hash) VALUES(?,?,?,?,?,?,?)",
                (case["id"], user, step, iso(clk.now), int(clk.simulated), path, hash_code(code) if code else None))
    log(con, clk, case["id"], "notice", f"{step} -> {user}")
    return path


def holder_summary(h):
    return (f"  computers: {h['computers']}\n  where:     {h['paths']}\n  versions:  {h['found']}")


def make_notice(con, clk, case, holder, people, step, extra=""):
    pe = person(people, holder["user"])
    mgr = person(people, pe["manager"]) if pe["manager"] else None
    sec = people["security_manager"]
    versions = case["versions"]
    deadline = iso(parse_time(case["opened_at"]) + timedelta(hours=72))
    what = (f"{case['package']} {versions}" + (f" (advisory {case['advisory']})" if case["advisory"] else ""))
    where = f"Computers: {holder['computers']}\nFolders: {holder['paths']}\nVersions found: {holder['found']}"
    pkg, vers, safe = case["package"], case["versions"], case["safe_version"]
    if pkg == "python":
        fix = (f"Python {vers} is out of policy. Replace it with the approved Python"
               + (f" ({safe} or newer)" if safe else "") + " from the lab's approved source, then recreate EVERY virtual environment "
               "listed above with it (delete the folder, run: python -m venv .venv, reinstall from the approved index). A virtual "
               "environment keeps the Python it was created with, so upgrading Python in one place does NOT fix a venv that "
               f"points at the old one. The next scan must stop showing {vers}. If you cannot, your manager must send security a "
               "signed exception (a reason and an end date); without one, this escalates.")
    else:
        fix = (f"Remove {pkg} {vers} from EVERY folder listed above. In each virtual environment run: python -m pip uninstall {pkg}"
             + (f" and then, if you still need it, install the fixed version: python -m pip install {pkg}=={safe}" if safe else "")
             + f". Installing the fixed version in one place does NOT remove an old copy somewhere else, and the next scan must stop "
             f"showing {vers} before this is closed. If you cannot remove it, your manager must send security a signed exception "
             f"(a reason and an end date); without one, this escalates.")
    code = secrets.token_urlsafe(9)
    ack = f"To confirm you received this: respond.py ack {case['id']} {holder['user']} {code}   (receiving is not fixing)"
    cls = case["class"]
    if step == "notice" and cls == "malicious":
        subj = f"URGENT: {what} is malicious. Stop using it now"
        body = (f"{what} was found to be malicious.\n{where}\n\nDo not run anything that uses it. Do not delete files: security will "
                f"collect them.\nSecurity will contact you directly. {ack}")
    elif step == "notice":
        subj = f"Action needed by {deadline}: {what}"
        body = (f"A version of {what} that you have has a known problem.\n{where}\n\nWhat to do: {fix}\n"
                f"By when: {deadline}. Your manager is told at 24 hours if it is still there.\n{ack}") if cls == "vulnerable" else \
               (f"For your information: {what} has a bug that is not a security risk.\n{where}\n\nSuggested: {fix}\nNo deadline. {ack}")
    elif step == "manager":
        subj = f"{pe['name']} still has {what} (24 hours)"
        body = (f"{pe['name']} was told {iso(parse_time(case['opened_at']))} and still has it.\n{where}\n\nPlease make sure it is fixed. "
                f"Fix: {fix}\nIf nothing changes, a formal notice goes out at 48 hours.")
        return write_notice(con, clk, case, holder["user"], step, (mgr or {"email": sec["email"] or "security"})["email"] or (mgr or {"name": "manager"})["name"],
                            sec["email"] or "security", subj, body + ("\n(No manager on file: sent to security instead.)" if not mgr else ""))
    elif step == "formal":
        subj = f"FORMAL NOTICE: {what} (48 hours)"
        body = (f"This is a formal notice. You were told at the start and again through your manager.\n{where}\n\nFix: {fix}\n"
                f"At 72 hours the security manager decides whether to isolate the computer.\n{ack}")
        return write_notice(con, clk, case, holder["user"], step, pe["email"] or pe["name"], (mgr or {"email": ""})["email"] or "", subj, body, code), code
    elif step == "decision":
        subj = f"DECISION NEEDED: isolate {pe['name']}'s computer? ({what})"
        body = (f"{what} is still present after the whole ladder.\n{where}\n\n{extra}Decide with:\n"
                f"  respond.py decide {case['id']} {holder['user']} isolate|wait --by YOU --reason \"...\"\n"
                f"This tool never isolates a computer. To isolate the lab laptop yourself (YOUR PC, PowerShell):\n"
                f"  Get-VMNetworkAdapter -VMName win11-analyst | Disconnect-VMNetworkAdapter")
        return write_notice(con, clk, case, holder["user"], step, sec["email"] or sec["name"], "", subj, body)
    path = write_notice(con, clk, case, holder["user"], step, pe["email"] or pe["name"], (mgr or {"email": ""})["email"] or "", subj, body, code)
    return path, code


# ---------------------------------------------------------------- the commands
def next_case_id(con):
    n = con.execute("SELECT COUNT(*) FROM cases").fetchone()[0] + 1
    return f"C-{n:04d}"


def cmd_open(con, src, clk, a):
    people = load_people()
    versions = [v.strip() for v in a.versions.split(",") if v.strip()]
    if a.cls == "vulnerable" and not a.safe_version:
        raise SystemExit("a vulnerable case needs --safe-version so the notice can say what to do")
    cid = next_case_id(con)
    package = norm_name(a.package)
    with con:
        con.execute("INSERT INTO cases(id,package,versions,class,advisory,safe_version,opened_at,simulated) VALUES(?,?,?,?,?,?,?,?)",
                    (cid, package, ",".join(versions), a.cls, a.advisory or "", a.safe_version or "", iso(clk.now), int(clk.simulated)))
        case = dict(con.execute("SELECT * FROM cases WHERE id=?", (cid,)).fetchone())
        log(con, clk, cid, "opened", f"{package} {versions} class={a.cls}")
        found = find_holders(src, package, versions)
        for user, h in sorted(found.items()):
            con.execute("INSERT INTO holders(case_id,user,computers,paths,found,source) VALUES(?,?,?,?,?,?)",
                        (cid, user, ", ".join(sorted(h["computers"])), ", ".join(sorted(h["paths"])),
                         ", ".join(sorted(h["versions"])) or "(download only)", " + ".join(sorted(h["source"]))))
            holder = dict(con.execute("SELECT * FROM holders WHERE case_id=? AND user=?", (cid, user)).fetchone())
            make_notice(con, clk, case, holder, people, "notice")
            if a.cls == "malicious":
                log(con, clk, cid, "ladder skipped", "malicious: speed matters more than politeness")
                make_notice(con, clk, case, holder, people, "decision", "This case is malicious, so the ladder is skipped.\n\n")
        chase = [r for r in src.stale(24) if r["state"] != "OK"]
    print(f"Case {cid} opened{' (SIMULATED TIME)' if clk.simulated else ''}: {package} {','.join(versions)} [{a.cls}]")
    print(f"People told: {', '.join(sorted(found)) or 'nobody has it'}")
    for user, h in sorted(found.items()):
        print(f"  {user}: {' + '.join(sorted(h['source']))}")
    if chase:
        print("Not verified, chase these computers: " + ", ".join(f"{r['computer']} ({r['state']})" for r in chase))
    print(f"Notices are in {os.path.join(OUTBOX, cid)}")
    return 0


def open_cases(con, only=None):
    q = "SELECT * FROM cases WHERE status='open'" + (" AND id=?" if only else "")
    return [dict(r) for r in con.execute(q, (only,) if only else ())]


def verify_case(con, src, clk, case):
    """A fix is confirmed only by a later scan. Claims are recorded separately and never close anything."""
    versions = case["versions"].split(",")
    fixed = []
    silent = [x for x in src.stale(24) if x["state"] != "OK"]
    for h in con.execute("SELECT * FROM holders WHERE case_id=? AND status='open'", (case["id"],)).fetchall():
        if not still_has(src, case["package"], versions, h["user"]):
            if h["source"] == "downloaded" and silent:
                # They downloaded it but no scan shows it installed. While a computer is silent, the copy may be on it.
                log(con, clk, case["id"], "unverified", f"{h['user']}: downloaded, not seen installed, but "
                    + ", ".join(x["computer"] for x in silent) + " has not reported")
                continue
            con.execute("UPDATE holders SET status='fixed', fixed_at=? WHERE case_id=? AND user=?", (iso(clk.now), case["id"], h["user"]))
            log(con, clk, case["id"], "fixed", f"{h['user']}: the inventory no longer shows the version")
            fixed.append(h["user"])
    if con.execute("SELECT COUNT(*) FROM holders WHERE case_id=? AND status='open'", (case["id"],)).fetchone()[0] == 0:
        con.execute("UPDATE cases SET status='closed' WHERE id=?", (case["id"],))
        log(con, clk, case["id"], "closed", "every holder is fixed")
    return fixed


def cmd_verify(con, src, clk, a):
    with con:
        for case in open_cases(con, a.case):
            fixed = verify_case(con, src, clk, case)
            print(f"{case['id']}: confirmed fixed by the scan: {', '.join(fixed) or 'nobody new'}")
    return 0


def cmd_tick(con, src, clk, a):
    people = load_people()
    done = []
    with con:
        for case in open_cases(con):
            verify_case(con, src, clk, case)                    # people who already fixed it are never chased
            if con.execute("SELECT status FROM cases WHERE id=?", (case["id"],)).fetchone()[0] != "open":
                continue
            if case["class"] != "vulnerable":
                continue                                        # notice: no ladder. malicious: ladder skipped at opening
            elapsed = (clk.now - parse_time(case["opened_at"])).total_seconds() / 3600
            for h in con.execute("SELECT * FROM holders WHERE case_id=? AND status='open' ORDER BY user", (case["id"],)).fetchall():
                if active_exception(con, clk, case["id"], h["user"]):
                    continue                                    # a manager signed for this; recorded in the case
                for hours, step in LADDER[1:]:
                    if elapsed >= hours and not con.execute("SELECT 1 FROM notices WHERE case_id=? AND user=? AND step=?",
                                                            (case["id"], h["user"], step)).fetchone():
                        extra = ""
                        if step == "decision":
                            claims = con.execute("SELECT text FROM claims WHERE case_id=? AND user=?", (case["id"], h["user"])).fetchall()
                            acks = con.execute("SELECT step FROM notices WHERE case_id=? AND user=? AND acked_at IS NOT NULL", (case["id"], h["user"])).fetchall()
                            extra = (f"Claims on record: {[c['text'] for c in claims] or 'none'}. "
                                     f"Notices acknowledged: {[a['step'] for a in acks] or 'none'}. A claim is not a fix: the scan still shows the version.\n\n")
                        make_notice(con, clk, case, dict(h), people, step, extra)
                        done.append(f"{case['id']} {h['user']}: {step}")
    print("\n".join(done) if done else "Nothing to do.")
    return 0


def active_exception(con, clk, case_id, user):
    for e in con.execute("SELECT * FROM exceptions WHERE case_id=? AND user=? ORDER BY at DESC", (case_id, user)):
        if clk.now < parse_time(e["until"]):
            return e
    return None


def cmd_exception(con, src, clk, a):
    people = load_people()
    holder = con.execute("SELECT 1 FROM holders WHERE case_id=? AND user=?", (a.case, a.user)).fetchone()
    if not holder:
        print("That person is not a holder in this case.")
        return 1
    boss = person(people, a.user)["manager"]
    if not boss or a.signed_by.lower() != boss.lower():
        print(f"Refused: only {a.user}'s manager ({boss or 'none on file'}) can sign an exception.")
        return 1
    try:
        until = parse_time(a.until)
    except ValueError:
        print("--until must look like 2027-01-15T00:00:00Z")
        return 1
    if until <= clk.now:
        print("--until must be in the future.")
        return 1
    with con:
        con.execute("INSERT INTO exceptions(case_id,user,at,simulated,signed_by,reason,until) VALUES(?,?,?,?,?,?,?)",
                    (a.case, a.user, iso(clk.now), int(clk.simulated), a.signed_by, a.reason, a.until))
        log(con, clk, a.case, "exception", f"{a.signed_by} for {a.user} until {a.until}: {a.reason}")
    print(f"Recorded. Escalation for {a.user} pauses until {a.until}. The case stays open and the scan still counts the package.")
    return 0


def cmd_claim(con, src, clk, a):
    with con:
        con.execute("INSERT INTO claims(case_id,user,at,simulated,text) VALUES(?,?,?,?,?)", (a.case, a.user, iso(clk.now), int(clk.simulated), a.text))
        log(con, clk, a.case, "claim", f"{a.user}: {a.text}")
    print("Recorded as a claim. It closes nothing: the next scan decides.")
    return 0


def cmd_ack(con, src, clk, a):
    row = con.execute("SELECT step FROM notices WHERE case_id=? AND user=? AND code_hash=?", (a.case, a.user, hash_code(a.code))).fetchone()
    if not row:
        print("That code does not match a notice sent to this person for this case.")
        return 1
    with con:
        con.execute("UPDATE notices SET acked_at=? WHERE case_id=? AND user=? AND step=?", (iso(clk.now), a.case, a.user, row["step"]))
        log(con, clk, a.case, "ack", f"{a.user} received the {row['step']} notice")
    print(f"Recorded: {a.user} received the {row['step']} notice. (Receiving is not fixing.)")
    return 0


def cmd_decide(con, src, clk, a):
    if not con.execute("SELECT 1 FROM notices WHERE case_id=? AND user=? AND step='decision'", (a.case, a.user)).fetchone():
        print("No decision has been requested for this person yet.")
        return 1
    with con:
        con.execute("INSERT OR REPLACE INTO decisions(case_id,user,at,simulated,by,choice,reason) VALUES(?,?,?,?,?,?,?)",
                    (a.case, a.user, iso(clk.now), int(clk.simulated), a.by, a.choice, a.reason))
        log(con, clk, a.case, "decision", f"{a.by}: {a.choice} for {a.user}: {a.reason}")
    print(f"Recorded: {a.by} decided to {a.choice} for {a.user}. Nothing was changed on any computer.")
    return 0


def cmd_show(con, src, clk, a):
    rows = con.execute("SELECT * FROM cases" + (" WHERE id=?" if a.case else "") + " ORDER BY id", (a.case,) if a.case else ()).fetchall()
    for c in rows:
        print(f"{c['id']} [{c['status']}] {c['package']} {c['versions']} class={c['class']} opened {c['opened_at']}{' (SIMULATED)' if c['simulated'] else ''}")
        for h in con.execute("SELECT * FROM holders WHERE case_id=? ORDER BY user", (c["id"],)):
            steps = [r["step"] + ("*" if r["acked_at"] else "") for r in con.execute("SELECT step, acked_at FROM notices WHERE case_id=? AND user=? ORDER BY at", (c["id"], h["user"]))]
            d = con.execute("SELECT choice, by FROM decisions WHERE case_id=? AND user=?", (c["id"], h["user"])).fetchone()
            cl = con.execute("SELECT COUNT(*) FROM claims WHERE case_id=? AND user=?", (c["id"], h["user"])).fetchone()[0]
            print(f"   {h['user']:<14} {h['status']:<6} via {h['source']:<22} notices: {', '.join(steps) or '-'}"
                  + (f"  claims: {cl}" if cl else "") + (f"  DECISION: {d['choice']} by {d['by']}" if d else "")
                  + (lambda e: f"  EXCEPTION until {e['until']} signed by {e['signed_by']}" if e else "")(active_exception(con, clk, c["id"], h["user"])))
    if not rows:
        print("No cases.")
    print("(* = acknowledged)")
    return 0


def cmd_chase(con, src, clk, a):
    rows = [r for r in src.stale(a.hours) if r["state"] != "OK"]
    for r in rows:
        print(f"{r['computer']:<16} {r['state']:<26} last seen {r['last_seen']}")
    if not rows:
        print("Every computer has reported recently.")
    return 0


def cmd_check_log(con, src, clk, a):
    lines = src.log_lines()
    parsed = [DOWNLOAD_LINE.match(l) for l in lines]
    ok = [m for m in parsed if m]
    print(f"{len(lines)} lines in the repository log; {len(ok)} understood by this tool.")
    for m in ok[-3:]:
        print(f"  e.g. user={m['user']} ip={m['ip']} {m['method']} {m['path'][:70]} -> {m['status']}")
    if lines and not ok:
        print("None understood: the log format differs. Send the first lines (no passwords are in them) so the pattern can be fixed.")
        return 1
    return 0


def main(argv=None, src=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--now", help="simulate the clock, e.g. 2026-12-18T09:00:00Z")
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("open"); o.add_argument("--package", required=True); o.add_argument("--versions", required=True)
    o.add_argument("--class", dest="cls", choices=CLASSES, required=True); o.add_argument("--safe-version"); o.add_argument("--advisory")
    sub.add_parser("tick")
    v = sub.add_parser("verify"); v.add_argument("case", nargs="?")
    s = sub.add_parser("show"); s.add_argument("case", nargs="?")
    c = sub.add_parser("claim"); c.add_argument("case"); c.add_argument("user"); c.add_argument("text")
    k = sub.add_parser("ack"); k.add_argument("case"); k.add_argument("user"); k.add_argument("code")
    d = sub.add_parser("decide"); d.add_argument("case"); d.add_argument("user"); d.add_argument("choice", choices=("isolate", "wait"))
    d.add_argument("--by", required=True); d.add_argument("--reason", required=True)
    x = sub.add_parser("exception"); x.add_argument("case"); x.add_argument("user")
    x.add_argument("--signed-by", required=True); x.add_argument("--reason", required=True); x.add_argument("--until", required=True)
    h = sub.add_parser("chase"); h.add_argument("--hours", type=float, default=24)
    sub.add_parser("check-log")
    a = ap.parse_args(argv)
    clk = Clock(a.now)
    src = src or LiveSources()
    con = connect()
    fn = {"open": cmd_open, "tick": cmd_tick, "verify": cmd_verify, "show": cmd_show, "claim": cmd_claim, "ack": cmd_ack,
          "decide": cmd_decide, "exception": cmd_exception, "chase": cmd_chase, "check-log": cmd_check_log}[a.cmd]
    return fn(con, src, clk, a)


if __name__ == "__main__":
    sys.exit(main())
