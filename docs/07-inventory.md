# 7. Inventory: who has what

**Status:** Built and run on the lab. Tests 7-1 to 7-13 passed (7-3 with two ordinary users `brock` and `alex`); 7-14 not run. Python-version tracking (Step 10) is included. Steps 8 and 9 (history reports; department and manager) are written but not built.

**On the map:** piece 11 (Inventory). Question: WHERE. Pain 2 and 3. See [Scenario 3](../scenarios/3-when-something-becomes-unsafe.md).

## Where this fits
```
1 VMs -> 2 Domain -> 3 Repository -> 4 Vetting -> 5-6 Laptop -> [7-9 Follow-up]
```

```
 laptop: scan installed packages --HTTPS--> collector on lab-server
                                              + download log from Nexus
                                              = who has what, and since when
```

## What you are building
A list, kept current, of which package versions are on which computers. This is the part that answers a zero-day.

## Two sources
| Source | Answers | Misses |
|---|---|---|
| Repository log | Who downloaded it (history) | Copies, removals, files from elsewhere |
| Endpoint scan | Where it is now | Computers that have not reported, unscanned places |

You need both. Packages get copied, removed and reinstalled.

## Choice: osquery
It lets you query a computer like a database, and stands in for Tanium. Fleet manages many osquery agents but costs memory. A plain script is lighter but less like the enterprise.

**Design in one picture:**
```
 laptop (task runs as SYSTEM, every 15 min)            lab-server
   collect.ps1 -> osqueryi -> JSON  --HTTPS + token-->  Caddy /collect -> collector -> SQLite
   token in a file only SYSTEM can read                 one token per computer, stored only as a hash
```
**Why each choice:**

| Decision | Why | Alternative |
|---|---|---|
| Task runs as **SYSTEM**, not as the user | Sees every user's folders; a user cannot edit or stop it | Run as the user: sees only their own files and can tamper with it |
| **One token per computer** | Revoking one laptop leaves the rest alone; a report must come from the computer its token belongs to | One shared secret: one leak lets anyone report for anyone. Production: a certificate per computer, or the domain login |
| Server stores only a **hash** of each token | A stolen database cannot be used to post as a laptop | Store the token: simpler, weaker |
| Server writes **its own clock** | A laptop cannot claim it reported recently | Trust the laptop's time: easy to fake |
| A report must be **newer** than the last | Resending an old clean report is refused (replay) | Accept anything: a stale laptop could look fresh |
| **Incomplete scan never removes** items | A broken scan must not look like "everything was uninstalled" | Treat as complete: hides a lot |
| Nothing is **readable over the network** | Only a person on the server can ask questions | A web page for queries: convenient, one more thing to protect |
| Sender reads the **`*.dist-info` folders itself**; osquery is the cross-check | Those folders are the record Python writes on every install, and their names carry the package and version. A package osquery reports that the folder scan missed marks the scan incomplete | osquery alone: it is a second tool that can be wrong or change, and one parsing mistake of ours (see "A trap", below) emptied the inventory |
| Collector uses only the **standard library** | It needs no packages from anywhere, including the repository it helps protect | Flask or FastAPI: nicer code, a dependency to vet |

A fully compromised laptop can still send false data. That is why the repository log is a second, independent source.



## Step 1: Install osquery
**Where:** the laptop has no internet, so download once on `lab-server`, check it, and hand it over (like the certificate in guide 6). Done and working on 2026-12-16.

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
mkdir -p ~/osquery && cd ~/osquery
curl -fLO https://github.com/osquery/osquery/releases/download/5.24.0/osquery-5.24.0.msi   # check the releases page for the newest version
sha256sum osquery-5.24.0.msi
```
Write the hash down. The release page lists none, so this is your own record.

> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell (as administrator).
```powershell
scp labadmin@dc1.lab.internal:osquery/osquery-5.24.0.msi $env:USERPROFILE\Downloads\
Get-AuthenticodeSignature $env:USERPROFILE\Downloads\osquery-5.24.0.msi | Format-List Status, SignerCertificate
(Get-FileHash $env:USERPROFILE\Downloads\osquery-5.24.0.msi -Algorithm SHA256).Hash
msiexec /i "$env:USERPROFILE\Downloads\osquery-5.24.0.msi" /qn /norestart
```
**You want:** `Status : Valid`, a hash that matches the server's, and a signer you note down. The installer also registers a service called `osqueryd`. We do not use it yet, so stop and disable it:
```powershell
Stop-Service osqueryd
Set-Service osqueryd -StartupType Disabled
```
`osqueryd` is osquery's own scheduler and is how real fleets do it; this lab uses a scheduled task and `osqueryi` instead, because it needs no extra config and the collector already holds the history. Moving to `osqueryd` is the upgrade path.

## Step 2: Ask what is installed
**Where:** `win11-analyst`. The query is ordinary SQL; the "tables" are facts about the computer.
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
& "C:\Program Files\osquery\osqueryi.exe" --json "SELECT name, version, path, directory FROM python_packages;"
```
Python records each installed package in a `*.dist-info` folder; the query reads those records. **A standard user sees only what their own account can read**, so as `brock` this may print `[]`, while an administrator sees much more. That is why the scan must run as the machine (Step 6), not as a user.

## Step 3: Search the places it misses
osquery checks common locations, not the whole disk, so venvs can be missed. Find them first:
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell (as administrator).
```powershell
Get-ChildItem C:\Users -Directory -Recurse -Force -Filter site-packages -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName
```
Then ask osquery about a folder you found (use your own path):
```powershell
& "C:\Program Files\osquery\osqueryi.exe" --json "SELECT name, version, path FROM python_packages WHERE directory = 'C:\Users\brock\projects\budget\.venv\Lib\site-packages';"
```
You want `lab-good`. Confirmed on the lab: `WHERE directory = '…'` works for a folder you name, which is how the sender asks.

## Step 4: Flag unsupported installers
Find any copy of uv, Conda, Poetry, pipenv, PDM, hatch or pipx, as a file:
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell (as administrator).
```powershell
Get-ChildItem C:\Users -Recurse -Force -File -Include uv.exe,uvx.exe,conda.exe,poetry.exe,pipenv.exe,pdm.exe,hatch.exe,pipx.exe -ErrorAction SilentlyContinue | Select-Object FullName
```
Nothing should come back (confirmed 2026-12-16). The sender also reports installed *packages* with these names; the collector's `flagged` command lists both.

## Step 5: Optionally, check loose scripts
Much real work is single `.py` files. A scan can list which approved packages each imports. Limit it to agreed folders, collect names rather than contents, and tell users it happens. An import shows intent to use a library, not which version. Not built in the lab.

## A trap we hit: PowerShell 5.1 and JSON lists
Windows PowerShell 5.1 can hand a whole JSON list back as **one** object. The first version of the sender asked osquery for three packages, counted "1", and read the one object's name as "lab-good lab-vuln pip", all three joined. That made the inventory hold one junk row and marked the scan incomplete. The sender now flattens the list (`ConvertFrom-JsonList`) and reads the install folders itself. The incomplete-scan rule did its job: it refused to mark anything removed while the scan was in doubt, and the junk row was cleaned up by the first complete scan afterwards. The lesson for any script that reads JSON on a Windows laptop: check the item *count* on a known case before trusting the data.

## Step 6: Set up the collector and send reports
**What this does:** the laptop posts a list of what it found to a small service on `lab-server`. The service keeps the history and answers "who has package X?".

**6a. Put the collector on the server.** Compare before replacing, because replacing `compose.yaml` earlier surprised us. Read the diff before you apply it.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
cd ~/lab
cp compose.yaml compose.yaml.bak; cp Caddyfile Caddyfile.bak
mkdir -p inventory && cp ~/safe-python-lab/inventory/collector.py inventory/
diff compose.yaml ~/safe-python-lab/lab-files/compose.yaml
diff Caddyfile ~/safe-python-lab/lab-files/Caddyfile
```
The only differences should be a new `collector:` service, a new `inventory-data` volume, and Caddy routing `/collect/*` to it. If anything else differs (for example, your `fake-pypi` settings), stop and tell me. Then apply:
```bash
cp ~/safe-python-lab/lab-files/compose.yaml ~/safe-python-lab/lab-files/Caddyfile .
sudo docker compose up -d
sudo docker compose restart caddy
sudo docker compose ps
curl -s --cacert ~/lab-root.crt --resolve packages.lab.internal:443:127.0.0.1 https://packages.lab.internal/collect/health
```
All containers should be `running`, and the last line should print `{"ok": true}`. Nexus itself should still answer at `https://packages.lab.internal` (guide 6 test 6-1).

**A shortcut for asking questions** (put it in your shell for this session). Run `sudo -v` first so `sudo` has your password cached; without that, a redirected command (`inv … > file`) can hang waiting for a prompt you cannot see. `< /dev/null` stops Docker waiting on the keyboard:
```bash
inv() { sudo docker compose -f ~/lab/compose.yaml exec -T collector python /app/collector.py "$@" < /dev/null; }
```

**6b. Give the laptop its token.** First find the computer's real name on the laptop (`hostname` in PowerShell, as the Windows name, probably `WIN11-01`). Then:
```bash
inv enroll WIN11-01
```
It prints a token **once** and stores only a hash. Copy it straight into the laptop in the next step. Do not paste it into chat or a file in the repo. Running `enroll` again replaces the token, which is how you rotate one.

**6c. Prepare the laptop's folder.** This folder holds a script that runs as SYSTEM, so **no ordinary user may write to it or read the token**. A script that users can edit and the system runs would hand them system rights.
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell (as administrator).
```powershell
$Dir = "C:\ProgramData\LabInventory"
New-Item -ItemType Directory -Path $Dir -Force | Out-Null
icacls $Dir /inheritance:r
icacls $Dir /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"
scp labadmin@dc1.lab.internal:safe-python-lab/inventory/collect.ps1 "$Dir\collect.ps1"
$pw = Read-Host "Paste the token" -AsSecureString
$plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($pw))
Set-Content -Path "$Dir\token.txt" -Value $plain -Encoding ascii -NoNewline
Remove-Variable plain, pw
icacls $Dir
```
**You should see** only `NT AUTHORITY\SYSTEM` and `BUILTIN\Administrators` in the list, and no `Users`.

> **Why SIDs?** On the lab laptop the name `SYSTEM` failed with "No mapping between account names and security IDs". Windows identifies every account internally by a fixed number, a SID. `*S-1-5-18` is SYSTEM and `*S-1-5-32-544` is the local Administrators group; they are the same on every Windows machine and need no name lookup. The two-line form also makes the removal of inherited permissions a separate, visible step. Run each block separately if a paste gets split.

**6d. Run it once by hand, as SYSTEM-equivalent (administrator).**
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\ProgramData\LabInventory\collect.ps1"
Get-Content "C:\ProgramData\LabInventory\last-run.log"
```
The log should say `sent ok`, with the number of items. The first run may take a minute because it searches `C:\Users` and `Program Files`. If it says `FAILED`, send me that line and the lines after it: they name the stage, the line of the script and the error type. The log never contains the token. The stage lines (`found N site-packages folders`, `osquery done`, `installer search done`) also show how far a run got. A `401` means the token is wrong (retype or `inv enroll` again; the file must be exactly 43 characters: `(Get-Content "C:\ProgramData\LabInventory\token.txt" -Raw).Trim().Length`). Then on the server:
```bash
inv summary
inv who-has lab-good
```
You should see `WIN11-01`, and `lab-good` with user `brock` and the venv path. Read the `last_scan_complete` column: `1` means the sender trusts its scan. A `0` means it found fewer packages than the folders hold (see Step 3), and the log's note says where.

**6e. Make it repeat.**
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell (as administrator).
```powershell
$act = New-ScheduledTaskAction -Execute "powershell.exe" -Argument '-NoProfile -ExecutionPolicy Bypass -File "C:\ProgramData\LabInventory\collect.ps1"'
$trg = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
$pri = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName "LabInventory" -Action $act -Trigger $trg -Principal $pri -Settings $set
```
Wait 20 minutes, or press **Run** on the task in Task Scheduler. `inv history WIN11-01` and the `last_seen` column should keep updating. A real company would deliver this task by Group Policy, like the pip settings in guide 6.

## Step 7: Ask questions
On the server (with the `inv` shortcut):

| Question | Command |
|---|---|
| Who has this package right now? | `inv who-has lab-vuln` |
| Only this version? | `inv who-has lab-vuln --version 2.0.0` |
| Who ever had it, and when did it go? | `inv who-has lab-vuln --history` |
| Which computers have stopped reporting? | `inv stale --hours 1` (`UNKNOWN` = never reported, `STALE` = silent too long) |
| Anything out of policy? (unsupported installers, **and packages outside a venv**) | `inv flagged` |
| What changed on one computer? | `inv history WIN11-01` |
| Overall state | `inv summary` |

Names are matched the way Python matches them: `Lab_Vuln`, `lab-vuln` and `lab.vuln` are the same package.

## Step 8: Keep history, and treat silence as unknown
The collector never deletes a row: a removed package keeps its `first_seen` and `removed_at`, and every add and remove is an event. A computer that has not reported recently is **unknown**, never "clean". Show those as their own list (`inv stale`).

**Flagging packages outside a venv.** The sender labels every `site-packages` folder it finds as `venv`, `user-site`, `global` or `other` (a folder with `pyvenv.cfg` two levels above it is a venv). `inv flagged` lists anything that is not a venv, apart from `pip`, `setuptools` and `wheel`, with the reason. Why: the `require-virtualenv` setting in `pip.ini` is only a default; a user can override it for one window with an environment variable (we tested it). A setting like that cannot be a control, so the inventory is how we find out. The full story, with the options a real organisation would use to prevent it, is in [known-gaps.md](known-gaps.md).

**Known gaps, honestly** (the whole list, with controls, is in [known-gaps.md](known-gaps.md)):
- The token proves a report came from that computer's enrolled sender, not that the data is true. A compromised laptop can lie. Compare with the repository log.
- A **per-computer certificate** or the domain login (Kerberos) would remove the token file. This is the production upgrade.
- The collector has no login for questions because it has no read endpoint. If you add one, it needs authentication.
- The rate of reports is not limited; a revoked or stolen token is the control.

## Step 9: Add department and manager (later)
Join the computer and user to the directory so a report can say "which department has this?". Not built.

## Step 10: Track the Python version
**Why:** a Python interpreter is software with its own security fixes. A library can be perfectly safe while the interpreter running it is two years out of support. And a virtual environment **keeps the Python it was created with**: upgrading Python elsewhere does not change an old venv.

**What the sender records** (as items of kind `interpreter`, name `python`):
| Where | How the version is found | Why this way |
|---|---|---|
| Each virtual environment | the `version` (or `version_info`) line of its `pyvenv.cfg` | The venv itself records which Python built it; no program is run |
| Every `python.exe` under `C:\Users`, `C:\Program Files`, `C:\Python*` | the file's own version properties | See the warning below |

> **Why the sender never runs `python.exe --version`:** the sender runs as SYSTEM. A `python.exe` in a user's folder is a file that user can replace. Running it as SYSTEM would hand that user SYSTEM rights. Reading a file's properties executes nothing. Cost: if a file lies about its version, we believe it (the same trust limit as [Gap 5](known-gaps.md)). Also, if only the old-style version string exists the patch number is unreliable, so only `major.minor` is recorded and the patch check is skipped for that file.

**Types in `inv pythons`:** each row has a `type`: `interpreter` (a Python itself), `venv` (a virtual environment and the Python that built it) or `manager` (the Python install manager). **Why managers are separate:** the manager ships its own `python.exe` whose version is the *manager's* (25.x), not a Python version. Treating it as Python polluted the first results (found in test 7-13). Managers are listed but never checked against the version policy; the server also treats any "interpreter" whose version does not start with 3 as a manager. Whether a manager is allowed at all is a separate decision ([Gap 3](known-gaps.md)).

**What the server does with it:** `python-policy.json` (next to `collector.py`) says which lines are approved, the lowest acceptable patch per line, and each line's end-of-life date. `inv flagged` then shows interpreters that are end-of-life, not an approved line, or below the minimum patch. **Why a policy file and not hard-coded numbers:** the "minimum patch" changes every time Python ships a security release; it is a decision you make from python.org, not something this code can know. **Alternative:** query a vulnerability database for each version automatically. Rejected for now: the lab has no outside access by design, and the policy file is auditable.

> **RUN ON: SERVER VM**, as `labadmin`. Deploy the new files (each line separately):
```bash
cp ~/safe-python-lab/inventory/collector.py ~/lab/inventory/collector.py
```
```bash
cp ~/safe-python-lab/inventory/python-policy.json ~/lab/inventory/python-policy.json
```
```bash
cd ~/lab
```
```bash
sudo docker compose restart collector
```
> **RUN ON: LAPTOP VM**, as administrator, PowerShell. Copy the new `collect.ps1` over `C:\ProgramData\LabInventory\collect.ps1` exactly as in Step 6 (check the permissions step again afterwards), then run the sender once and check `C:\ProgramData\LabInventory\last-run.log` ends with `sent ok`.

Look at the results:
> **RUN ON: SERVER VM**
```bash
inv pythons
```
(If `inv` says the option does not exist, the container still has the old file: repeat the copy and restart.)

## What this cannot see
A package query cannot see libraries bundled in an `.exe` ([guide 11](11-packaged-executables.md)), or anything on unmanaged machines.

## Check it worked
**Why:** inventory is what turns "we approved it" into "we know who has it". Its worst failure is silence: a laptop that stops reporting looks the same as a laptop with nothing installed.

Each test below says **what it checks**, **how to run it and on which machine**, **what you should see**, **what an attacker or an accident would do instead**, and **what a failure means**. Run them in order; later ones assume the earlier ones passed. The commands for 7-6 and 7-7 are in the block after the list.

### 7-1  Both places a package can live are seen
- **Checks:** the inventory sees a package in a project venv *and* one installed into a user's own profile folder.
- **Why this test exists:** an inventory that reads one location is a list of what we expected to find. Users install where it is easy, not where we hoped.
- **Run:** install `lab-good` in a venv as your pyuser. Then, in a new window with no venv active, use the one-window override from 7-10 and run `python -m pip install --user lab-good`. Run the sender as administrator (on the laptop), then `inv who-has lab-good` (on the server).
- **Expect:** two rows for that user, one with the `.venv` path and one with an `AppData\Roaming\Python` path.
- **A failure means:** the sender's folder search misses a location. Check which `site-packages` folders appear in the sender's log line `found N site-packages folders`.

### 7-2  Removed packages drop out, but history stays
- **Checks:** the current list reflects what is installed now, and the past stays on record.
- **Why:** the current list answers "who has it now?"; the history answers "who had it last Tuesday?", which is what an investigation needs. Deleting rows would erase the evidence.
- **Run:** uninstall the user-folder copy (with the same one-window override, because `require-virtualenv` also covers uninstalling). Run the sender, then `inv who-has lab-good` and `inv who-has lab-good --history`.
- **Expect:** one row in the first; both in the second, with a time in `removed_at` for the removed one.
- **A failure means:** either the sender isn't reporting the removal (check its log) or the scan was marked incomplete and removal is deliberately held back (see the note under "A trap we hit").

### 7-3  Each row is attributed to the right user
- **Checks:** the user name on a row comes from whose profile folder the package is in.
- **Why:** guide 8 sends notices to people. Telling the wrong person, or no one, defeats the point.
- **Run:** with two accounts that have the same package in their own folders, run the sender and `inv who-has <package>`.
- **Expect:** one row per account, each with its own path. Passed in the lab with the pyuser and Administrator. **Not yet run with two ordinary users sharing the same package and version.**
- **A failure means:** the sender's path pattern `C:\Users\<name>\` is wrong for that machine, for example a redirected profile folder.

### 7-4  An installer the repository never saw is found
- **Checks:** the inventory finds an unsupported tool (`uv`, `conda`, `poetry`, `pipenv`, `pdm`, `hatch`, `pipx`) as a file on disk, not through the repository.
- **Why:** the repository can only block what passes through it. A tool copied in from a USB stick, or downloaded before the network was cut, is invisible to it, and many of these tools install packages from their own sources.
- **Run:** on the laptop, as administrator, create an empty file: `New-Item -ItemType File -Path "C:\Users\<pyuser>\Downloads\uv.exe" -Force`. Run the sender, then `inv flagged`. Then delete the file, run the sender again and `inv flagged`.
- **Expect:** a row with the reason `unsupported installer`, then no row once the file is gone.
- **A failure means:** the file-name search misses that folder, or the sender never reached its installer step (the log shows `installer search done`).
- **Note:** the file is empty on purpose. The sender looks only at names, never at contents, so the test can't harm anything.

### 7-5  Silence is not safety
- **Checks:** a computer that stops reporting is listed as `STALE`, and a computer that never reported is `UNKNOWN`. Neither may appear as `OK` or as absent.
- **Why:** if the inventory lists only problems, a laptop whose sender died, whose task was disabled, or whose token was revoked would look the same as a clean laptop. The attacker's cheapest move is to make the report stop.
- **Run:** on the server, `inv enroll GHOSTBOX > /dev/null` (a computer that will never report), then `inv stale --hours 1`. On the laptop, `Disable-ScheduledTask -TaskName "LabInventory"`. After about 13 minutes, on the server run `inv stale --hours 0.2`. Then re-enable the task, run the sender, and check again. Finish with `inv revoke GHOSTBOX`.
- **Expect:** `GHOSTBOX` as `UNKNOWN (never reported)` throughout; the real laptop `OK`, then `STALE`, then `OK` again.
- **A failure means:** the silence rule has a hole. Check `inv stale` against `inv summary`'s `last_seen`.

### 7-6  One computer cannot report as another
- **Checks:** a token belongs to exactly one computer.
- **Why:** with a shared token, anyone who could read it from one laptop could send reports for every laptop, including an empty complete list that would erase a laptop's record.
- **Run / expect:** see the commands below. A report that claims `WIN11-01` but carries `TESTBOX`'s token gets `403`, `WIN11-01`'s `last_seen` is unchanged, and `TESTBOX` reporting as itself gets `200`.
- **The control matters:** the last step shows the token itself works. Without it, a broken token would also give an error and the test would prove nothing.
- **A failure means:** the collector isn't checking the name against the token. That is a security fault, and everything built on the inventory is suspect until it is fixed.

### 7-7  Replay, future dates and revocation
- **Checks:** (a) an old report can't be sent again; (b) a report dated in the future is refused; (c) refusals leave the stored state alone; (d) a revoked token stops working at once.
- **Why:** (a) otherwise a silent laptop could keep a recorded, clean report on a loop and always look fresh; (b) otherwise one report dated far ahead would lock out every genuine one, because nothing is newer; (c) otherwise an attacker could jam the rule with a bad report; (d) revocation is the response to a stolen laptop.
- **Run / expect:** see the commands below. Codes in order: `200, 409, 409, 400, 200, 403`.
- **A failure means:** which code is wrong tells you which rule is broken: a `200` in place of the first `409` is a replay hole, a `200` in place of `400` is a clock hole.

### 7-8  A user can't read the token or alter the sender
- **Checks:** a standard user can't read the token file, list the folder, change the sender script, or add a new file there.
- **Why:** the sender runs as SYSTEM, the most powerful account on the machine. Write access to its script would let any user run anything as SYSTEM, and read access to the token would let them send forged reports as this laptop.
- **Run:** sign in as your pyuser with a standard (not administrator) window. First prove it: `whoami /groups | findstr /i Administrators` must print nothing (or `Group used for deny only`). Then run each of these separately: `Get-Content "C:\ProgramData\LabInventory\token.txt"`, `Get-ChildItem "C:\ProgramData\LabInventory"`, `Add-Content -Path "C:\ProgramData\LabInventory\collect.ps1" -Value "# test"`, `New-Item -ItemType File -Path "C:\ProgramData\LabInventory\collect2.ps1"`.
- **Expect:** access denied on all four.
- **A failure means:** the folder permissions from step 6c did not apply. Stop and fix them with the SID commands before the laptop goes anywhere near real use.
- **Tip:** a sign-in screen message about Remote Desktop is unrelated: switch the VM window out of Enhanced session (View menu) or use `runas /user:LAB\<pyuser> powershell.exe`.

### 7-9  The collector's own logic (automated)
- **Checks:** 46 automated tests of the collector: authentication, replay, impersonation, history, incomplete scans, locations, flags, and the database upgrade.
- **Why:** these are the cases that are cheap to test by machine and expensive to find on a live system.
- **Run:** on the server, `python3 -I ~/safe-python-lab/inventory/test_collector.py`.
- **Expect:** `Ran 46 tests` and `OK`. Some `401`/`403` lines print above that, because tests deliberately send bad requests.

### 7-10  Stepping around the virtual-environment rule is detected
- **Checks:** a package installed outside any venv is flagged, with the user and the path.
- **Why:** the `require-virtualenv` setting is only a default. Any user can switch it off for one window with an environment variable, and nothing on the machine says so. We prove that, then prove we find out. See [known-gaps.md](known-gaps.md) for the real-world controls.
- **Run:** on the laptop, as your pyuser, in a **new** PowerShell window with no venv active: `$env:PIP_REQUIRE_VIRTUALENV = "false"`, then `python -m pip install --user lab-good`. Close the window (that removes the override). Run the sender as administrator, then `inv flagged`.
- **Expect:** a row with the reason `package outside a venv (user-site)`. In the lab this also found a forgotten `--user` install under the Administrator account.
- **A failure means:** the sender isn't labelling locations (check the file has the `location` logic, 5 lines) or the server code is old (`inv flagged` header should read `computer user reason name …`).

### 7-11  The flag follows reality
- **Checks:** when the package is removed, its flag goes away, and the history still has it.
- **Why:** a flag that never clears teaches people to ignore the list.
- **Run:** in a window with no venv active, `$env:PIP_REQUIRE_VIRTUALENV = "false"` then `python -m pip uninstall -y lab-good`, as each account that had one. Run the sender, then `inv flagged` and `inv who-has lab-good --history`.
- **Expect:** the flags are gone and the history shows a `removed_at` time on each removed row.

### 7-12  Every Python interpreter is found, with the right version
- **Checks:** the inventory lists each interpreter and each virtual environment's Python, and the versions are correct.
- **Why:** an unseen interpreter cannot be patched or retired, and a wrong version would give false comfort.
- **Run:** on the server `inv pythons`. Then on the **LAPTOP VM**, as yourself, check against the machine: `& "C:\Program Files\LabPython\3.13\python.exe" --version`, and for a venv, open `<venv folder>\pyvenv.cfg` in Notepad and read its `version` line.
- **Expect:** a `type` column; a `global` row of type `interpreter` for LabPython whose version equals what `--version` printed, and one `venv` row per virtual environment whose version equals its `pyvenv.cfg`.
- **A failure means:** no rows: the sender is the old file (`last-run.log` line count) or the container is old. Version differs from `--version`: tell me both values and the file's properties (`(Get-Item "C:\Program Files\LabPython\3.13\python.exe").VersionInfo | Format-List *`) and I will fix the parsing.

### 7-13  An out-of-policy Python is flagged
- **Checks:** the policy file drives the flags.
- **Why:** this proves the flag works without having to install an old Python.
- **Run:** on the server, edit `~/lab/inventory/python-policy.json` (`nano`): change `"approved_lines": ["3.13"]` to `["3.12"]`, save, then `inv flagged`. No restart is needed.
- **Expect:** every 3.13 interpreter appears with the reason `Python 3.13 is not an approved line (3.12)`.
- **Then restore it** (`"3.13"` again) and run `inv flagged`: those rows disappear. **A failure means:** the container does not see the new file (it should be at `~/lab/inventory/python-policy.json`).

### 7-14  A silent copy of an old Python is found and attributed
- **Checks:** a user's own old Python is reported with the user's name and location `other`.
- **Why:** this is the real-world case (Gap 3): a person installs their own interpreter. It also proves the respond tool can name them.
- **Run:** needs an old Python installer, which the lab deliberately does not have. Do it later with a throwaway venv instead: `python -m venv C:\Users\<you>\old-test` on the laptop, then edit that folder's `pyvenv.cfg` version line to `3.10.11` **only on a test copy** (never edit a real one), run the sender, then `inv pythons` and `inv flagged`. Delete the test folder and rescan afterwards.
- **Expect:** the row with your user name, version `3.10.11`, flagged as end-of-life (as of 2026-10-01) and not approved. After deleting the folder and rescanning, it is gone.
- **Honest limit:** this tests our reading of `pyvenv.cfg`, not a real old interpreter.

**Commands for 7-6 and 7-7**, run on the server in one terminal window. They use a throwaway computer name, so they do not touch your laptop's data.

> **RUN ON: SERVER VM** (`lab-server`, as `labadmin`).
```bash
sudo -v
inv() { sudo docker compose -f ~/lab/compose.yaml exec -T collector python /app/collector.py "$@" < /dev/null; }
cd ~/lab
T=$(inv enroll TESTBOX | tail -1); echo "${#T}"        # want 43
URL=https://packages.lab.internal/collect/report
C="-sk --resolve packages.lab.internal:443:127.0.0.1"
send() { curl $C -w '\nHTTP %{http_code}\n' -H "Authorization: Bearer $T" -H "Content-Type: application/json" -d "{\"computer\":\"TESTBOX\",\"sent_at\":\"$1\",\"scan_complete\":true,\"items\":[]}" $URL; }
```
**7-6, one computer cannot report as another.** The token belongs to `TESTBOX`; the report claims to be the real laptop, with an empty list, which would mark everything on it as removed if accepted:
```bash
NOW=$(date -u +%Y-%m-%dT%H:%M:%SZ)
curl $C -w '\nHTTP %{http_code}\n' -H "Authorization: Bearer $T" -H "Content-Type: application/json" -d "{\"computer\":\"WIN11-01\",\"sent_at\":\"$NOW\",\"scan_complete\":true,\"items\":[]}" $URL
inv summary      # the real laptop's last_seen must not have changed
send "$NOW"      # control: TESTBOX as itself is accepted
```
You want `403` with "this token belongs to a different computer", an unchanged `WIN11-01` row, then `200`. The control matters: without it a broken token would also give an error and the test would prove nothing.

**7-7, replay.** Measure every test from a baseline you set, not from "now" or from a variable set earlier (a shell variable is a snapshot; it does not keep up with the clock):
```bash
B=$(date -u +%Y-%m-%dT%H:%M:%SZ); send "$B"                                        # 200, the baseline
send "$B"                                                                          # 409: an exact copy is refused
send "$(date -u -d "$B 5 minutes ago" +%Y-%m-%dT%H:%M:%SZ)"                        # 409: anything older is refused
send "$(date -u -d '1 hour' +%Y-%m-%dT%H:%M:%SZ)"                                  # 400: too far in the future
send "$(date -u +%Y-%m-%dT%H:%M:%SZ)"                                              # 200: refusals did not jam the rule
inv revoke TESTBOX; send "$(date -u +%Y-%m-%dT%H:%M:%SZ)"; inv stale --hours 1     # 403, and REVOKED in the list
unset T
```
Expected codes in order: `200, 409, 409, 400, 200, 403`. Do not run `unset T` before the tests; an empty token gives `401`. The `TESTBOX` row stays in the list as `REVOKED`; the collector has no delete command on purpose, so history cannot be erased.

The collector's own logic is also covered by 46 automated tests: `python3 -I ~/safe-python-lab/inventory/test_collector.py` on the server, which should end in `OK`.

Register: [tests.md](tests.md). What the lab does not stop: [known-gaps.md](known-gaps.md).
