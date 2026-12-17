# 5. Managed Python and VS Code

**Status:** Run on the lab. 5-1 to 5-6 passed. 5-7 is recorded as a known gap: a standard user can install their own Python (see [known gaps](known-gaps.md), Gap 3).

**On the map:** piece 8 (Laptop settings), with piece 2 delivering the rules. Question: HOW. Pain 3.

## Where this fits
```
1 VMs -> 2 Domain -> 3 Repository -> 4 Vetting -> [5-6 Laptop] -> 7-9 Follow-up
```

```
 win11-analyst
   C:\Program Files\LabPython\3.13   one approved Python (users cannot change it)
        |
        +-- C:\Users\brock\projects\budget\.venv   brock's packages for one project
   VS Code (system install) + three named extensions
```

## What you are building
One approved Python that users cannot alter, and an editor that accepts only chosen extensions.

## Why it matters
Controlling packages means little if users can bring any interpreter, or an extension that fetches code its own way. An extension runs with the user's permissions, like any program.

## Before you start
The laptop has joined the domain (guide 2), with the internet card connected for downloads.

## Step 1: Download Python on a connected machine
**Where:** `win11-analyst`, administrator PowerShell. First install the Python install manager from [python.org](https://www.python.org/downloads/). It is the official tool that fetches and installs Python versions; `py` is its command.
The [Python install manager](https://docs.python.org/3.14/using/windows.html) can prepare an offline copy:
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
py install --download=C:\PyIndex 3.13
```
This saves Python's files into a folder instead of installing them. It mirrors a company: IT fetches once, checks, and hands out copies internally.

**You should see** an `index.json` file in `C:\PyIndex`.

## Step 2: Install it where users cannot change it
**Where:** `win11-analyst`, administrator PowerShell.
On the laptop, as administrator:
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
py install --source="C:\PyIndex\index.json" --target="C:\Program Files\LabPython\3.13" 3.13
```
- **Why `Program Files`:** standard users can read and run it but not modify it, and application control trusts the location.
- **`--target`** does not register the runtime, so `py` will not list it. Add it to PATH or a shortcut by script.

| Option | Verdict |
|---|---|
| **Admin-installed copy** | Controlled and consistent |
| Each user installs their own | Less work, but users control the files and versions |

In a real organization, MECM or a similar tool pushes this to every laptop. The lab uses a Group Policy startup script.

**Step 2b: Put it on the machine path.** `--target` installs the files but does not register them, so a user typing `python` finds nothing. Add the folder to the **machine** path (administrators only), not the user path, which a user could edit to point at another Python.
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell (as administrator).
```powershell
$p = "C:\Program Files\LabPython\3.13"
$keep = [Environment]::GetEnvironmentVariable("Path","Machine") -split ";" | Where-Object { $_ -and $_ -notmatch "LabPython" }
[Environment]::SetEnvironmentVariable("Path", (($keep + $p + "$p\Scripts") -join ";"), "Machine")
[Environment]::GetEnvironmentVariable("Path","Machine") -split ";" | ForEach-Object { "[$_]" } | Select-String "LabPython"
```
**You should see two separate lines:** `[C:\Program Files\LabPython\3.13]` and `[...\3.13\Scripts]`. The command removes any old `LabPython` entry first, so running it again repairs a broken entry instead of skipping it. (An earlier "add only if missing" version left a malformed entry in place: the folder name was present, so it was never fixed, and `python` was not found.) Also check `Get-Command python -All`: the first line should be under `LabPython`.
Sign users out and in again: a running session keeps its old path. **Check:** as `LAB\brock`, in a new window, `python --version` prints `3.13.x`. If it does not, first run `Test-Path "C:\Program Files\LabPython\3.13\python.exe"`: `False` means Step 2 did not finish.

## Step 3: Install VS Code for all users
**Why this way:** VS Code is a program that runs with the user's permissions, so where it is installed decides who can change it. The **system** installer puts it in `C:\Program Files`, where standard users can run it but not alter it. The **user** installer puts it in the user's own folder, where they can. The download is the one moment you trust something from the internet, so you check who signed it before you run it. The same idea as vetting a package.

**Where:** `win11-analyst`, signed in as the lab administrator, with the internet card connected.

**3a. Download the system installer.** Open Edge and go to [code.visualstudio.com/Download](https://code.visualstudio.com/Download). Choose **Windows**, then **System Installer, x64** (not "User Installer", and not Arm64 unless the VM is Arm). Do not use an installer from any other site. It saves to `Downloads`. **Check the file name:** `VSCodeSetup-x64-<version>.exe` is the system installer (right). `VSCodeUserSetup-x64-<version>.exe` is the user installer (wrong): if you run it as administrator it warns "This User Installer is not meant to be run as an Administrator". Answer **No**, delete it, and download the other one.

**3b. Check who signed it.**
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell (as administrator).
```powershell
cd $env:USERPROFILE\Downloads
$f = Get-ChildItem VSCodeSetup-x64-*.exe | Sort-Object LastWriteTime | Select-Object -Last 1
Get-AuthenticodeSignature $f | Format-List Status, SignerCertificate
(Get-FileHash $f -Algorithm SHA256).Hash
```
**You should see** `Status : Valid` and a signer that names **Microsoft Corporation**. Anything else: stop, delete the file and download again. Write down the version and the SHA256 hash. They are your record of what was installed.

**3c. Install it.**
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell (as administrator).
```powershell
Start-Process $f.FullName -ArgumentList "/VERYSILENT","/MERGETASKS=!runcode" -Wait
Test-Path "C:\Program Files\Microsoft VS Code\Code.exe"
```
`/VERYSILENT` installs with no windows. `/MERGETASKS=!runcode` stops it launching at the end. **You should see** `True` from the last line. If you prefer the wizard, double-click the installer instead, and make sure the path is `C:\Program Files\Microsoft VS Code`.

| Option | Verdict |
|---|---|
| **System installer from the vendor's site, signature checked** | Controlled, small, and auditable |
| `winget install Microsoft.VisualStudioCode --scope machine` | Same result with fewer clicks, if winget works in your VM. It still installs for all users |
| User installer | Easiest, but the user owns the files. Do not use it |

In a real organization, a tool such as MECM pushes this to every laptop, and updates go through the same approval as packages. For the lab, note the version you installed.

**Check:** sign in as `LAB\brock`, open VS Code from the Start menu, then **Help > About** to see the version. Try to edit a file in `C:\Program Files\Microsoft VS Code`. It should be refused.

## Step 4: Allow only named extensions
An **extension** is a plug-in, and it can run any code the user can. **Where:** `lab-server`, using the policy from guide 2 step 8.

Version 1.96 and later has an [AllowedExtensions policy](https://code.visualstudio.com/docs/enterprise/extensions). Save as `vscode-policy.json` and load it into the policy from guide 2:
```json
[{"keyname": "Software\\Policies\\Microsoft\\VSCode", "valuename": "AllowedExtensions", "class": "MACHINE", "type": "REG_SZ", "data": "{\"ms-python.python\": true, \"ms-python.vscode-pylance\": true, \"ms-python.debugpy\": true}"}]
```
| Extension | Job |
|---|---|
| Python | Run scripts and choose the interpreter |
| Pylance | Code completion and error highlighting |
| Python Debugger | Step through code |

- A syntax error in the value means the restriction is **not applied**, so always test a blocked extension.
- Name each extension. Allowing the whole `ms-python` publisher would also admit its environment manager extension, which can use uv and Conda. Test that the three listed work without it.
- If that extension is needed later, set `python-envs.alwaysUseUv` to `false` (it defaults to `true`) and keep `python-envs.defaultPackageManager` on `ms-python.python:pip`. Users can change these settings, so they are not the control.
- `gpo load` can merge or replace. Check `--help` so this does not remove earlier settings.

**Alternative:** ship a preloaded VS Code and block the marketplace. Simpler, but slower to update.

## Step 5: Teach the project habit
**Where:** `win11-analyst`, signed in as `LAB\brock`. A **venv** (virtual environment) is a private folder of packages for one project, like `node_modules`.
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
mkdir $env:USERPROFILE\projects\budget; cd $env:USERPROFILE\projects\budget
& "C:\Program Files\LabPython\3.13\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install lab-good
```
- **venv:** keeps this project's packages in `.venv`.
- Calling the venv's `python.exe` directly avoids the activation script, which PowerShell may refuse to run.

A venv separates projects. **It is not a security barrier:** code inside it can still read all your files. The last command works only after guide 6.

**Watch for:** application control (guide 11) can block programs inside a user's folder, including the venv's own `python.exe`. Test them together.

## Check it worked
**Why:** a restriction you have not tried to break is only a wish. Each test below is an attempt to do what a user might do, signed in as `LAB\brock`, not as an administrator.

| Test | Expected | Why it matters |
|---|---|---|
| **5-1** `python --version` using the protected Python | Works | Users can do their work |
| **5-2** Try to change or delete a file inside `C:\Program Files\LabPython\3.13` | Access denied | A Python users can edit is a bypass: they could add a package without the repository |
| **5-3** Make a venv in a project folder and run its `python.exe` | Works | Day-to-day use still works under the restrictions |
| **5-4** In VS Code, install each of the three named extensions | Each installs | The allowed set is usable |
| **5-5** Try to install any other extension, and the environment manager extension by name | Refused | Proves the policy was applied. A typo in its value silently turns the restriction off |
| **5-6** `gpupdate /force`, reboot, repeat 5-5 | Still refused | Proves it comes from policy, not from a one-time setting |
| **5-7** Try to run a second Python installer from the Downloads folder | **Record what happens.** It is expected to be blocked only after guide 11's application control | Honest gap: until then, a user can add another Python. Write it down; do not assume |

Register: [tests.md](tests.md).
