#!/usr/bin/env python3
"""Lab inventory collector: receives package reports from laptops and answers "who has what".

Run it as a service:   python collector.py serve
Manage computers:      python collector.py enroll WIN11-01     (prints a token ONCE)
                       python collector.py revoke WIN11-01
Ask questions:         python collector.py who-has lab-good [--version 1.0.0] [--history]
                       python collector.py stale --hours 1
                       python collector.py pythons [--json]        (every Python interpreter, with its version)
                       python collector.py flagged
                       python collector.py history WIN11-01
                       python collector.py summary

Design (see docs/07-inventory.md):
  * Only POST /report accepts data. Nothing is readable over the network; questions are asked on the server.
  * Each computer has its own token. Only the SHA-256 of the token is stored, so a stolen database does not
    give anyone the ability to post as a laptop.
  * A report must come from the computer its token belongs to, and must be NEWER than the last one (replay).
  * The server writes its own clock. The laptop's clock is only used to order reports.
  * A report that says its scan was incomplete adds things but never marks anything as removed:
    a broken scan must not look like "everything was uninstalled".
  * Standard library only, so it needs no packages from anywhere.
"""
import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import traceback
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB_PATH = os.environ.get("INVENTORY_DB", "/data/inventory.db")
MAX_BODY = 5_000_000
MAX_ITEMS = 20_000
MAX_FUTURE = timedelta(minutes=10)
POLICY_PATH = os.environ.get("INVENTORY_POLICY", "/app/python-policy.json")
VERSION_RE = re.compile(r"^\d+\.\d+(\.\d+)?")
INSTALLER_NAMES = {"uv", "uvx", "poetry", "pipenv", "pdm", "conda", "hatch", "pipx"}
# Where a package lives. Policy (guide 6): packages go in a virtual environment ("venv") only.
LOCATIONS = ("", "venv", "global", "user-site", "other")
OUTSIDE_VENV = ("global", "user-site", "other")
# Python's own tooling sits in the global folder on every install; it is not a policy breach.
BASELINE_GLOBAL = {"pip", "setuptools", "wheel"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS computers(
  name TEXT PRIMARY KEY, token_hash TEXT NOT NULL, enrolled_at TEXT NOT NULL,
  last_seen TEXT, last_sent_at TEXT, revoked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS installed(
  computer TEXT NOT NULL, kind TEXT NOT NULL, user TEXT NOT NULL, name TEXT NOT NULL,
  version TEXT NOT NULL, path TEXT NOT NULL, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  removed_at TEXT, location TEXT NOT NULL DEFAULT '', PRIMARY KEY(computer, kind, user, name, version, path));
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, computer TEXT NOT NULL, event TEXT NOT NULL,
  kind TEXT NOT NULL, user TEXT NOT NULL, name TEXT NOT NULL, version TEXT NOT NULL, path TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT, computer TEXT NOT NULL, received_at TEXT NOT NULL,
  sent_at TEXT NOT NULL, source_ip TEXT, item_count INTEGER NOT NULL, scan_complete INTEGER NOT NULL, note TEXT);
"""


class Reject(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


def utcnow():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def norm_name(name):
    """PEP 503: case and - _ . are all the same, so 'Lab_Vuln' is 'lab-vuln'."""
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def norm_computer(name):
    return name.strip().upper()


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def connect(path=None):
    con = sqlite3.connect(path or DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    # Databases created before the "location" column existed (the lab's first run) get it added in place.
    if "location" not in {r["name"] for r in con.execute("PRAGMA table_info(installed)")}:
        with con:
            con.execute("ALTER TABLE installed ADD COLUMN location TEXT NOT NULL DEFAULT ''")
    return con


# ---------------------------------------------------------------- enrolment
def enroll(con, computer, now=None):
    """Create or rotate a computer's token. Returns the token, which is never stored."""
    computer = norm_computer(computer)
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{0,14}", computer):
        raise ValueError("computer names are 1-15 letters, digits or hyphens (Windows NetBIOS rule)")
    token = secrets.token_urlsafe(32)
    t = iso(now or utcnow())
    with con:
        con.execute(
            "INSERT INTO computers(name, token_hash, enrolled_at, revoked) VALUES(?,?,?,0) "
            "ON CONFLICT(name) DO UPDATE SET token_hash=excluded.token_hash, enrolled_at=excluded.enrolled_at, revoked=0",
            (computer, hash_token(token), t))
    return token


def revoke(con, computer):
    with con:
        n = con.execute("UPDATE computers SET revoked=1 WHERE name=?", (norm_computer(computer),)).rowcount
    return n == 1


# ---------------------------------------------------------------- receiving
def authenticate(con, token):
    h = hash_token(token)
    found = None
    for row in con.execute("SELECT * FROM computers"):      # compare against all, so timing is the same
        if hmac.compare_digest(row["token_hash"], h):
            found = row
    return found


def clean_item(item):
    if not isinstance(item, dict):
        raise Reject(400, "each item must be an object")
    kind = item.get("kind", "package")
    if kind not in ("package", "installer", "interpreter", "pymanager"):
        raise Reject(400, "item kind must be 'package', 'installer', 'interpreter' or 'pymanager'")
    out = {"kind": kind}
    for field in ("user", "name", "version", "path"):
        value = item.get(field, "")
        if not isinstance(value, str) or len(value) > 1000:
            raise Reject(400, f"bad value for {field}")
        out[field] = value.strip()
    if not out["name"]:
        raise Reject(400, "an item has no name")
    out["name"] = norm_name(out["name"]) if kind == "package" else out["name"].lower()
    if kind in ("interpreter", "pymanager") and not VERSION_RE.match(out["version"]):
        raise Reject(400, "an interpreter or manager needs a version such as 3.13.1 (or 3.13)")
    out["user"] = out["user"] or "(system)"
    location = item.get("location", "")
    if location not in LOCATIONS:
        raise Reject(400, "location must be one of: " + ", ".join(l or "(empty)" for l in LOCATIONS))
    out["location"] = location
    return out


def ingest(con, token, body, source_ip="", now=None):
    now = now or utcnow()
    comp = authenticate(con, token)
    if comp is None:
        raise Reject(401, "unknown or missing token")
    if comp["revoked"]:
        raise Reject(403, "this computer has been revoked")
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        raise Reject(400, "body is not JSON")
    if not isinstance(data, dict):
        raise Reject(400, "body must be a JSON object")
    if norm_computer(str(data.get("computer", ""))) != comp["name"]:
        raise Reject(403, "this token belongs to a different computer")
    try:
        sent = parse_time(str(data["sent_at"]))
    except (KeyError, ValueError):
        raise Reject(400, "sent_at must look like 2026-12-16T17:05:00Z")
    if sent > now + MAX_FUTURE:
        raise Reject(400, "sent_at is in the future")
    if comp["last_sent_at"] and iso(sent) <= comp["last_sent_at"]:
        raise Reject(409, "not newer than the last report (replay, or the clock went backwards)")
    items = data.get("items")
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise Reject(400, "items must be a list of at most %d entries" % MAX_ITEMS)
    complete = data.get("scan_complete") is True
    note = str(data.get("note", ""))[:500]
    clean = [clean_item(i) for i in items]
    keys = {(i["kind"], i["user"], i["name"], i["version"], i["path"]) for i in clean}
    where = {(i["kind"], i["user"], i["name"], i["version"], i["path"]): i["location"] for i in clean}
    name, t = comp["name"], iso(now)

    with con:
        cols = "kind,user,name,version,path"
        active = {tuple(r) for r in con.execute(
            f"SELECT {cols} FROM installed WHERE computer=? AND removed_at IS NULL", (name,))}
        known = {tuple(r) for r in con.execute(f"SELECT {cols} FROM installed WHERE computer=?", (name,))}
        for k in keys:
            if k in known:
                con.execute("UPDATE installed SET last_seen=?, removed_at=NULL, location=? WHERE computer=? AND kind=? "
                            "AND user=? AND name=? AND version=? AND path=?", (t, where[k], name, *k))
            else:
                con.execute("INSERT INTO installed(computer,kind,user,name,version,path,first_seen,last_seen,location) "
                            "VALUES(?,?,?,?,?,?,?,?,?)", (name, *k, t, t, where[k]))
        added = keys - active
        for k in added:
            con.execute("INSERT INTO events(at,computer,event,kind,user,name,version,path) VALUES(?,?,?,?,?,?,?,?)",
                        (t, name, "added", *k))
        removed = set()
        if complete:                                        # an incomplete scan must never remove anything
            removed = active - keys
            for k in removed:
                con.execute("UPDATE installed SET removed_at=? WHERE computer=? AND kind=? AND user=? "
                            "AND name=? AND version=? AND path=?", (t, name, *k))
                con.execute("INSERT INTO events(at,computer,event,kind,user,name,version,path) "
                            "VALUES(?,?,?,?,?,?,?,?)", (t, name, "removed", *k))
        con.execute("INSERT INTO reports(computer,received_at,sent_at,source_ip,item_count,scan_complete,note) "
                    "VALUES(?,?,?,?,?,?,?)", (name, t, iso(sent), source_ip, len(keys), 1 if complete else 0, note))
        con.execute("UPDATE computers SET last_seen=?, last_sent_at=? WHERE name=?", (t, iso(sent), name))
    return {"ok": True, "computer": name, "items": len(keys), "added": len(added),
            "removed": len(removed), "scan_complete": complete}


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "LabCollector"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True})
        else:
            self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        if self.path != "/report":
            return self._send(404, {"ok": False, "error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_BODY:
            return self._send(413, {"ok": False, "error": "body missing or too large"})
        body = self.rfile.read(length)
        auth = self.headers.get("Authorization", "")
        token = auth[7:].strip() if auth.startswith("Bearer ") else ""
        ip = self.headers.get("X-Forwarded-For", "").split(",")[0].strip() or self.client_address[0]
        try:
            con = connect()
            try:
                result = ingest(con, token, body, ip)
            finally:
                con.close()
            code = 200
        except Reject as r:
            code, result = r.code, {"ok": False, "error": r.msg}
        except Exception:
            traceback.print_exc()
            code, result = 500, {"ok": False, "error": "server error"}
        print(f"{iso(utcnow())} {ip} {code} {result.get('computer', '-')} {result.get('error', 'ok')}", flush=True)
        self._send(code, result)


def serve(port):
    connect().close()
    print(f"collector listening on :{port}, database {DB_PATH}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


# ---------------------------------------------------------------- questions
def emit(rows, headers, as_json=False):
    """Print rows as a table, or as JSON (a list of objects) for other programs such as the response tool."""
    if as_json:
        out = [dict(zip(headers, (r[h] for h in headers) if hasattr(r, "keys") else r)) for r in rows]
        print(json.dumps(out))
    else:
        show(rows, headers)


def show(rows, headers):
    rows = [[r[h] for h in headers] if isinstance(r, dict) else r for r in rows]
    rows = [["" if c is None else str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(headers)]
    print("  ".join(h.ljust(w) for h, w in zip(headers, widths)))
    for r in rows:
        print("  ".join(c.ljust(w) for c, w in zip(r, widths)))
    if not rows:
        print("(none)")


def who_has(con, name, version=None, history=False):
    sql = ("SELECT computer,user,name,version,path,first_seen,last_seen,removed_at FROM installed "
           "WHERE kind IN ('package','interpreter') AND name=?")
    args = [norm_name(name)]
    if version:
        sql += " AND version=?"
        args.append(version)
    if not history:
        sql += " AND removed_at IS NULL"
    return con.execute(sql + " ORDER BY computer,user,version", args).fetchall()


def stale(con, hours, now=None):
    """Every enrolled computer is OK, STALE or UNKNOWN (never reported). Silence is never 'clean'."""
    now = now or utcnow()
    out = []
    for r in con.execute("SELECT name,last_seen,revoked FROM computers ORDER BY name"):
        if r["revoked"]:
            out.append((r["name"], "REVOKED", r["last_seen"] or "-"))
        elif not r["last_seen"]:
            out.append((r["name"], "UNKNOWN (never reported)", "-"))
        elif parse_time(r["last_seen"]) < now - timedelta(hours=hours):
            out.append((r["name"], "STALE", r["last_seen"]))
        else:
            out.append((r["name"], "OK", r["last_seen"]))
    return out


def load_policy(path=None):
    """Python version policy (a JSON file next to this program). Missing file = no version rules, not an error."""
    path = path or POLICY_PATH
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3])


def python_problems(version, policy, today):
    """Reasons this interpreter version is out of policy. Only what the policy file says; nothing is guessed."""
    if not policy:
        return []
    parts = vtuple(version)
    line = f"{parts[0]}.{parts[1]}"
    reasons = []
    eol = policy.get("end_of_life", {}).get(line)
    if eol and today.strftime("%Y-%m-%d") >= eol:
        reasons.append(f"Python {line} is end-of-life (since {eol}): no more security fixes")
    approved = policy.get("approved_lines")
    if approved and line not in approved:
        reasons.append(f"Python {line} is not an approved line ({', '.join(approved)})")
    minimum = policy.get("minimum", {}).get(line)
    if minimum and len(parts) == 3 and parts < vtuple(minimum):
        reasons.append(f"Python {version} is below the minimum patch {minimum}")
    return reasons


def py_type(kind, version, location):
    """What sort of Python-related thing is this row?
       manager     = the Python install manager (its python.exe carries the MANAGER's version, such as 25.x, not a Python version)
       venv        = a virtual environment, and which Python built it
       interpreter = a Python itself (global or in a user's folder)"""
    if kind == "pymanager" or vtuple(version)[0] != 3:
        return "manager"
    return "venv" if location == "venv" else "interpreter"


def pythons(con):
    rows = con.execute("SELECT computer,user,kind,version,location,path,first_seen FROM installed "
                       "WHERE kind IN ('interpreter','pymanager') AND removed_at IS NULL "
                       "ORDER BY computer,user,version,path").fetchall()
    return [{"computer": r["computer"], "user": r["user"], "type": py_type(r["kind"], r["version"], r["location"]),
             "version": r["version"], "location": r["location"], "path": r["path"], "first_seen": r["first_seen"]}
            for r in rows]


def flagged(con, policy=None, today=None):
    """Out-of-policy things on laptops right now, each with the reason:
       * an unsupported installer (uv, conda, poetry, ...), as a file or as a package;
       * a package that is NOT in a virtual environment (global or user folder), except Python's own tooling;
       * a Python interpreter that the version policy (python-policy.json) says is not acceptable."""
    policy = load_policy() if policy is None else policy
    today = today or utcnow()
    rows = con.execute(
        "SELECT computer,user,kind,name,version,path,first_seen,location FROM installed "
        "WHERE removed_at IS NULL ORDER BY computer,user,name").fetchall()
    out = []
    for r in rows:
        if r["kind"] == "pymanager" or (r["kind"] == "interpreter" and vtuple(r["version"])[0] != 3):
            continue                       # a manager's own version number is not a Python version: no version policy applies
        if r["kind"] == "interpreter":
            reason = "; ".join(python_problems(r["version"], policy, today))
            if not reason:
                continue
        elif r["kind"] == "installer" or r["name"] in INSTALLER_NAMES:
            reason = "unsupported installer"
        elif r["kind"] == "package" and r["location"] in OUTSIDE_VENV and r["name"] not in BASELINE_GLOBAL:
            reason = "package outside a venv (" + r["location"] + ")"
        else:
            continue
        out.append({"computer": r["computer"], "user": r["user"], "reason": reason, "name": r["name"],
                    "version": r["version"], "path": r["path"], "first_seen": r["first_seen"]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8090)
    sub.add_parser("enroll").add_argument("computer")
    sub.add_parser("revoke").add_argument("computer")
    w = sub.add_parser("who-has"); w.add_argument("name"); w.add_argument("--version"); w.add_argument("--history", action="store_true"); w.add_argument("--json", action="store_true")
    t = sub.add_parser("stale"); t.add_argument("--hours", type=float, default=1.0); t.add_argument("--json", action="store_true")
    py = sub.add_parser("pythons"); py.add_argument("--json", action="store_true")
    sub.add_parser("flagged")
    sub.add_parser("history").add_argument("computer")
    sub.add_parser("summary")
    a = ap.parse_args(argv)

    if a.cmd == "serve":
        serve(a.port)
        return 0
    con = connect()
    if a.cmd == "enroll":
        try:
            token = enroll(con, a.computer)
        except ValueError as err:
            print(f"Not enrolled: {err}")
            return 1
        print(f"Enrolled {norm_computer(a.computer)}. Token (shown once, never stored):\n{token}")
    elif a.cmd == "revoke":
        print("revoked" if revoke(con, a.computer) else "no such computer")
    elif a.cmd == "who-has":
        emit(who_has(con, a.name, a.version, a.history),
             ["computer", "user", "name", "version", "path", "first_seen", "last_seen", "removed_at"], a.json)
    elif a.cmd == "stale":
        emit(stale(con, a.hours), ["computer", "state", "last_seen"], a.json)
    elif a.cmd == "pythons":
        emit(pythons(con), ["computer", "user", "type", "version", "location", "path", "first_seen"], a.json)
    elif a.cmd == "flagged":
        show(flagged(con), ["computer", "user", "reason", "name", "version", "path", "first_seen"])
    elif a.cmd == "history":
        show(con.execute("SELECT at,event,user,kind,name,version FROM events WHERE computer=? ORDER BY id DESC LIMIT 50",
                         (norm_computer(a.computer),)).fetchall(), ["at", "event", "user", "kind", "name", "version"])
    elif a.cmd == "summary":
        show(con.execute(
            "SELECT c.name, c.last_seen, (SELECT COUNT(*) FROM installed i WHERE i.computer=c.name AND i.removed_at IS NULL), "
            "(SELECT scan_complete FROM reports r WHERE r.computer=c.name ORDER BY id DESC LIMIT 1), c.revoked "
            "FROM computers c ORDER BY c.name").fetchall(),
            ["computer", "last_seen", "items_now", "last_scan_complete", "revoked"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
