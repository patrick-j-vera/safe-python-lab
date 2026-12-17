# Known gaps: what the lab does not stop, and how a real organisation would

A control you have not tried to break is an assumption. This page lists every weakness we found by trying, what it lets a user do, what we did about it in the lab, and what would close it in a real company. Each gap has a test number in [tests.md](tests.md).

**Reading guide.** Controls come in three kinds:
- **Preventive**: the action cannot happen (a firewall rule, an approved-programs list).
- **Detective**: the action can happen but we find out (the inventory in [guide 7](07-inventory.md)).
- **Corrective**: we can undo or contain it (the response workflow in guide 8).

A strong design has a preventive control for what matters most and a detective control for everything else. A *setting* the user can change is neither: it is a **default**, and it only works while nobody changes it.

---

## Gap 1: the virtual-environment rule is a default, not a lock

**What we set up.** In guide 6, `C:\ProgramData\pip\pip.ini` contains `require-virtualenv = true`. Outside a venv, `pip install` refuses (test 6-6, passed).

**What we found (test 7-1, 2026-12-16).** A standard user can switch the rule off for one command, without any special rights:
```powershell
$env:PIP_REQUIRE_VIRTUALENV = "false"          # this window only
python -m pip install --user lab-good           # installs into their own profile folder
```
**Why it works.** pip reads its settings from several places and the person running the command wins every conflict, strongest first:

| Order | Where the setting comes from | Who controls it |
|---|---|---|
| 1 (wins) | Command-line flag (`--index-url …`) | The user, every time |
| 2 | Environment variable (`PIP_…`) | The user, per window or per profile |
| 3 | The user's own config file | The user |
| 4 (loses) | The machine-wide config (`C:\ProgramData\pip\pip.ini`) | The administrator |

Our rule lives at the bottom. In software terms it is a default argument that any caller can override. No pip setting can change that order.

**What it lets a user do.** Install an approved package into a place we do not watch: the user's profile folder or the global Python folder, instead of a project venv. The package still came from our repository, because of the network cut-off (Gap 2). So the damage is limited to hygiene and visibility: it is harder to tell which project uses what, and uninstalling or patching is messier. We rate it **low severity**.

**What the lab does about it: detect it.** The sender classifies every `site-packages` folder it finds:

| Location | How the sender decides | Policy |
|---|---|---|
| `venv` | A `pyvenv.cfg` file sits two folders above `Lib\site-packages` | Allowed |
| `user-site` | The path contains `\AppData\Roaming\Python\` | Flagged |
| `global` | Under `C:\Program Files\LabPython` or `C:\Python*` | Flagged (except `pip`, `setuptools`, `wheel`: Python's own tooling) |
| `other` | Anything else | Flagged |

On the server, `inv flagged` lists each breach with its reason, the user, the computer and the date it first appeared. This is **detective**: it does not stop the install, it makes it visible within one reporting interval (15 minutes).

**How a real organisation controls it** (strongest first):

| Control | What it does | Limits |
|---|---|---|
| **Managed developer environments** (cloud workspaces, dev containers, virtual desktops) | Users never get a general Python on their laptop; the environment is built from an approved image each time | Costs the most; changes how people work |
| **Application control** (Windows AppLocker, or WDAC / "App Control for Business") | Only approved programs and libraries may run. Can block running anything out of user-writable folders such as `AppData` | Python itself is approved, so it cannot stop `python -m pip` on its own. Needs careful rules for venvs in project folders |
| **Endpoint detection and inventory** (Tanium, an EDR agent, Intune inventory, osquery fleets) | Same idea as our sender, at scale, with alerting and dashboards | Detective only |
| **Compliance gating** (Intune compliance plus conditional access) | A computer that reports a breach loses access to the repository or the internal network until it is fixed | Needs device management we only approximate in the lab |
| **A Python build that enforces the rule** (an `EXTERNALLY-MANAGED` marker file, PEP 668, in the approved Python's standard library folder makes pip refuse installs outside a venv) | A user must pass an explicit `--break-system-packages` flag, and an environment variable does not switch it off | **Untested here.** We have not verified how it treats `--user` on this Python. Test before relying on it |

Nothing in the table fully prevents a determined user from deleting a venv marker or installing from a folder. That is why the inventory stays on even where a preventive control exists.

---

## Gap 2: the repository redirect can also be overridden (and the network is what stops it)

**What we set up.** `index-url` in the same `pip.ini` points pip at `https://packages.lab.internal/repository/pypi-virtual/simple`.

**What a user can do.** Override it with a flag or variable, exactly as in Gap 1:
```powershell
python -m pip install requests --index-url https://pypi.org/simple
```
**Why it fails in the lab.** The laptop has no internet route. The request to `pypi.org` cannot connect (test 1-1; 6-7). The redirect itself would not stop a user. **The network does.**

**The honest weakness of the evidence.** Tests 1-1 and 6-7 prove "this laptop has no internet at all", not "PyPI is blocked". A real laptop can reach the internet for email and browsing, so a real control must block *only* the package sources.

**How a real organisation controls it:**
| Control | Notes |
|---|---|
| **Firewall or proxy allow list** | The laptop may reach only approved destinations. `pypi.org`, `files.pythonhosted.org` and similar are not on the list. Preventive, and the right primary control |
| **DNS filtering** | Cheap, but bypassable with an IP address or another resolver. A supplement, not a control |
| **TLS-inspecting proxy** | Sees and filters package downloads inside HTTPS. Heavy; needs its own certificate trust (see guide 6) |
| **Mirror all package sources internally** | People never need to leave: PyPI, npm, containers, all through the repository |

**Stronger lab test we plan:** internet on for the laptop, only PyPI blocked by a firewall rule on the server or host. It would show that a rule, not a missing adapter, is doing the work. Not yet run.

---

## Gap 3: a standard user can install their own Python (test 5-7)

The Python install manager (`py`) does not need administrator rights. A user can install a second, unapproved Python in their profile. Our rules about `pip.ini` apply to *any* Python on the machine, but a user's own copy has no venv rule problem of its own.

**Where Python itself comes from.** The lab fetches the approved Python once with the install manager and IT installs it ([guide 5](05-runtime-and-vscode.md)). Approved Python builds are not yet held in the repository or vetted like packages, so nothing stops a user reaching python.org except the network cut-off (Gap 2) and, in production, run control. Hosting vetted Python builds is a proposed design, recorded in [decisions](decisions.md).

**Control in a real organisation:** application control (only the approved interpreter path may run) plus the network cut-off. Lab guide 11 covers the packaged-executable side. **Detective:** the sender reports any `site-packages` folder it finds, so a second Python's packages show as `global` or `other`. It also reports every `python.exe` it finds, with its version, so an unapproved or end-of-life interpreter shows in `inv flagged` ([guide 7, Step 10](07-inventory.md)).

---

## Gap 4: the repository password sits in plain text on the laptop (test 6-12)

For the lab, `_netrc` holds the domain password readable by that user. Anyone with a copy of the file has that login.

**Control in a real organisation:** no password at all. Either a short-lived token issued per user, the Windows credential store (the `keyring` library backed by Credential Manager), or domain sign-in (Kerberos) so nothing is stored. The lab will move to keyring.

---

## Gap 5: inventory comes from the computer being inventoried

The sender runs on the laptop and says what is installed there. A fully compromised laptop can lie, and a quiet one can stay quiet.

What the lab does about it:
- **Silence is shown, not hidden.** `inv stale` lists computers that stopped reporting, and `UNKNOWN` for ones that never did (test 7-5).
- **A second, independent source.** The repository's own log records who downloaded what and from which address. If the two disagree, someone is wrong.
- **Tokens are per computer.** A stolen token lets someone report as that one computer only, and `inv revoke` retires it.
- **A broken scan cannot erase history.** An incomplete scan adds but never removes.

**In a real organisation:** a device certificate that the laptop's TPM protects, so the sender cannot be run from another machine, plus an agent that is itself monitored, plus network logs as the second source.

---

## Gap 6: the report channel authenticates the computer, not the data

The token proves the report came from the enrolled sender. It does not prove the numbers are true. That is Gap 5 again, and why the design keeps two sources.

---

## Summary

The "Piece" column uses the numbers from the [README key](../README.md#key-to-the-numbers). Gap 3 is also the reason piece 10 (run control) is marked as not built.

| Gap | Piece | Severity in the lab | What stops it today | What a real company adds |
|---|---|---|---|---|
| 1 Venv rule can be overridden | 8 Laptop settings | Low | **Detected** (`inv flagged`, test 7-10) | App control, managed environments, compliance gating |
| 2 Index can be overridden | 9 Network control | Medium if the network were open | **Network cut-off** (stronger test planned) | Firewall allow list, proxy |
| 3 Own Python | 10 Run control | Medium | Network, detection | App control |
| 4 Password in `_netrc` | 8 Laptop settings | Medium | None in the lab; file permissions only | Keyring or domain sign-in |
| 5, 6 Reports can lie | 11 Inventory | Medium | Two sources, silence shown, per-computer tokens | Hardware-bound certificates, network logs |
