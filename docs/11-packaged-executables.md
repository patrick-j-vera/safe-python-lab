# 11. Packaged executables

**Status:** IT build machine chosen. Details proposed. Not yet tested.

**On the map:** piece 10 (Run control), plus the extension of pieces 11 and 12 to programs people share. Question: HOW and WHERE. Pain 3. The story version is [Scenario 2, route C](../scenarios/2-requesting-a-package.md).

## The scenario
`alex` (a Python user) turns `budget.py` into `budget.exe` and emails it to `rick`, who is not allowed to download packages and has no Python. Later, a library inside it is found to be vulnerable. A package query on Rick's laptop sees nothing, because the libraries are inside the file.

**PyInstaller**, the usual tool, copies the script, Python itself and every needed library into a program that runs without Python installed.

```
  alex's script --> IT build machine --> signed budget.exe --> shared by email, chat...
                      records every           |
                      library inside          v
                                        rick's laptop: runs only signed files

 later: flaw in a library --> look it up in the record --> find every copy by fingerprint
```
In software terms: only your CI server may produce release builds, and production runs only signed artifacts.

## The rule
Executables are built by IT's build machine, and laptops run only what it signed. People can share the result however they like. You control the file, not the channel.

| Option | Verdict |
|---|---|
| **IT build machine** | The record and signature come from a place users cannot alter |
| A wrapper script on laptops | Cheap, but the user can skip or edit it |
| Internal packages only | Clean, but casual users will share executables anyway |

## Build steps
| # | Step | Why |
|---|---|---|
| 1 | **Receive** the script or project and record the owner | Someone to contact later |
| 2 | **Identify libraries** from `pyproject.toml`, or imports for one script; stop if any is not approved | Unapproved code never enters a signed program |
| 3 | **Build a clean environment** from a hashed lockfile | Exact, repeatable versions; imports alone don't give versions |
| 4 | **Package as a folder** with IT's `.spec` file | Lets every file be signed |
| 5 | **Record** what went in | This is what answers a zero-day |
| 6 | **Sign** every `.exe`, `.dll` and `.pyd` lacking a trusted signature | Application control can then trust them |
| 7 | **Register** hashes (after signing), packages, Python version, owner, source fingerprint | Lets you recognize a renamed copy |
| 8 | **Return** a zip or signed installer | What Alex shares |

A **`.spec` file** is PyInstaller's build recipe, written in Python.

## Why not one file
A one-file build unpacks its libraries into a temporary folder at run time. Application control can block those unsigned parts even when the `.exe` is allowed.

## Recording the contents
In the `.spec`, after `a = Analysis(...)`. It checks each file's location before its name, so a user's `yaml.py` is not mistaken for the library:
```python
import sys
from pathlib import Path
from importlib.metadata import packages_distributions, version

project = Path(PROJECT_DIR).resolve()  # set by the build script
owners = packages_distributions()
found, own_code, unmatched = {}, set(), set()

for name, path, _ in [*a.pure, *a.binaries]:
    if path and path != "-" and Path(path).resolve().is_relative_to(project):
        own_code.add(name)
        continue
    top = name.replace("\\", "/").split("/")[0].split(".")[0]
    if top in owners:
        for dist in owners[top]:
            found[dist] = version(dist)
    elif top not in sys.stdlib_module_names:
        unmatched.add(top)
```
| Result | Meaning |
|---|---|
| `found` | Installed libraries and their versions |
| `own_code` | The user's own files |
| `unmatched` | Things nobody can account for: a person should look |

Write all three to JSON. Keep the build environment outside the project folder. Keep a full list from [cyclonedx-py](https://pypi.org/project/cyclonedx-bom) as a cross-check. Record the Python version separately: the list of packages does not include it.

Libraries loaded indirectly (for example `openpyxl` behind `pandas`) may need listing in `hiddenimports`, or the program fails when run.

## The build machine
- A Windows machine: PyInstaller does not cross-compile.
- Reset to a clean snapshot after each build, since it handles untrusted code.
- Keep the signing key where build jobs cannot read it. Whoever holds the key can make anything look approved.
- The lab uses a separate builder account on the LAPTOP VM. That does **not** provide this isolation.

## Stopping laptop builds
No setting reliably prevents compiling. Stop the result from running instead.

1. Offer packaging tools only to the build account.
2. Application control: run only files signed by trusted publishers or installed by IT. **Enterprise:** App Control for Business, which [Microsoft recommends over AppLocker](https://learn.microsoft.com/en-us/powershell/scripting/learn/application-control). **Lab:** AppLocker executable rules, DLL rules off.
3. No local administrator rights for users.
4. Scan for unregistered executables:
```sql
SELECT f.path, h.sha256, a.result
FROM file f JOIN hash h USING (path) LEFT JOIN authenticode a USING (path)
WHERE f.path LIKE 'C:\Users\%\%%' AND f.filename LIKE '%.exe';
```

### Turning on AppLocker safely
**AppLocker** is Windows' list of which programs may run. **Where:** `win11-analyst`, as administrator. Take a checkpoint first, so a bad rule cannot lock you out for good.

1. See what exists: `Get-AppLockerPolicy -Effective -Xml`.
2. Use your own policy, applied to the pilot laptop only.
3. Create the default rules, then a rule for your signing certificate.
4. Set executable rules to **Audit only** and make sure the Application Identity service is running.
5. Review event 8003 ("would have been blocked") in Event Viewer under *Applications and Services Logs > Microsoft > Windows > AppLocker*, add rules for legitimate programs, then enforce.

**A conflict to test:** a venv's `python.exe` sits in the user's folder, which the default rules do not allow. The likely fix is a publisher rule for the Python Software Foundation's signed `python.exe`. That also lets a user run an official Python they brought in themselves, so record it as a trade-off. Run Python tools as `python -m pip`, since `pip.exe` in a venv is unsigned.

Rules from several policies combine, and "Not configured" with rules present still enforces.

## Development and troubleshooting
Unfinished work runs as a script with the approved Python. Only sharing an executable needs the build machine.

- **Test build:** fast, shows full errors, not registered for sharing, signed with a test certificate that only the author's machine trusts.
- **Unsigned compiled files:** many libraries contain unsigned `.pyd` files. If application control checks libraries (App Control, or AppLocker DLL rules), imports can fail. The enterprise options are signing them during vetting or allowing them by hash.
- **pip launchers** such as `pytest.exe` can be blocked. Use `python -m pytest`.

Test on the lab laptop: create a venv, import `pandas`, and run a script with blocking enforced.

## Response
The advisory is matched against the register, then the scan finds the files. The owner rebuilds, and holders replace their copies.

## Gaps
- `.py` and `.pyz` files run through the approved Python.
- Unmanaged machines cannot be controlled or tracked.

## Check it worked
**Why:** packaging turns a library into a file people can pass around by email, and a file that has left the repository can no longer be recalled by removing a package. These tests show the controls follow the file.

| Test | Expected | Why it matters |
|---|---|---|
| **11-1** Build an executable on the laptop, then run it | Blocked | Only the IT build machine's output is trusted |
| **11-2** Build on the build machine, sign, run as a second user | Runs | The legitimate path works |
| **11-3** Rename the executable, then scan the machine | The scan still finds it, by hash | A rename must not hide it |
| **11-4** On the build machine, build a project that needs `lab-young` | The build fails: it can only use approved packages | The build machine obeys the same gate as everyone |
| **11-5** Flag a package, then look up executables built from it | The recorded contents list names them | The recall in guide 8 must reach executables too |

Register: [tests.md](tests.md).
