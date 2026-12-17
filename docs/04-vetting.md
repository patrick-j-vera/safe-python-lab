# 4. Vetting

**Status:** Run by hand on the lab (4-1, 4-2 passed). The decision logic (`vetting/evaluate.py`, `vetting/make_receipt.py`) is tested on sample files; the wrapper `scripts/vet-request.sh` is not yet proven end to end on the lab server. The scheduled vetting job and audit export are not written.

**On the map:** pieces 5 (Vetting) and 7 (Decision record). Question: WHAT. Pain 1. The story version is [Scenario 1](../scenarios/1-seeding-the-repository.md).

## Where this fits
```
1 VMs -> 2 Domain -> 3 Repository -> [4 Vetting] -> 5-6 Laptop -> 7-9 Follow-up
                                      ^ you are here
```

## The goal in plain words
Decide, with evidence, whether a package may move from staging to production. In software terms: a **CI pipeline** whose build artifact is "approval".

```
 request
    |
    v
 resolve ----> download ----> deny list ----> checks ----> decide
 (full list    (exact files)  (never allow)   (flaws, age,   |
  of packages)                                 license,      +-- reject
                                               behavior)     +-- review: two people
                                                             +-- pass
                                                                   |
                                                             signed receipt
                                                                   |
                                                             publish to approved
```
**Why it matters:** "approved" must be something you can show an auditor, not someone's opinion.

Run the steps by hand once. You will understand them, and they become the job's specification. Afterwards `scripts/vet-request.sh` does steps 1 to 6 for you (see "The shortcut" below), and [guide 4b](04b-prove-the-gate.md) proves the gate refuses what it should. **Do not move on to guide 5 until 4b passes.**

## Before you start
**You need:** the `vetting` user and its role from guide 3, step 8e. If you have not made them, do that first.

**Where:** `lab-server`, in `~/safe-python-lab`.

**Check the project folder is there:** `ls ~/safe-python-lab/vetting ~/safe-python-lab/lab-files`. If it says "No such file", copy it over with guide 3, step 2.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
cd ~/safe-python-lab
sudo apt install python3-venv
python3 -m venv ~/uvtool && ~/uvtool/bin/pip install uv     # uv, only to fetch Python 3.13
~/uvtool/bin/uv venv --clear --seed --python 3.13 ~/vet       # the tools environment, with pip
source ~/vet/bin/activate
~/uvtool/bin/uv pip install uv packaging twine guarddog
python --version                                             # must say 3.13
curl -fsSL -o ~/vet/bin/osv-scanner https://github.com/google/osv-scanner/releases/latest/download/osv-scanner_linux_amd64
chmod +x ~/vet/bin/osv-scanner
export QUARANTINE=http://127.0.0.1:8081/repository/pypi-quarantine/simple
```
- A **venv** keeps these tools out of the server's own Python.
- **Why Python 3.13:** GuardDog needs `pygit2` and `yara-python` versions with no ready-built files for 3.14, so installing on 3.14 tries to compile them and fails.
- A company would pin and verify these tool versions.

**Save the vetting password where pip and uv look for it.** It does not matter whether the venv is active for this.
1. Run `nano ~/.netrc` and type these three lines, with your real password and no angle brackets:
```
machine 127.0.0.1
login vetting
password <the vetting password>
```
2. Press **Ctrl+O**, **Enter**, **Ctrl+X**.
3. Lock the file, then test the login (`-n` tells curl to read the file):
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
chmod 600 ~/.netrc
curl -n -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8081/repository/pypi-quarantine/simple/lab-good/
```
`200` works, `401` wrong password or no such user, `403` missing privilege. The file is plain text, so this is acceptable only for a lab account on a restricted server.

**After reconnecting,** the venv, your folder and the variables are forgotten:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
source ~/vet/bin/activate
cd ~/safe-python-lab
export QUARANTINE=http://127.0.0.1:8081/repository/pypi-quarantine/simple
```

## Step 0: A work folder for each request
**Why:** every request leaves files behind (the resolved list, the downloaded wheels, evidence, a receipt). If two requests share a folder, the second overwrites the first, or an old wheel gets published by mistake. One folder per request keeps each one's evidence together, which an auditor later wants. The project folder holds only code. In software terms, this is a build directory per build.

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
mkdir -p ~/vet-work/lab-good-1.0.0/staging && cd ~/vet-work/lab-good-1.0.0
pwd
```
Every later step in this guide runs from that folder. If you reconnect, `cd` back into it. An earlier run that used `~/safe-python-lab` as its working folder is fine to finish there.

## Step 1: Take the request
Record who asked, which package and version, and why. For now write it down:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
echo "lab-good==1.0.0" > request.in
```
In a company this is a ticket. `pip` cannot create it: for a missing package it only says no matching version was found.

## Step 2: Resolve for the laptop, not the server
**Resolving** works out every dependency and its version. You ask for one package and may get twenty.

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
uv pip compile request.in --python-platform windows --python-version 3.13 \
  --generate-hashes --index-url "$QUARANTINE" -o requirements.txt
```
| Option | Meaning |
|---|---|
| `--python-platform`, `--python-version` | Work it out as if on the laptop, though this is Linux |
| `--generate-hashes` | Record a fingerprint of every file |

**Why uv here:** pip judges "only on Windows" dependencies by the machine it runs on, so it could miss some. uv runs only on this server and is never offered to users. Running pip on a Windows machine is the alternative, at the cost of another VM.

**You should see** a `requirements.txt` with `==` versions and `--hash` lines.

## Step 3: Download exactly that list
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
pip download -r requirements.txt --no-deps --require-hashes --only-binary=:all: \
  --platform win_amd64 --python-version 3.13 --index-url "$QUARANTINE" -d staging/
```
| Option | Why |
|---|---|
| `--no-deps` | Fetch what is listed and nothing extra |
| `--require-hashes` | Fail if any file differs from what was resolved |
| `--only-binary=:all:` | Ready-built packages only, so no code runs while installing |

## Step 4: Check the deny list
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
mapfile -t PINS < <(grep -oE '^[A-Za-z0-9._-]+==[^ \;]+' requirements.txt)
python3 ~/safe-python-lab/vetting/denylist.py "${PINS[@]}"
echo $?
```
The first line collects the `name==version` pairs from the file into a list. The second passes them to the checker. `echo $?` prints its exit code: `0` nothing denied, `1` reject, `2` nothing checked.

(An earlier version of this guide used `xargs` here. It reports `123` whenever the checker exits `1`, which hides a rejection from any script reading the code.)

- It runs on **every** resolved package, dependencies included.
- It is not the main gate: unapproved packages are already unavailable. It stops someone approving a known-bad one.
- Adding an entry does not remove a package already approved. Delete that from `pypi-approved` and follow guide 8.
- Change the list only through a reviewed commit, so there is a record.

## Step 5: Run the checks
| Check | Question | How | If it fails |
|---|---|---|---|
| Known flaw or malware | Has someone reported this? | OSV-Scanner | CVSS 7.0+ rejects, unscored goes to review, malware always rejects |
| Age | Has the world had time to notice? | `metadata.json` upload date | Under 14 days: hold |
| License | May we use it? | `License-Expression` inside the wheel | Unknown or not allowed: review |
| Behavior | Does the code act suspiciously? | GuardDog | Review |
| Contents | Does anything run unexpectedly? | List the wheel's files | Review |

**Advisory database for the fake packages.** Real databases know nothing about `lab-vuln`, so the project includes one record in `test-data/`. Load it:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo mkdir -p /opt/osv/osv-scalibr/PyPI && sudo chown -R $USER /opt/osv
python3 -c "import zipfile; zipfile.ZipFile('/opt/osv/osv-scalibr/PyPI/all.zip','w').write(__import__('os').path.expanduser('~/safe-python-lab/test-data/LAB-2026-0001.json'),'LAB-2026-0001.json')"
export OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/opt/osv
```
The folder name matters: current OSV-Scanner reads `osv-scalibr/PyPI/all.zip`. Run the `export` line again after reconnecting.

**There are two `requirements.txt` files, on purpose.** Both keep that name because the scanner uses it to recognise the format.

| File | Purpose |
|---|---|
| `~/safe-python-lab/test-data/requirements.txt` | Lists a known-bad package, to prove the scanner can find something |
| `requirements.txt` (your work folder) | The real request from step 2 |

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
osv-scanner scan source --offline -L ~/safe-python-lab/test-data/requirements.txt   # must report LAB-2026-0001
osv-scanner scan source --offline -L requirements.txt             # the real check
guarddog pypi scan staging/<file>.whl --output-format=json
unzip -l staging/<file>.whl          # what is inside
```
[OSV offline mode](https://google.github.io/osv-scanner/usage/offline-mode/) lets the check work without internet. `lab-vuln` is also on the deny list, so the test file above is how you see OSV catch it independently. A `.pth` file in the listing runs code every time Python starts.

**The limits live in `vetting/policy.toml`** (minimum age, allowed licenses), not in this guide, so a change is a reviewed commit and receipts record which version judged them.

**Fail closed:** if a tool crashes or times out, hold the package. No result is not a pass.

**No check proves a package is safe.** They lower the odds, which is why guide 7 still tracks where everything went.

## Step 6: Decide
| Outcome | Meaning |
|---|---|
| `pass` | Publish |
| `reject` | Stop, and tell the requester why |
| `hold` | Not enough evidence yet (too new, or a check failed to run). Try again later |
| `review` | Two named approvers, neither the requester; every exception expires |

When several apply, the strongest wins: reject, then hold, then review, then pass.

**Why a script judges first:** the same facts should always give the same suggestion, whoever runs it and however tired they are. The person still decides, and a decision that differs from the suggestion has to be recorded as an exception, with who approved it.

### The shortcut: steps 1 to 6 in one command
Once you understand the steps, this does them all, in a new work folder:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
source ~/vet/bin/activate
bash ~/safe-python-lab/scripts/vet-request.sh "lab-good==1.0.0"
```
It resolves, downloads, checks the deny list, scans for flaws and behavior, and prints a table ending in **Suggested outcome**. It publishes and signs nothing. It refuses to reuse a folder, so old files can't be mistaken for new ones.

## Step 7: Write and sign a receipt
**Why:** you need proof a year from now of what was decided, about which exact file, under which rules. A receipt is a small text file recording that, and the signature stops anyone editing it afterwards.

One receipt per wheel. It needs the evidence from steps 1 to 6 (`evaluation.json`, written by `evaluate.py`; the shortcut makes it for you). To make it by hand, from your work folder:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
source ~/vet/bin/activate
python3 ~/safe-python-lab/vetting/evaluate.py .      # reads the evidence files; run this if you did steps 1 to 5 by hand
```
That needs the evidence files `denylist.exit`, `osv.exit` and `guarddog/<file>.json`. Doing steps 4 and 5 by hand does not create them, so the shortcut is easier. Then:
```bash
python3 ~/safe-python-lab/vetting/make_receipt.py staging/lab_good-1.0.0-py3-none-any.whl pass "all checks clean"
cat receipt.json
```
The receipt records the file's `sha256`, the time, the policy version, the tool versions, every check's result, and your decision. If your decision differs from the suggestion, the script refuses unless you add `--override "who approved it, and why"`, and it records that too. Check the `sha256` matches the hash in `requirements.txt`.

Now sign it. The key is created once; `allowed_signers` lists which keys count as the vetting team:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
[ -f ~/vetting_key ] || ssh-keygen -t ed25519 -f ~/vetting_key       # once; choose a passphrase and save it
echo "vetting $(cat ~/vetting_key.pub)" > ~/vetting_allowed_signers
ssh-keygen -Y sign -f ~/vetting_key -n receipt receipt.json
ssh-keygen -Y verify -f ~/vetting_allowed_signers -I vetting -n receipt -s receipt.json.sig < receipt.json
```
You want `Good "receipt" signature for vetting`. The key's passphrase is asked for when signing, not when verifying. A **signature** proves the receipt has not changed since the key holder wrote it. Whoever holds the private key can approve anything, so keep it out of the repository. [Sigstore](https://www.sigstore.dev/) is stronger for public use but needs more infrastructure.

## Step 8: Publish
**Why:** this is the one action that makes a package available to users, so it is last and checks again first. It publishes only a file whose receipt is signed, says `pass`, and matches the file's actual hash.

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
WHL=staging/lab_good-1.0.0-py3-none-any.whl
ssh-keygen -Y verify -f ~/vetting_allowed_signers -I vetting -n receipt -s receipt.json.sig < receipt.json
python3 -c "import json,hashlib,sys;r=json.load(open('receipt.json'));print(r['sha256']==hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest(), r['decision'])" "$WHL"
```
You want `Good "receipt" signature ...` and then `True pass`. Anything else: stop.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
read -rsp "vetting password: " TWINE_PASSWORD; echo
export TWINE_PASSWORD
TWINE_USERNAME=vetting twine upload --repository-url http://127.0.0.1:8081/repository/pypi-approved/ "$WHL"
unset TWINE_PASSWORD
```
**twine** is the upload tool. Typing the password into the variable avoids mistyping it at twine's hidden prompt (a 401 error usually means a wrong password). The repository refuses to replace an existing version (`allow_once`), so a repeat upload fails: that is intended.

## Check it worked
Publishing `lab-good` is the easy half. The real test of a gate is what it refuses. Go on to [guide 4b](04b-prove-the-gate.md).
