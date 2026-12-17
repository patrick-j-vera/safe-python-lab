#!/usr/bin/env python3
"""Tests for respond.py on fixtures only (no lab, no Docker, no network).  Run:  python3 -I response/test_respond.py"""
import contextlib
import io
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import respond as r  # noqa: E402

PEOPLE = """
[roles]
security_manager = { name = "Security Manager", email = "security@lab.internal" }
[users.brock]
name = "Brock"
email = "brock@lab.internal"
manager = "morgan"
[users.alex]
name = "Alex"
email = "alex@lab.internal"
manager = "morgan"
[users.rick]
name = "Rick"
email = "rick@lab.internal"
manager = "morgan"
[users.kim]
name = "Kim"
email = "kim@lab.internal"
manager = ""
[users.sam]
name = "Sam"
email = "sam@lab.internal"
manager = "morgan"
[users.morgan]
name = "Morgan"
email = "morgan@lab.internal"
manager = ""
"""

T0 = "2026-12-18T09:00:00Z"


def hours(n):
    return r.iso(r.parse_time(T0) + r.timedelta(hours=n))


def row(user, name, version, computer="WIN11-01", removed=None):
    return {"computer": computer, "user": user, "name": name, "version": version,
            "path": rf"C:\Users\{user}\p\.venv\Lib\site-packages", "removed_at": removed}


class FakeSources:
    def __init__(self, installed, log_lines=(), stale=()):
        self.rows = list(installed)
        self.lines = list(log_lines)
        self.stale_rows = list(stale)

    def installed(self, package):
        return [x for x in self.rows if x["name"] == package]

    def log_lines(self):
        return self.lines

    def stale(self, hours):
        return self.stale_rows

    def fix(self, user, name):                      # the person removes the package; the next scan shows it gone
        self.rows = [x for x in self.rows if not (x["user"] == user and x["name"] == name)]


def dl(user, file, status=200, method="GET", ip="10.10.10.50"):
    return f'{ip} - {user} [18/Dec/2026:08:00:00 +0000] "{method} /repository/pypi-virtual/packages/x/y/{file} HTTP/1.1" {status} 1234 5 "-" "pip"'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        r.DB_PATH = os.path.join(t, "r.db")
        r.OUTBOX = os.path.join(t, "outbox")
        r.PEOPLE_PATH = os.path.join(t, "people.toml")
        open(r.PEOPLE_PATH, "w").write(PEOPLE)
        self.src = FakeSources(
            installed=[row("brock", "lab-vuln", "2.0.0"), row("alex", "lab-vuln", "2.0.0"), row("rick", "lab-vuln", "2.0.0"),
                       row("sam", "lab-good", "1.0.0"), row("sam", "lab-vuln", "1.0.0")],
            log_lines=[dl("brock", "lab_vuln-2.0.0-py3-none-any.whl"), dl("kim", "lab_vuln-2.0.0-py3-none-any.whl"),
                       dl("sam", "lab_good-1.0.0-py3-none-any.whl")])

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = r.main(list(argv), src=self.src)
        return code, buf.getvalue()

    def open_case(self, cls="vulnerable", now=T0):
        return self.run_cmd("--now", now, "open", "--package", "lab-vuln", "--versions", "2.0.0", "--class", cls,
                            "--safe-version", "3.0.0", "--advisory", "LAB-2026-0002")

    def files(self, case="C-0001"):
        d = os.path.join(r.OUTBOX, case)
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def read(self, name, case="C-0001"):
        return open(os.path.join(r.OUTBOX, case, name)).read()

    def db(self):
        return r.connect()


class Targeting(Base):
    def test_only_holders_are_told_and_download_only_counts(self):          # 8-3
        self.open_case()
        self.assertEqual(self.files(), ["alex-notice.txt", "brock-notice.txt", "kim-notice.txt", "rick-notice.txt"])
        self.assertNotIn("sam", " ".join(self.files()))                      # sam has 1.0.0 only, and lab-good: not affected

    def test_download_only_person_is_marked_as_such(self):
        self.open_case()
        h = self.db().execute("SELECT source FROM holders WHERE user='kim'").fetchone()
        self.assertEqual(h["source"], "downloaded")

    def test_nobody_has_it(self):
        self.src.rows, self.src.lines = [], []
        code, out = self.open_case()
        self.assertIn("nobody has it", out)
        self.assertEqual(self.files(), [])

    def test_a_vulnerable_case_needs_a_safe_version(self):
        with self.assertRaises(SystemExit):
            self.run_cmd("open", "--package", "lab-vuln", "--versions", "2.0.0", "--class", "vulnerable")

    def test_chase_list_is_shown_for_computers_that_are_silent(self):
        self.src.stale_rows = [{"computer": "WIN11-02", "state": "STALE", "last_seen": "x"}]
        _, out = self.open_case()
        self.assertIn("chase these computers: WIN11-02", out)


class Ladder(Base):
    def test_people_who_fixed_it_are_not_chased(self):                       # 8-2
        self.src.stale_rows = [{"computer": "WIN11-02", "state": "STALE", "last_seen": "x"}]   # kim cannot be cleared
        self.open_case()
        self.src.fix("alex", "lab-vuln")
        self.run_cmd("--now", hours(25), "tick")
        self.assertEqual([f for f in self.files() if "manager" in f], ["brock-manager.txt", "kim-manager.txt", "rick-manager.txt"])
        self.assertEqual(self.db().execute("SELECT status FROM holders WHERE user='alex'").fetchone()[0], "fixed")

    def test_download_only_person_stays_open_while_a_computer_is_silent(self):
        self.src.stale_rows = [{"computer": "WIN11-02", "state": "UNKNOWN (never reported)", "last_seen": "-"}]
        self.open_case()
        self.run_cmd("--now", hours(2), "tick")
        self.assertEqual(self.db().execute("SELECT status FROM holders WHERE user='kim'").fetchone()[0], "open")
        self.assertTrue(self.db().execute("SELECT 1 FROM log WHERE event='unverified'").fetchone())

    def test_download_only_person_is_cleared_when_every_computer_reports(self):
        self.open_case()
        self.run_cmd("--now", hours(2), "tick")
        self.assertEqual(self.db().execute("SELECT status FROM holders WHERE user='kim'").fetchone()[0], "fixed")

    def test_nothing_happens_before_24_hours(self):
        self.open_case()
        self.run_cmd("--now", hours(23), "tick")
        self.assertEqual(len(self.files()), 4)

    def test_full_ladder_and_72_hours_asks_a_person(self):                   # 8-5
        self.open_case()
        self.run_cmd("--now", hours(25), "tick")
        self.run_cmd("--now", hours(49), "tick")
        self.run_cmd("--now", hours(73), "tick")
        files = self.files()
        for step in ("notice", "manager", "formal", "decision"):
            self.assertIn(f"brock-{step}.txt", files)
        text = self.read("brock-decision.txt")
        self.assertIn("SIMULATED TIME", text)
        self.assertIn("never isolates", text)
        self.assertIn("security@lab.internal", text.split("\n")[1] + text.split("\n")[0])

    def test_a_late_tick_catches_up_in_order(self):
        self.open_case()
        self.run_cmd("--now", hours(80), "tick")
        self.assertEqual(len([f for f in self.files() if f.startswith("brock-")]), 4)

    def test_ticking_twice_changes_nothing(self):
        self.open_case()
        self.run_cmd("--now", hours(25), "tick")
        n = len(self.files())
        _, out = self.run_cmd("--now", hours(26), "tick")
        self.assertEqual(len(self.files()), n)
        self.assertIn("Nothing to do", out)

    def test_manager_notice_goes_to_the_manager_and_no_manager_goes_to_security(self):
        self.src.stale_rows = [{"computer": "WIN11-02", "state": "STALE", "last_seen": "x"}]
        self.open_case()
        self.run_cmd("--now", hours(25), "tick")
        self.assertIn("To: morgan@lab.internal", self.read("brock-manager.txt"))
        self.assertIn("To: security@lab.internal", self.read("kim-manager.txt"))
        self.assertIn("No manager on file", self.read("kim-manager.txt"))

    def test_everyone_fixed_closes_the_case(self):
        self.open_case()
        for u in ("brock", "alex", "rick"):
            self.src.fix(u, "lab-vuln")
        self.run_cmd("--now", hours(2), "tick")
        self.assertEqual(self.db().execute("SELECT status FROM cases").fetchone()[0], "closed")


class Malicious(Base):
    def test_ladder_is_skipped_and_isolation_is_offered_at_once(self):      # 8-4
        self.open_case("malicious")
        files = self.files()
        self.assertIn("brock-decision.txt", files)
        self.assertIn("URGENT", self.read("brock-notice.txt"))
        self.run_cmd("--now", hours(30), "tick")
        self.assertFalse([f for f in self.files() if "manager" in f or "formal" in f])

    def test_notice_class_has_no_ladder(self):
        self.open_case("notice")
        self.run_cmd("--now", hours(100), "tick")
        self.assertEqual(len(self.files()), 4)
        self.assertIn("not a security risk", self.read("brock-notice.txt"))


class Honesty(Base):
    def test_a_claim_is_not_a_fix(self):
        self.open_case()
        self.run_cmd("claim", "C-0001", "brock", "I removed it")
        self.run_cmd("verify")
        self.assertEqual(self.db().execute("SELECT status FROM holders WHERE user='brock'").fetchone()[0], "open")
        self.run_cmd("--now", hours(73), "tick")
        self.assertIn("I removed it", self.read("brock-decision.txt"))
        self.assertIn("A claim is not a fix", self.read("brock-decision.txt"))

    def test_the_scan_closes_it(self):
        self.open_case()
        self.run_cmd("claim", "C-0001", "brock", "done")
        self.src.fix("brock", "lab-vuln")
        self.run_cmd("verify")
        self.assertEqual(self.db().execute("SELECT status FROM holders WHERE user='brock'").fetchone()[0], "fixed")

    def test_ack_needs_the_right_code_and_does_not_stop_escalation(self):
        self.open_case()
        code = re.search(r"ack C-0001 brock (\S+)", self.read("brock-notice.txt")).group(1)
        self.assertEqual(self.run_cmd("ack", "C-0001", "brock", "wrong")[0], 1)
        self.assertEqual(self.run_cmd("ack", "C-0001", "brock", code)[0], 0)
        self.run_cmd("--now", hours(25), "tick")
        self.assertIn("brock-manager.txt", self.files())
        self.assertNotIn(code, str(self.db().execute("SELECT * FROM notices").fetchall()[0:1] and
                                   [tuple(x) for x in self.db().execute("SELECT * FROM notices")]))   # only a hash is stored

    def test_a_code_works_only_for_its_own_person(self):
        self.open_case()
        code = re.search(r"ack C-0001 brock (\S+)", self.read("brock-notice.txt")).group(1)
        self.assertEqual(self.run_cmd("ack", "C-0001", "alex", code)[0], 1)

    def test_decision_needs_a_request_and_changes_nothing_on_computers(self):
        self.open_case()
        self.assertEqual(self.run_cmd("decide", "C-0001", "brock", "isolate", "--by", "SM", "--reason", "x")[0], 1)
        self.run_cmd("--now", hours(73), "tick")
        calls = []
        orig = r.subprocess.run
        r.subprocess.run = lambda *a, **k: calls.append(a) or orig(*a, **k)
        try:
            code, out = self.run_cmd("decide", "C-0001", "brock", "isolate", "--by", "Security Manager", "--reason", "still present")
        finally:
            r.subprocess.run = orig
        self.assertEqual((code, calls), (0, []))
        self.assertIn("Nothing was changed on any computer", out)
        self.assertEqual(self.db().execute("SELECT choice FROM decisions").fetchone()[0], "isolate")


class Wording(Base):
    def test_notice_asks_for_removal_not_just_an_upgrade(self):
        self.open_case()
        text = self.read("brock-notice.txt")
        self.assertIn("EVERY folder", text)
        self.assertIn("pip uninstall lab-vuln", text)
        self.assertIn("does NOT remove an old copy", text)
        self.assertIn("signed exception", text)


class Exceptions(Base):
    def exc(self, who="morgan", until=None, user="brock", now=T0):
        return self.run_cmd("--now", now, "exception", "C-0001", user, "--signed-by", who, "--reason", "needed for release", "--until", until or hours(100))

    def setUp(self):
        super().setUp()
        open(r.PEOPLE_PATH, "a").write("")           # morgan is brock's manager in the fixture

    def test_only_the_named_manager_can_sign(self):
        self.open_case()
        self.assertEqual(self.exc(who="brock")[0], 1)
        self.assertEqual(self.exc(who="alex")[0], 1)
        self.assertEqual(self.exc(who="morgan")[0], 0)

    def test_exception_pauses_escalation_but_not_the_case(self):
        self.open_case()
        self.exc(until=hours(100))
        self.run_cmd("--now", hours(73), "tick")
        self.assertNotIn("brock-manager.txt", self.files())
        self.assertIn("rick-manager.txt", self.files())                 # others are unaffected
        self.assertEqual(self.db().execute("SELECT status FROM holders WHERE user='brock'").fetchone()[0], "open")
        self.assertIn("EXCEPTION", self.run_cmd("--now", hours(73), "show")[1])

    def test_exception_expires(self):
        self.open_case()
        self.exc(until=hours(30))
        self.run_cmd("--now", hours(26), "tick")
        self.assertNotIn("brock-manager.txt", self.files())
        self.run_cmd("--now", hours(31), "tick")
        self.assertIn("brock-manager.txt", self.files())

    def test_bad_dates_and_non_holders_are_refused(self):
        self.open_case()
        self.assertEqual(self.exc(until="tomorrow")[0], 1)
        self.assertEqual(self.exc(until=hours(-5))[0], 1)
        self.assertEqual(self.exc(user="sam")[0], 1)


class PythonInterpreters(Base):
    def setUp(self):
        super().setUp()
        py = lambda user, v, path, loc="venv": {"computer": "WIN11-01", "user": user, "name": "python", "version": v, "path": path, "removed_at": None}
        self.src.rows += [py("brock", "3.10.11", r"C:\Users\brock\old\.venv"), py("rick", "3.10.4", r"C:\Users\rick\Python310\python.exe"),
                          py("alex", "3.13.2", r"C:\Program Files\LabPython\3.13\python.exe")]

    def open_py(self):
        return self.run_cmd("--now", T0, "open", "--package", "python", "--versions", "3.10.*", "--class", "vulnerable", "--safe-version", "3.13.2")

    def test_wildcard_reaches_every_patch_of_the_line_and_nobody_else(self):
        self.open_py()
        self.assertEqual(self.files(), ["brock-notice.txt", "rick-notice.txt"])      # alex runs 3.13, kim/sam have no python row

    def test_python_notice_talks_about_recreating_environments_not_pip(self):
        self.open_py()
        text = self.read("brock-notice.txt")
        self.assertIn("recreate EVERY virtual environment", text)
        self.assertIn("keeps the Python it was created with", text)
        self.assertNotIn("pip uninstall", text)

    def test_upgrading_one_interpreter_clears_only_that_holder(self):
        self.open_py()
        self.src.rows = [x for x in self.src.rows if not (x["user"] == "brock" and x["name"] == "python")]
        self.run_cmd("--now", hours(25), "tick")
        self.assertEqual([f for f in self.files() if "manager" in f], ["rick-manager.txt"])

    def test_exact_versions_still_work_for_packages(self):
        self.open_case()
        self.assertIn("brock-notice.txt", self.files())


class Simulation(Base):
    def test_simulated_records_are_marked_and_real_ones_are_not(self):      # 8-5
        self.open_case(now=T0)
        self.assertIn("SIMULATED TIME", self.read("brock-notice.txt"))
        self.assertEqual(self.db().execute("SELECT simulated FROM cases").fetchone()[0], 1)
        self.assertEqual(self.db().execute("SELECT DISTINCT simulated FROM log").fetchall()[0][0], 1)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r.main(["open", "--package", "lab-vuln", "--versions", "2.0.0", "--class", "notice"], src=self.src)
        self.assertNotIn("SIMULATED", self.read("brock-notice.txt", case="C-0002"))
        self.assertEqual(self.db().execute("SELECT simulated FROM cases WHERE id='C-0002'").fetchone()[0], 0)


class LogParsing(unittest.TestCase):
    def p(self, line, pkg="lab-vuln", v=("2.0.0",)):
        return r.parse_download(line, pkg, list(v))

    def test_good_download(self):
        self.assertEqual(self.p(dl("brock", "lab_vuln-2.0.0-py3-none-any.whl"))["user"], "brock")
        self.assertEqual(self.p(dl("brock", "lab_vuln-2.0.0.tar.gz"))["user"], "brock")

    def test_things_that_are_not_downloads(self):
        self.assertIsNone(self.p(dl("brock", "lab_vuln-2.0.0-py3-none-any.whl", status=404)))
        self.assertIsNone(self.p(dl("brock", "lab_vuln-2.0.0-py3-none-any.whl", method="PUT")))
        self.assertIsNone(self.p(dl("-", "lab_vuln-2.0.0-py3-none-any.whl")))
        self.assertIsNone(self.p(dl("brock", "lab_vuln-1.0.0-py3-none-any.whl")))
        self.assertIsNone(self.p(dl("brock", "lab_good-2.0.0-py3-none-any.whl")))
        self.assertIsNone(self.p(dl("brock", "lab_vuln-2.0.10-py3-none-any.whl")))     # 2.0.10 is not 2.0.0
        self.assertIsNone(self.p("garbage line"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
