# 8. Response, escalation and sunsetting

**Status:** Built and unit-tested on fixtures (34 tests). Run on the lab: 8-1, 8-2 and 8-3 passed; 8-4 steps were given but the result was not recorded; 8-5 not run. Sunsetting is policy only.

**On the map:** piece 12 (Response). Question: WHERE. Pain 2. The story version is [Scenario 3](../scenarios/3-when-something-becomes-unsafe.md).

## Where this fits
```
1 VMs -> 2 Domain -> 3 Repository -> 4 Vetting -> 5-6 Laptop -> 7 Inventory -> [8 Response]
```
```
 advisory -> respond.py open -> holders found (inventory + download log) -> notices written
          -> respond.py tick (hourly) -> manager 24h -> formal 48h -> decision request 72h
          -> respond.py verify (rescan) -> closed when nobody still has it
```

## What you are building
`response/respond.py`, a command-line tool on **SERVER VM**. It is the "incident ticket system" of the lab: one **case** per bad package, one **holder** row per person, one **notice** file per message, and an append-only **log**.

**Why a separate tool and not part of the collector?** The collector (guide 7) is a small service whose only job is receiving reports; keeping it tiny keeps it safe. Response needs the clock, people, and files. Separate programs = separate failure and security boundaries (like separating an auth service from a reporting job). *Alternative:* extend the collector. Rejected: more code in the one service every laptop talks to.

## The rules it follows (and why)
| Rule | Why |
|---|---|
| Three classes: `notice` / `vulnerable` / `malicious` | Different risk deserves different urgency. Treating a cosmetic bug like malware teaches people to ignore alerts |
| Who is told = installed now (inventory) **or** downloaded it (repository log) | Inventory alone misses someone whose laptop is silent; the log alone misses installs from before logging. Together they cover both |
| Notices are text files in `~/respond/outbox/<case>/` | The logic of "who, what, when" is identical for email; swapping the sender is a small later change. Files are easy to inspect and test |
| A **claim** (`claim`) never closes anything | People say "fixed" when they mean "I meant to". Only a later scan that no longer shows the version closes it |
| **Acknowledging** (`ack`) is receipt, not a fix, and does not stop escalation | Receipt proves they were told. A single-use code per person (only its hash is stored) stops one person acknowledging for another |
| The notice demands **removal from every listed folder**, not just "install the fixed version" | Installing 3.0.0 in one venv leaves 2.0.0 in another; only the next scan showing the old version gone closes it |
| The only alternative to removal is a **manager-signed exception** (`exception`): reason, end date, signed by the person's own manager | A business need can be real, but it must be owned by someone with authority, time-limited, and visible. It pauses escalation only; the case stays open and the scan still counts it |
| Hour 72 is a **decision request** for a human, never an automatic isolation | Automation can be wrong; cutting off a laptop has its own cost. `decide` only records the choice |
| A download-only holder stays open while any computer is silent | A silent computer might hold the copy; "not seen" is not "not there" (same lesson as incomplete scans) |
| `--now` simulated clock; everything written is marked SIMULATED | Demonstrate 72 hours in seconds without a demo ever looking like a real incident |
| `tick` is idempotent | A cron job that runs twice, or late, must not double-send. A late tick catches up in order |

## Step 1: Install on SERVER VM
> **RUN ON: SERVER VM** (`lab-server`), as `labadmin`. Run each line separately.

Copy the new `collector.py` first (it gained `--json`, which `respond.py` reads), then the response folder:
```bash
cp ~/safe-python-lab/inventory/collector.py ~/lab/inventory/collector.py
cd ~/lab && sudo docker compose restart collector
mkdir -p ~/respond
cp ~/safe-python-lab/response/people.example.toml ~/respond/people.toml
nano ~/respond/people.toml
```
Edit names to match your accounts (`brock`, `rick`, a manager). Then prove the tool can read both of its data sources:
```bash
python3 -I ~/safe-python-lab/response/test_respond.py
python3 -I ~/safe-python-lab/response/respond.py check-log
~/bin/inv who-has lab-vuln --json
```
Expected: `OK` from the tests; `check-log` says how many log lines it understood (if it says **none**, send the first 3 lines of the log, with no passwords, so the pattern can be fixed); a JSON list from `inv`.

**Why:** the tests prove the logic. `check-log` proves the real Nexus log matches what the parser expects, which fixtures cannot prove.

## Step 2: Run each test
Open a case (below), look at what happened with `show`, and read the notice files with `cat`.
> **RUN ON: SERVER VM**, as `labadmin`.

### 8-2: Three holders, one fixes, only two escalate
Needs `lab-vuln` 2.0.0 installed for at least two accounts (use two laptop users, or two fixture runs; the unit test covers three).
```bash
python3 -I ~/safe-python-lab/response/respond.py open --package lab-vuln --versions 2.0.0 --class vulnerable --safe-version 3.0.0 --advisory LAB-2026-0002
python3 -I ~/safe-python-lab/response/respond.py show
```
Have one person remove it on **LAPTOP VM** (`pip uninstall lab-vuln` inside their venv), wait for the next 15-minute scan, then:
```bash
python3 -I ~/safe-python-lab/response/respond.py --now $(date -u -d '25 hours' +%Y-%m-%dT%H:%M:%SZ) tick
ls ~/respond/outbox/C-0001
```
Expect `*-manager.txt` for the people who still have it, **not** for the one who fixed it.
**What it tests:** that verification precedes chasing. **Why:** nagging a person who already fixed it is the fastest way to get alerts ignored. **If it fails:** the person still shows as holder, so the scan has not seen the removal yet (`inv who-has lab-vuln` to check) or `verify` was not reached.

### 8-3: A non-holder receives nothing
After opening the case, run `ls ~/respond/outbox/C-0001`. Anyone who never had the version must have **no file**.
**What it tests:** targeting. **Why:** noise erodes trust in real alerts. **If it fails:** a person got a notice they should not have, so check which source (installed vs downloaded) listed them with `respond.py show`.

### 8-4: Malicious skips the ladder
```bash
python3 -I ~/safe-python-lab/response/respond.py open --package lab-vuln --versions 2.0.0 --class malicious
ls ~/respond/outbox/C-0002
```
Expect an `-notice.txt` ("URGENT… stop using it") **and** a `-decision.txt` straight away, and no manager/formal files even after an advanced `tick`.
**What it tests:** class changes behavior. **Why:** malware acts now; politeness delays containment. **If it fails:** the class was not `malicious`.

### 8-5: Simulated 72 hours
```bash
python3 -I ~/safe-python-lab/response/respond.py --now 2026-12-30T09:00:00Z open --package lab-vuln --versions 2.0.0 --class vulnerable --safe-version 3.0.0
python3 -I ~/safe-python-lab/response/respond.py --now 2027-01-02T10:00:00Z tick
cat ~/respond/outbox/C-0003/*-decision.txt
python3 -I ~/safe-python-lab/response/respond.py --now 2027-01-02T10:05:00Z decide C-0003 brock wait --by "Security Manager" --reason "fix scheduled for tomorrow"
```
Expect the decision file to begin with `SIMULATED TIME` and `show` to mark the case `(SIMULATED)`.
**What it tests:** the clock is injectable and the record cannot be mistaken for real. **Why:** auditors will read these records; a demo must never look like an incident. Also confirm `decide` printed "Nothing was changed on any computer".

## When the problem is a Python version, not a package
Use `--package python`. `--versions` accepts a pattern, so one case can cover every patch release of a retired line:
> **RUN ON: SERVER VM**, as `labadmin`.
```bash
python3 -I ~/safe-python-lab/response/respond.py open --package python --versions "3.10.*" --class vulnerable --safe-version 3.13.2
```
Holders come from the inventory's interpreter rows (`inv pythons`). The notice tells people to replace the interpreter **and recreate every virtual environment** that points at it, because a venv keeps the Python it was created with. There is no download log for this case (Python is not installed through Nexus), so a silent computer cannot be cleared: check `respond.py chase`.

## Recording a manager-signed exception
> **RUN ON: SERVER VM**, as `labadmin`, after the manager has agreed in writing (email or ticket). The tool checks that `--signed-by` is the person's manager in `people.toml`; anyone else is refused.
```bash
python3 -I ~/safe-python-lab/response/respond.py exception C-0001 brock --signed-by morgan --reason "needed for the release on 2027-01-10" --until 2027-01-15T00:00:00Z
```
**What it does:** pauses manager/formal/decision notices for that person until the end date, then escalation resumes by itself. **Why an end date is required:** an exception with no end becomes permanent by neglect. **What it does not do:** close the case or hide the package from the inventory.

## Isolating a computer (done by a person, never by the tool)
> **RUN ON: YOUR PC** (physical computer, outside both VMs). PowerShell.
```powershell
Get-VMNetworkAdapter -VMName win11-analyst | Disconnect-VMNetworkAdapter
```

## Running it for real
Run `respond.py tick` every hour from cron on SERVER VM (`crontab -e`, line: `0 * * * * python3 -I /home/labadmin/safe-python-lab/response/respond.py tick`). Run `respond.py chase` to list computers that have not reported (they cannot be verified).

**Known limits:** the Nexus request log rotates, so very old downloads may be invisible (the inventory still catches installed copies); notices are files, not emails; people come from a toml file, not a directory.

## Restoring after a false alarm
Do not re-publish with twine (we saw `409`, and it skips vetting). Send the package back through the approval workflow with a recorded reason. A recall is **done** only when an independent check shows the package gone.

## Classify, stop new installs, contain
| Situation | Response | Why |
|---|---|---|
| Bug that is not a security flaw | Notice only | No risk to force anyone over |
| Vulnerable version | Ladder 0/24/48/72 h | Honest code with a flaw; give time to fix |
| Malicious package | Notice + immediate decision | It is already trying to harm |

Remove the version from `pypi-approved` first (keep the file as evidence) so the problem stops spreading while you contact people. Quarantine rather than delete.

## What the system may claim
It records facts: notice sent, acknowledged, version still present. It does **not** transfer legal liability or decide negligence. That rests on rules of behavior signed in advance and a sanctions process run by people ([NIST SP 800-53](https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final) PL-4 and PS-8). Get legal and HR review before using real wording. Organization incident-reporting deadlines run separately; an employee's countdown never delays them.

## Sunsetting a package or Python version
| When | Effect |
|---|---|
| 90 days before | Warning to holders only |
| 30 days before | No new installs without approval |
| Day 0 | Retired; records kept read-only |

Remaining use needs a time-limited risk acceptance signed by the department head. (Policy only; `respond.py` handles incidents, not sunsets.)

## Check it worked
| Test | Expected | Status |
|---|---|---|
| **8-1** Recall | Install fails; inventory still names holder | Passed on lab |
| **8-2** Three holders, one fixes | Only the others escalate | Unit-tested; passed on the lab |
| **8-3** Non-holder | Nothing sent | Unit-tested; passed on the lab |
| **8-4** Malicious | Ladder skipped | Unit-tested; lab steps given, result not recorded |
| **8-5** Simulated 72 h | Decision request, marked simulated | Unit-tested; not yet run on the lab |

Register: [tests.md](tests.md).
