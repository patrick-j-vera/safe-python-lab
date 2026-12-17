#!/usr/bin/env python3
"""Tests for collector.py, using only fixtures (no network beyond localhost, no real laptop).
Run:  python3 -I inventory/test_collector.py
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import timedelta
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collector as c  # noqa: E402


def report(computer="WIN11-01", sent="2026-12-16T10:00:00Z", items=None, complete=True):
    return json.dumps({"computer": computer, "sent_at": sent, "scan_complete": complete, "items": items or []}).encode()


def pkg(name, version="1.0.0", user="brock", path=r"C:\Users\brock\p\.venv\Lib\site-packages", location=""):
    return {"kind": "package", "user": user, "name": name, "version": version, "path": path, "location": location}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "t.db")
        self.con = c.connect(self.db)
        self.token = c.enroll(self.con, "win11-01")
        self.now = c.parse_time("2026-12-16T10:30:00Z")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def send(self, body, token=None, now=None):
        return c.ingest(self.con, self.token if token is None else token, body, "10.10.10.50", now or self.now)

    def code(self, body, token=None):
        try:
            self.send(body, token)
        except c.Reject as r:
            return r.code
        return 200


class Auth(Base):
    def test_valid_report(self):
        self.assertEqual(self.send(report(items=[pkg("lab-good")]))["added"], 1)

    def test_token_is_not_stored(self):
        row = self.con.execute("SELECT token_hash FROM computers").fetchone()
        self.assertNotIn(self.token, row["token_hash"])
        self.assertEqual(row["token_hash"], c.hash_token(self.token))

    def test_wrong_and_missing_token(self):
        self.assertEqual(self.code(report(), token="nope"), 401)
        self.assertEqual(self.code(report(), token=""), 401)

    def test_other_computer_cannot_be_impersonated(self):
        other = c.enroll(self.con, "WIN11-02")
        self.assertEqual(self.code(report(computer="WIN11-01"), token=other), 403)

    def test_computer_name_is_case_insensitive(self):
        self.assertEqual(self.code(report(computer="win11-01")), 200)

    def test_revoked_computer(self):
        c.revoke(self.con, "WIN11-01")
        self.assertEqual(self.code(report()), 403)

    def test_rotating_a_token_kills_the_old_one(self):
        new = c.enroll(self.con, "WIN11-01")
        self.assertEqual(self.code(report(), token=self.token), 401)
        self.assertEqual(self.code(report(), token=new), 200)

    def test_bad_names(self):
        for bad in ("", "has space", "x" * 16, "a;b"):
            with self.assertRaises(ValueError):
                c.enroll(self.con, bad)


class Replay(Base):
    def test_same_report_twice_is_refused(self):
        self.assertEqual(self.code(report()), 200)
        self.assertEqual(self.code(report()), 409)

    def test_older_report_refused_newer_accepted(self):
        self.assertEqual(self.code(report(sent="2026-12-16T10:10:00Z")), 200)
        self.assertEqual(self.code(report(sent="2026-12-16T10:05:00Z")), 409)
        self.assertEqual(self.code(report(sent="2026-12-16T10:15:00Z")), 200)

    def test_future_timestamp_refused(self):
        self.assertEqual(self.code(report(sent="2026-12-16T12:00:00Z")), 400)

    def test_bad_inputs(self):
        self.assertEqual(self.code(b"not json"), 400)
        self.assertEqual(self.code(b"[]"), 400)
        self.assertEqual(self.code(json.dumps({"computer": "WIN11-01", "sent_at": "yesterday", "items": []}).encode()), 400)
        self.assertEqual(self.code(json.dumps({"computer": "WIN11-01", "sent_at": "2026-12-16T10:00:00Z", "items": "x"}).encode()), 400)
        self.assertEqual(self.code(report(items=[{"kind": "package", "name": ""}])), 400)
        self.assertEqual(self.code(report(items=[{"kind": "weird", "name": "x"}])), 400)


class Inventory(Base):
    def test_added_removed_history(self):
        self.send(report(sent="2026-12-16T10:00:00Z", items=[pkg("lab-good"), pkg("lab-vuln", "2.0.0")]),
                  now=c.parse_time("2026-12-16T10:01:00Z"))
        self.send(report(sent="2026-12-16T10:15:00Z", items=[pkg("lab-good")]), now=c.parse_time("2026-12-16T10:16:00Z"))
        now_rows = c.who_has(self.con, "lab-vuln")
        self.assertEqual(len(now_rows), 0)                       # current view: gone
        hist = c.who_has(self.con, "lab-vuln", history=True)     # history keeps who had it and when
        self.assertEqual(len(hist), 1)
        self.assertEqual(hist[0]["user"], "brock")
        self.assertEqual(hist[0]["first_seen"], "2026-12-16T10:01:00Z")
        self.assertEqual(hist[0]["removed_at"], "2026-12-16T10:16:00Z")

    def test_reinstall_comes_back(self):
        self.send(report(sent="2026-12-16T10:00:00Z", items=[pkg("lab-good")]))
        self.send(report(sent="2026-12-16T10:10:00Z", items=[]))
        self.assertEqual(len(c.who_has(self.con, "lab-good")), 0)
        self.send(report(sent="2026-12-16T10:20:00Z", items=[pkg("lab-good")]))
        self.assertEqual(len(c.who_has(self.con, "lab-good")), 1)
        events = [r["event"] for r in self.con.execute("SELECT event FROM events ORDER BY id")]
        self.assertEqual(events, ["added", "removed", "added"])

    def test_incomplete_scan_never_removes_anything(self):
        self.send(report(sent="2026-12-16T10:00:00Z", items=[pkg("lab-good")]))
        self.send(report(sent="2026-12-16T10:10:00Z", items=[], complete=False))
        self.assertEqual(len(c.who_has(self.con, "lab-good")), 1)
        self.send(report(sent="2026-12-16T10:20:00Z", items=[pkg("lab-vuln", "2.0.0")], complete=False))
        self.assertEqual(len(c.who_has(self.con, "lab-vuln")), 1)   # adds still count

    def test_missing_scan_complete_counts_as_incomplete(self):
        self.send(report(sent="2026-12-16T10:00:00Z", items=[pkg("lab-good")]))
        body = json.dumps({"computer": "WIN11-01", "sent_at": "2026-12-16T10:10:00Z", "items": []}).encode()
        self.send(body)
        self.assertEqual(len(c.who_has(self.con, "lab-good")), 1)

    def test_attribution_per_user_and_version(self):
        self.send(report(items=[pkg("lab-vuln", "2.0.0", "brock", r"C:\Users\brock\a"),
                                pkg("lab-vuln", "2.0.0", "rick", r"C:\Users\rick\b"),
                                pkg("lab-vuln", "1.0.0", "rick", r"C:\Users\rick\old")]))
        rows = c.who_has(self.con, "lab-vuln", version="2.0.0")
        self.assertEqual(sorted(r["user"] for r in rows), ["brock", "rick"])
        self.assertEqual(len(c.who_has(self.con, "lab-vuln", version="1.0.0")), 1)

    def test_names_are_normalised(self):
        self.send(report(items=[pkg("Lab_Vuln", "2.0.0")]))
        self.assertEqual(len(c.who_has(self.con, "lab-vuln")), 1)
        self.assertEqual(len(c.who_has(self.con, "LAB.VULN")), 1)

    def test_flagged_installers(self):
        self.send(report(items=[pkg("lab-good"), pkg("poetry", "2.0.0"),
                                {"kind": "installer", "user": "brock", "name": "UV.EXE", "version": "", "path": r"C:\Users\brock\uv.exe"}]))
        names = sorted(r["name"] for r in c.flagged(self.con))
        self.assertEqual(names, ["poetry", "uv.exe"])

    def test_one_computer_cannot_change_another_computers_rows(self):
        other = c.enroll(self.con, "WIN11-02")
        self.send(report(items=[pkg("lab-good")]))
        c.ingest(self.con, other, report(computer="WIN11-02", items=[]), "x", self.now)
        self.assertEqual(len(c.who_has(self.con, "lab-good")), 1)


class Policy(Base):
    """Packages outside a venv are flagged; Python's own tooling and venv packages are not."""

    def reasons(self):
        return sorted((r["name"], r["reason"]) for r in c.flagged(self.con))

    def test_user_folder_and_global_installs_are_flagged(self):
        self.send(report(items=[
            pkg("lab-good", location="venv"),
            pkg("lab-vuln", "2.0.0", path=r"C:\Users\brock\AppData\Roaming\Python\Python313\site-packages", location="user-site"),
            pkg("requests", "2.0.0", path=r"C:\Program Files\LabPython\3.13\Lib\site-packages", location="global"),
            pkg("mystery", "1.0.0", location="other")]))
        self.assertEqual(self.reasons(), [
            ("lab-vuln", "package outside a venv (user-site)"),
            ("mystery", "package outside a venv (other)"),
            ("requests", "package outside a venv (global)")])

    def test_pip_in_the_global_folder_is_not_a_breach(self):
        self.send(report(items=[pkg("pip", "25.1", location="global"), pkg("Setuptools", "70", location="global"),
                                pkg("wheel", "0.4", location="user-site")]))
        self.assertEqual(self.reasons(), [])

    def test_old_reports_without_location_are_not_flagged(self):
        self.send(report(items=[pkg("lab-good")]))
        self.assertEqual(self.reasons(), [])

    def test_unknown_location_is_refused(self):
        self.assertEqual(self.code(report(items=[pkg("lab-good", location="somewhere")])), 400)

    def test_flag_clears_when_the_package_goes(self):
        self.send(report(sent="2026-12-16T10:00:00Z", items=[pkg("lab-good", location="user-site")]))
        self.assertEqual(len(c.flagged(self.con)), 1)
        self.send(report(sent="2026-12-16T10:10:00Z", items=[]))
        self.assertEqual(c.flagged(self.con), [])

    def test_location_is_updated_when_a_package_moves_category(self):
        self.send(report(sent="2026-12-16T10:00:00Z", items=[pkg("lab-good")]))
        self.send(report(sent="2026-12-16T10:10:00Z", items=[pkg("lab-good", location="user-site")]))
        self.assertEqual(len(c.flagged(self.con)), 1)

    def test_database_from_before_the_column_existed_is_upgraded(self):
        old = os.path.join(self.tmp.name, "old.db")
        import sqlite3
        raw = sqlite3.connect(old)
        raw.executescript("""CREATE TABLE installed(computer TEXT NOT NULL, kind TEXT NOT NULL, user TEXT NOT NULL,
            name TEXT NOT NULL, version TEXT NOT NULL, path TEXT NOT NULL, first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL, removed_at TEXT, PRIMARY KEY(computer, kind, user, name, version, path));
            INSERT INTO installed VALUES('WIN11-01','package','brock','pip','25','p','t','t',NULL);""")
        raw.commit(); raw.close()
        con = c.connect(old)
        self.assertEqual(con.execute("SELECT location FROM installed").fetchone()["location"], "")
        con.close()


def interp(version, user="brock", path=r"C:\Program Files\LabPython\3.13\python.exe", location="global"):
    return {"kind": "interpreter", "user": user, "name": "python", "version": version, "path": path, "location": location}


POLICY = {"approved_lines": ["3.13"], "minimum": {"3.13": "3.13.2"},
          "end_of_life": {"3.9": "2025-10-31", "3.10": "2026-10-01", "3.11": "2027-10-31"}}


class PythonVersions(Base):
    def flags(self, policy=POLICY):
        return c.flagged(self.con, policy=policy, today=self.now)

    def test_interpreters_are_stored_and_listed(self):
        self.send(report(items=[interp("3.13.2"), interp("3.12.8", path=r"C:\Users\brock\p\.venv", location="venv")]))
        self.assertEqual({r["version"] for r in c.pythons(self.con)}, {"3.13.2", "3.12.8"})

    def test_who_has_python_finds_holders_for_the_response_tool(self):
        self.send(report(items=[interp("3.10.11", user="rick", location="other")]))
        rows = c.who_has(self.con, "python", "3.10.11")
        self.assertEqual([(r["user"], r["version"]) for r in rows], [("rick", "3.10.11")])

    def test_end_of_life_unapproved_and_below_minimum_are_flagged(self):
        self.send(report(items=[interp("3.10.11"), interp("3.13.0", path="p2"), interp("3.13.2", path="p3")]))
        reasons = {f["version"]: f["reason"] for f in self.flags()}
        self.assertIn("end-of-life", reasons["3.10.11"])
        self.assertIn("not an approved line", reasons["3.10.11"])
        self.assertIn("below the minimum patch 3.13.2", reasons["3.13.0"])
        self.assertNotIn("3.13.2", reasons)                          # at the minimum: fine

    def test_a_line_that_is_not_yet_end_of_life_is_not_called_eol(self):
        self.send(report(items=[interp("3.11.4")]))
        reasons = " ".join(f["reason"] for f in self.flags({"end_of_life": POLICY["end_of_life"]}))
        self.assertEqual(reasons, "")

    def test_two_part_version_skips_the_patch_check_but_not_the_line_checks(self):
        self.send(report(items=[interp("3.13"), interp("3.9", path="p2")]))
        reasons = {f["version"]: f["reason"] for f in self.flags()}
        self.assertNotIn("3.13", reasons)
        self.assertIn("end-of-life", reasons["3.9"])

    def test_no_policy_file_means_no_version_flags(self):
        self.send(report(items=[interp("3.9.1")]))
        self.assertEqual(self.flags({}), [])
        self.assertEqual(c.load_policy(os.path.join(self.tmp.name, "nope.json")), {})

    def test_bad_interpreter_version_is_refused(self):
        self.assertEqual(self.code(report(items=[interp("latest")])), 400)

    def test_interpreter_goes_away_when_the_scan_no_longer_sees_it(self):
        self.send(report(items=[interp("3.10.11")]))
        self.send(report(sent="2026-12-16T10:15:00Z", items=[]), now=self.now + timedelta(minutes=15))
        self.assertEqual(c.pythons(self.con), [])
        self.assertEqual(self.flags(), [])


class PythonManager(Base):
    def mgr(self, version="25.0.9"):
        return {"kind": "pymanager", "user": "brock", "name": "pymanager", "version": version,
                "path": r"C:\Users\brock\AppData\Local\Python\bin\python.exe", "location": "other"}

    def test_manager_is_listed_as_a_manager_and_never_version_checked(self):
        self.send(report(items=[self.mgr(), interp("3.13.2")]))
        types = {r["version"]: r["type"] for r in c.pythons(self.con)}
        self.assertEqual(types, {"25.0.9": "manager", "3.13.2": "interpreter"})
        self.assertEqual(c.flagged(self.con, policy=POLICY, today=self.now), [])

    def test_old_sender_rows_with_a_manager_version_are_not_flagged_either(self):
        self.send(report(items=[interp("25.0.9", location="other")]))                  # what the first sender wrote
        self.assertEqual(c.flagged(self.con, policy=POLICY, today=self.now), [])
        self.assertEqual(c.pythons(self.con)[0]["type"], "manager")

    def test_types_for_venv_and_interpreter(self):
        self.send(report(items=[interp("3.13.2"), interp("3.12.8", path="v", location="venv")]))
        self.assertEqual(sorted(r["type"] for r in c.pythons(self.con)), ["interpreter", "venv"])

    def test_who_has_python_does_not_include_managers(self):
        self.send(report(items=[self.mgr(), interp("3.10.11", location="other")]))
        self.assertEqual([r["version"] for r in c.who_has(self.con, "python")], ["3.10.11"])


class JsonOutput(Base):
    def test_who_has_and_stale_can_print_json(self):
        import io, contextlib
        self.send(report(items=[pkg("lab-good")]))
        c.DB_PATH = self.db
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            c.main(["who-has", "lab-good", "--json"])
        rows = json.loads(buf.getvalue())
        self.assertEqual((rows[0]["user"], rows[0]["name"], rows[0]["removed_at"]), ("brock", "lab-good", None))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            c.main(["stale", "--hours", "1", "--json"])
        self.assertEqual(json.loads(buf.getvalue())[0]["computer"], "WIN11-01")


class Silence(Base):
    def test_never_reported_is_unknown_not_clean(self):
        states = dict((n, s) for n, s, _ in c.stale(self.con, 1, self.now))
        self.assertEqual(states["WIN11-01"], "UNKNOWN (never reported)")

    def test_ok_then_stale(self):
        self.send(report(sent="2026-12-16T10:00:00Z"), now=c.parse_time("2026-12-16T10:00:00Z"))
        self.assertEqual(c.stale(self.con, 1, c.parse_time("2026-12-16T10:30:00Z"))[0][1], "OK")
        self.assertEqual(c.stale(self.con, 1, c.parse_time("2026-12-16T12:00:00Z"))[0][1], "STALE")

    def test_revoked_is_listed(self):
        c.revoke(self.con, "WIN11-01")
        self.assertEqual(c.stale(self.con, 1, self.now)[0][1], "REVOKED")


class Http(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        c.DB_PATH = os.path.join(self.tmp.name, "h.db")
        con = c.connect()
        self.token = c.enroll(con, "WIN11-01")
        con.close()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), c.Handler)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def post(self, body, token=None, path="/report"):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body, method="POST",
                                     headers={"Authorization": f"Bearer {token or self.token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def stamp(self, minutes=0):
        return c.iso(c.utcnow() - timedelta(minutes=minutes))

    def test_end_to_end(self):
        code, body = self.post(report(sent=self.stamp(), items=[pkg("lab-good")]))
        self.assertEqual((code, body["added"]), (200, 1))
        self.assertEqual(self.post(report(sent=self.stamp(10), items=[]))[0], 409)      # older: refused
        self.assertEqual(self.post(report(items=[]), token="wrong")[0], 401)
        self.assertEqual(self.post(b"{}", path="/other")[0], 404)

    def test_nothing_readable_over_the_network(self):
        for path in ("/report", "/summary", "/who-has", "/"):
            req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertEqual(ctx.exception.code, 404)
        self.assertEqual(json.load(urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health")), {"ok": True})

    def test_oversize_body_refused(self):
        import http.client
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        conn.putrequest("POST", "/report")                      # claim a huge body without sending it
        conn.putheader("Authorization", f"Bearer {self.token}")
        conn.putheader("Content-Length", str(c.MAX_BODY + 1))
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 413)
        conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=1)
