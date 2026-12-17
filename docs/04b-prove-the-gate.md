# 4b. Prove the gate refuses

**Status:** Parts A to E passed on 2026-12-15 (see the register). Run by hand; the automated wrapper is not yet proven on the lab.

**On the map:** proves pieces 5, 6 and 7 refuse what they should. Question: WHAT. Pain 1. See [Scenario 1](../scenarios/1-seeding-the-repository.md) and [Scenario 2, route B](../scenarios/2-requesting-a-package.md).

## Where this fits
```
1 VMs -> 2 Domain -> 3 Repository -> 4 Vetting -> [4b Prove the gate] -> 5-6 Laptop -> 7-9 Follow-up
                                                    ^ you are here
```

## The goal in plain words
So far you have shown that the gate **lets a good package through**. That proves very little: a gate that approves everything would pass the same test. This guide proves the other half, that it **stops what it should**, and that a person cannot quietly get around it.

In software terms this is the negative test cases. A test suite with only happy paths tells you the feature runs, not that it is safe.

**Why do it before the laptop?** Everything from guide 5 on assumes that "approved" means something. If the gate leaks, you would build the rest on sand, and finding the leak later means unpicking laptop settings, inventory and audit records that all trusted it.

## How to run each test
1. **The expected result is written down first.** Compare what you get with it. Do not adjust the expectation to fit.
2. **A surprise is a finding, not a failure of yours.** Stop and record what happened (command, output). The fix is usually a rule or a script, and it is worth more than a passing test.
3. **Tick the test in [the test register](tests.md)** when it behaves as expected. The register is the sequential list of every test in the plan.

## Before you start
**Where:** `lab-server`. Check the foundations first, so a test failure means something about the gate and not a stopped container:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo bash ~/safe-python-lab/scripts/check-server.sh 3     # all PASS
source ~/vet/bin/activate
export OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/opt/osv
export QUARANTINE=http://127.0.0.1:8081/repository/pypi-quarantine/simple
curl -n -s -o /dev/null -w "%{http_code}\n" $QUARANTINE/lab-good/    # 200
ls /opt/osv/osv-scalibr/PyPI/all.zip                                 # the practice advisory database exists
```
You also need the newest project copy on the server (guide 3, step 2), so that `scripts/vet-request.sh`, `vetting/policy.toml` and `vetting/evaluate.py` are there:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
ls ~/safe-python-lab/scripts/vet-request.sh ~/safe-python-lab/vetting/evaluate.py
```

## Part A: Each sample package gets the outcome it was built for
**Why:** the six fake packages exist for this. Each has one flaw, so each exercises one rule. If a rule is broken, exactly one package comes out wrong, which tells you which rule.

| Request | Expected | The rule it exercises |
|---|---|---|
| `lab-good==1.0.0` | **pass** | Control: nothing wrong (you did this in guide 4) |
| `lab-vuln==2.0.0` | **pass** | The fixed version. Proves the deny list looks at versions, not just names |
| `lab-vuln==1.0.0` | **reject** | Deny list (a known-bad version) |
| `lab-young==1.0.0` | **hold** | Only 2 days old; policy wants 14 |
| `lab-gpl==1.0.0` | **review** | License not on the allowed list |
| `lab-suspicious==1.0.0` | **review** | Has a `.pth` file, which runs code every time Python starts |

Run them all. Each one creates its own work folder under `~/vet-work/`:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
for pair in "lab-vuln==2.0.0 PASS" "lab-vuln==1.0.0 REJECT" "lab-young==1.0.0 HOLD" "lab-gpl==1.0.0 REVIEW" "lab-suspicious==1.0.0 REVIEW"; do
  set -- $pair
  bash ~/safe-python-lab/scripts/vet-request.sh "$1" > "/tmp/vet-$1.log" 2>&1
  echo "$1   expected $2   got: $(grep -o 'Suggested outcome: [A-Z]*' "/tmp/vet-$1.log")"
done
```
Each request takes under a minute. **You want** every line's `got` to match `expected`.

If one differs, read its log, for example `cat "/tmp/vet-lab-young==1.0.0.log"`. The table inside shows which check disagreed, and the folder `~/vet-work/lab-young-1.0.0/` holds the raw evidence (`osv.txt`, `guarddog/`, and so on).

**A7 and A8: the deny list in isolation.** Quick checks that need no downloads. They test two promises: installers other than pip never get approved, and renaming tricks don't fool the list.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
python3 ~/safe-python-lab/vetting/denylist.py uv==0.13.15 poetry==2.0.0 conda==24.1.0; echo "exit=$?"
python3 ~/safe-python-lab/vetting/denylist.py Lab_Vuln==1.0.0; echo "exit=$?"
```
**Expected:** `DENIED` for each installer and `exit=1`; then `DENIED` for `Lab_Vuln` and `exit=1`. The first is the "pip only" decision made real; the second shows the list compares canonical names, so changing capitals or `_` for `-` doesn't get past it.

**Likely surprises, and what they mean:**
| You see | Meaning |
|---|---|
| `lab-vuln==1.0.0` shows PASS | The deny list was not read. Check `denylist.txt` in its folder. **A real defect** |
| Any package shows HOLD with an `ERROR` row | A tool failed to run (database, GuardDog, network). Good: it failed closed. Fix the tool, delete the folder, rerun |
| A package shows an unexpected GuardDog finding | GuardDog is heuristic and can flag harmless code. Read the rule name. That is normal noise, not a bug in the lab; record it in the register |
| "... already exists" | You ran that request before. `rm -r` the folder to repeat it |

## Part B: When a check breaks, the gate holds the package
**Why:** a security tool that crashes and says nothing is the most common way gates fail open. If the scanner can't load its database and the script reads "no errors" as "no problems", the worst packages get through exactly when something is broken. This is **failing closed**.

**B1. A broken scanner.** Point it at a database that does not exist:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/nonexistent VET_SUFFIX=-broken-scanner \
  bash ~/safe-python-lab/scripts/vet-request.sh "lab-good==1.0.0" | tail -12
```
**Type this as one command.** The `\` at the end of the first line joins it to the second. The broken setting must apply to this one run only. If it is typed on its own line, or with `export`, it stays set and every later test is held with `mkdir /nonexistent: permission denied`. **After this test, check:** `echo "$OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY"` must print `/opt/osv`. If it prints `/nonexistent` or nothing, run `export OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/opt/osv`.

**Expected: HOLD,** with an `ERROR` row for "Known flaws (OSV)". **If it says PASS, that is a real defect:** the scanner printed an error but the exit code looked fine. (You saw this on 2026-12-15: it printed "could not load db" and still reported 0 vulnerabilities.) The evaluator also reads the scanner's text for exactly that, so PASS here means a new failure wording we have not met.

**B2. Missing evidence.** Delete one result and judge the folder again:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
rm ~/vet-work/lab-vuln-2.0.0/guarddog/*.json
python3 ~/safe-python-lab/vetting/evaluate.py ~/vet-work/lab-vuln-2.0.0 | tail -3
```
**Expected: HOLD** (the folder's earlier result was PASS). No result is not a pass.

**B3. A package that doesn't exist.**
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
bash ~/safe-python-lab/scripts/vet-request.sh "no-such-package==1.0.0" | tail -6
```
**Expected: HOLD,** "no wheel in staging". Not a crash and not a pass. Pip's own message for this says only that no version was found, which is why the request step is a ticket in a real company.

## Part C: Receipts can't be quietly changed or reused
**Why:** the receipt is your evidence. It's worth something only if you can show it wasn't edited, that it describes the file that was actually published, and that nobody overrode a result without leaving a trace.

**Needs from guide 4, step 7:** the signing key `~/vetting_key` and the trusted-keys file `~/vetting_allowed_signers` (a file, not a folder). Check: `ls -l ~/vetting_key ~/vetting_key.pub ~/vetting_allowed_signers`. If only the last is missing, recreate it with `echo "vetting $(cat ~/vetting_key.pub)" > ~/vetting_allowed_signers`. Do not generate a new key: receipts you already signed would stop verifying.

Work in the folder of the second passing package, `~/vet-work/lab-vuln-2.0.0` (recreate it with the shortcut if you removed its evidence in B2):
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
cd ~    # leave the folder first: deleting the folder you stand in breaks the shell ("getcwd" errors) and makes the scanner fail
rm -rf ~/vet-work/lab-vuln-2.0.0
bash ~/safe-python-lab/scripts/vet-request.sh "lab-vuln==2.0.0" | tail -3
cd ~/vet-work/lab-vuln-2.0.0
WHL=staging/lab_vuln-2.0.0-py3-none-any.whl
python3 ~/safe-python-lab/vetting/make_receipt.py "$WHL" pass "fixed version of the lab example"
ssh-keygen -Y sign -f ~/vetting_key -n receipt receipt.json
ssh-keygen -Y verify -f ~/vetting_allowed_signers -I vetting -n receipt -s receipt.json.sig < receipt.json
```
**C1. Expected:** `Good "receipt" signature for vetting`.

**C2. One character changed.** Edit a copy, not the original:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sed 's/"decision": "pass"/"decision": "pasx"/' receipt.json > tampered.json
ssh-keygen -Y verify -f ~/vetting_allowed_signers -I vetting -n receipt -s receipt.json.sig < tampered.json; echo "exit=$?"
```
**Expected:** a "Could not verify signature" message and a non-zero exit. If it says `Good`, the signature isn't protecting anything.

**C3. A different file, same receipt.** Pretend someone swaps the approved file for a different one (the `lab-young` wheel from Part A) while keeping the genuine `lab-vuln` receipt. Stay in the **lab-vuln** folder, because that is where `receipt.json` is. The `lab-young` wheel is only named at the end of the command, and `lab-young` has no receipt yet (C4 creates one). This is the same hash comparison guide 4, step 8 uses.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
cd ~/vet-work/lab-vuln-2.0.0
python3 -c "import json,hashlib,sys;r=json.load(open('receipt.json'));print(r['sha256']==hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest(), r['decision'])" ~/vet-work/lab-young-1.0.0/staging/lab_young-1.0.0-py3-none-any.whl
```
**Expected: `False pass`.** The receipt is genuine but describes another file. Publishing must stop here. In software terms: an artifact checksum mismatch.

**C4. An exception leaves a trace.** From the `lab-young` folder (suggested outcome HOLD), try to approve it anyway:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
cd ~/vet-work/lab-young-1.0.0
python3 ~/safe-python-lab/vetting/make_receipt.py staging/lab_young-1.0.0-py3-none-any.whl pass "wanted it quickly"
```
**Expected:** a refusal telling you to add `--override`. Then:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
python3 ~/safe-python-lab/vetting/make_receipt.py staging/lab_young-1.0.0-py3-none-any.whl pass "needed for demo" --override "approved by A and B, 2026-12-15"
grep -E '"(suggested|decision|override)"' receipt.json
```
**Expected:** `suggested: hold`, `decision: pass`, and the override text. The exception is now visible to anyone who reads the receipt. **Do not publish this one.** It exists to prove the record. Delete the folder afterwards: `rm -r ~/vet-work/lab-young-1.0.0`.

*Policy note:* the lab lets one person override. A company requires two named approvers, neither the requester (guide 4, step 6). This lab test only shows that the override is recorded.

## Part D: The repository enforces the rules, too
**Why:** the vetting scripts are not the only control. The repository must also refuse things, so a mistake or a bypass in the scripts doesn't become a leak. This is defense in depth.

**D1. Publish the second good package.** From `~/vet-work/lab-vuln-2.0.0`, do guide 4, step 8 (verify, hash check, `twine upload`). **Expected:** the upload succeeds.

**D2. Publishing the same version again is refused.**
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
cd ~/vet-work/lab-vuln-2.0.0
read -rsp "vetting password: " TWINE_PASSWORD; echo; export TWINE_PASSWORD
TWINE_USERNAME=vetting twine upload --repository-url http://127.0.0.1:8081/repository/pypi-approved/ staging/lab_vuln-2.0.0-py3-none-any.whl
unset TWINE_PASSWORD
```
**Expected: an error** (HTTP 400, "already exists" or similar). The repository is set to `allow_once`, so an approved file can't be silently swapped for another with the same name.

**D3. Unapproved packages are invisible to users.** Ask the **virtual** repository, the one users will use, for every package. Use your Nexus `admin` password, because `vetting` is not allowed to read this repository (that restriction is tested in Part E):
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
read -rsp "Nexus admin password: " PW; echo
for p in lab-good lab-vuln lab-young lab-gpl lab-suspicious no-such-package; do
  echo "$p  $(curl -s -o /dev/null -w '%{http_code}' -u "admin:$PW" http://127.0.0.1:8081/repository/pypi-virtual/simple/$p/)"
done
unset PW
```
**Expected:** `200` for `lab-good` and `lab-vuln`, and `404` for all the others. Then check that the **rejected 1.0.0** is absent from the page of `lab-vuln` that users see:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
read -rsp "Nexus admin password: " PW; echo
curl -s -u "admin:$PW" http://127.0.0.1:8081/repository/pypi-virtual/simple/lab-vuln/ | grep -o 'lab_vuln-[0-9.]*-py3-none-any.whl' | sort -u
unset PW
```
**Expected:** only `lab_vuln-2.0.0-py3-none-any.whl`. This is the core promise of the whole design: users can reach only what was approved.

## Part E: Who can reach what
**Why:** Parts A to D prove what gets *in*. This proves who can get *out* and who can change things. A good package is no use if anyone can read the quarantine, or if a normal user can publish.

**First, finish the sign-in setup.** Open [`03-repository.md`](03-repository.md) and go to the section **"Step 8: Control who can read what"**. Do the four paragraphs headed **8a, 8b, 8c and 8d**. (8e, the vetting account, you already did.) In plain words:

| Step | What you do | Where |
|---|---|---|
| 8a | Create a lookup account `svc-nexus` | SERVER VM (terminal) |
| 8b | Create the LDAP connection in Nexus, trust its certificate, press **Verify** | Nexus web page |
| 8c | Move **LDAP Realm** to Active, below Local Authenticating, **Save** | Nexus web page |
| 8d | Map the `PyUsers` group to a role with two read privileges | Nexus web page |

That guide waited for this point because testing it needs a published package, which you now have. **Without 8b and 8d, every domain user gets `401`**, because Nexus doesn't yet know the domain exists.



**After any change to a role, restart Nexus before testing** (`cd ~/lab && sudo docker compose restart nexus`, then wait 1-2 minutes). Nexus caches permissions, so results right after an edit can be stale.

**Pick the test accounts first.** E1 and E2 need one domain user **in** `PyUsers` and one **not in** it. Names don't matter; membership does (the guide uses `brock` in, `rick` out). Check which is which before reading any result:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo samba-tool group listmembers PyUsers
```
A `403` for a user is a valid pass in E2 only if this list does **not** contain them and a member gets `200` in E1. If the member also gets `403`, the role has no privileges (guide 3, step 8d "Prove the role exists"). Paste each test as **one line**: a pasted line that wraps prints two codes (for example `400` then `0`).

Then, **on SERVER VM**. `curl` asks for each password:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
B=http://127.0.0.1:8081
curl -s -o /dev/null -w "E1 brock reads approved:        %{http_code}  (want 200)\n" -u brock $B/repository/pypi-virtual/simple/lab-good/
curl -s -o /dev/null -w "E2 rick reads approved:         %{http_code}  (want 403)\n" -u rick  $B/repository/pypi-virtual/simple/lab-good/
curl -s -o /dev/null -w "E3 brock reads quarantine:      %{http_code}  (want 403)\n" -u brock $B/repository/pypi-quarantine/simple/lab-good/
curl -s -o /dev/null -w "E4 nobody signed in:           %{http_code}  (want 401)\n" $B/repository/pypi-virtual/simple/lab-good/
curl -s -o /dev/null -w "E5 vetting reads approved:     %{http_code}  (want 403)\n" -n $B/repository/pypi-virtual/simple/lab-good/
curl -s -o /dev/null -w "E6 brock uploads:               %{http_code}  (want 403)\n" -u brock -F "pypi.asset=@$HOME/vet-work/lab-vuln-2.0.0/staging/lab_vuln-2.0.0-py3-none-any.whl" "$B/service/rest/v1/components?repository=pypi-approved"
```
| Test | Why it matters |
|---|---|
| E1 | A member of `PyUsers` can do their job |
| E2 | A domain user **not** in the group gets nothing: group membership is the control |
| E3 | Users never see unchecked packages |
| E4 | Anonymous access is off, so every download has a name attached (that is what makes attribution possible in guide 6) |
| E5 | The vetting account can write to approved but not read what users see: least privilege |
| E6 | A normal user can't publish, even by calling the upload interface directly, which is the bypass someone would try |

**E7. Rate limiting works.** After turning it back on (below), five wrong passwords in a row for one user should end in `429`. Wait a few minutes before retesting that user: while the lockout lasts, even a correct password is refused, which can look like a permissions problem.

After Part E, **turn login rate limiting back on** if you disabled it for testing: `sed -i '/nexus.auth.ratelimit.enabled/d' /nexus-data/etc/nexus.properties` inside the Nexus container's data folder, then restart Nexus. (Repeated `401` answers while testing can trigger `429`.)

`401` means the login or LDAP connection failed; `403` means signed in but not allowed. If E1 gives 401, check the LDAP **Verify** button and `sudo docker compose logs nexus`.

## The gate: do not go on until
- [ ] Part A: all six requests got their expected outcome
- [ ] Part B: a broken scanner, missing evidence and an unknown package all end in HOLD
- [ ] Part C: a tampered receipt fails, a swapped file fails the hash check, an exception shows in the receipt
- [ ] Part D: a repeat publish is refused; only approved files are visible in the virtual repository
- [ ] Part E: E1 to E6 all as expected

Then record the results in [the test register](tests.md) and take a checkpoint (YOUR PC, both VMs shut down with `Stop-VM ... -Force`):
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Checkpoint-VM -Name win11-analyst,lab-server -SnapshotName "04-gate-proven"
```
**Why a checkpoint here:** this is the point where the server side is finished and trusted. If guide 5 or 6 goes wrong, you can return to a repository you know works.

**Cleaning up:** `~/vet-work/` holds one folder per request. Keep the folders of anything you published (they are the audit trail for it). The test ones (`-broken-scanner`, `no-such-package-1.0.0`, `lab-young-1.0.0`) can go. The lab's `~/safe-python-lab/requirements.txt`, `staging/` and `receipt.json` from your first run were the earlier layout and can be removed once you are sure `lab-good` is published.
