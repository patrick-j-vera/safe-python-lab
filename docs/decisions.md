# Decisions

Each row is a choice made, what was passed over, and why. "Proposed" means not yet built or tested in the lab; "Decided" means chosen and used.

| Decision | Alternative | Reason | Status |
|---|---|---|---|
| Real Windows laptop | Linux containers | Most laptops run Windows | Decided |
| 16 GB lab | 8 GB | Room for Windows and Nexus | Decided |
| Windows 11 Pro host, Hyper-V | VirtualBox, VMware | Built in and scriptable | Decided (works) |
| Ubuntu Server 26.04 | 22.04 | Newer Samba for the policy commands | Decided (works) |
| Windows 11 Enterprise, not LTSC | LTSC | Matches office laptops | Decided (works) |
| Require a virtual environment for pip installs | Written rule only | Keeps projects separate; a guardrail, not a lock | Decided (works; a default, see known gaps) |
| Samba AD | Windows Server | One less VM | Decided (works for the policies used) |
| Group membership gates downloads first; restricting who may run Python comes later | Gate both at once | Easier to demonstrate and test; downloads alone do not stop Python already installed | Decided (works) |
| Nexus Community | devpi, pypiserver | Matches enterprise concepts | Decided (works) |
| pip is the only installer on user laptops; uv and other fetch routes blocked | Support pip and uv | One configuration to control and teach | Decided |
| Virtual repository serves approved only; new packages become a vetting request | Fall back to the public proxy | Unvetted packages cannot reach users | Decided |
| uv to resolve, on the vetting server only | pip download alone | Correct Windows dependencies | Decided (used in 4-1) |
| Executables built on an IT build machine | Wrapper on laptops | Record and signature come from a place users cannot alter | Decided |
| Folder build, all binaries signed | One-file build | Unpacked unsigned parts can be blocked | Proposed |
| Internal packages as an option for technical users | As the default | People will share executables | Proposed |
| AppLocker in the lab, App Control in the enterprise | App Control in both | Simpler to demonstrate | Proposed |
| 14-day waiting period | None, or longer | Time for malware to be reported; delays fixes, so allow reviewed exceptions | Decided (4b-A4) |
| "Documents accountability" | "Transfers liability" | Software cannot assign legal liability | Decided |
| Policy rules (age, licenses) in a file, not in the guide | Numbers written in prose or in code | A change is a reviewed commit, and receipts record the policy version | Decided (4b) |
| A script suggests the outcome; a person decides; any difference is a recorded override | Fully automatic approval | Same facts give the same suggestion, and exceptions leave a trace | Decided (4b) |
| A check that fails to run holds the package | Treat "no error found" as a pass | A broken scanner must not let packages through ("fail closed") | Decided |
| One work folder per vetting request | One shared folder | Runs cannot overwrite each other, and each keeps its own evidence | Decided |
| Prove the gate refuses (4b) before building the laptop side | Test while building | Everything after relies on "approved" meaning something | Decided |
| Laptop sign-in to the repository | `_netrc` for the lab only; keyring with Windows Credential Manager for the finished design | A netrc file holds the domain password in plain text, so a leaked file is a leaked login. Nexus user tokens are a paid feature. A single sign-on proxy is better for users but more work. Keyring is stored encrypted by Windows, and pip can call it without installing it into every venv (the username question still needs testing) | Decided for the lab (`_netrc`); keyring proposed ([Gap 4](known-gaps.md))|
| Inventory reports are authenticated with one token per computer (stored on the server only as a hash) | One shared secret; a certificate per computer; domain (Kerberos) login | Revoking one laptop leaves the rest alone, and a report must come from the computer its token belongs to. Certificates or Kerberos are the production upgrade, but need more setup than the lab warrants | Decided |
| Inventory sender runs as SYSTEM from a scheduled task, in a folder only SYSTEM and Administrators can write | Run as each user | It sees every user's folders, and a user cannot edit or stop it. A script users can edit but SYSTEM runs would give them SYSTEM rights | Decided |
| A report must be newer than the last, and the server uses its own clock | Accept any valid report; trust the laptop's time | An old clean report cannot be replayed to hide a change, and a laptop cannot claim it reported recently | Decided |
| An incomplete scan adds items but never marks any removed | Treat every scan as complete | A broken scan must not look like "everything was uninstalled" | Decided |
| The collector uses only the Python standard library, has no read endpoint, and is queried on the server | Flask or FastAPI; a web page for queries | The service that protects the dependency chain should have no dependencies of its own, and nothing readable over the network needs no login | Decided |
| Packages outside a venv are detected by the sender (location per `site-packages` folder) and flagged on the server, rather than blocked | Rely on `require-virtualenv`; application control only | A pip setting is a default the user can override, so it cannot be a control; detection works with what the lab has, and [known-gaps.md](known-gaps.md) lists the real-world preventive controls | Decided |
| Response is a separate CLI (`respond.py`), not part of the collector | Add it to the collector | The collector is the one service every laptop talks to; it stays tiny | Decided |
| A claim never closes a case; only a later scan does. Acknowledgement is receipt only | Close on "I fixed it" or on a click | People mean well and are wrong; the scan is the independent check | Decided |
| Hour 72 asks a person to decide; the tool never isolates | Auto-isolate | Automation can be wrong and isolation has its own cost | Decided (built in guide 8; 8-5 not yet run on the lab) |
| Notices are files in an outbox; simulated time marks every record | Send email now | Same logic, easier to test; a demo must never look like a real incident | Decided |
| Notices demand removal from every listed folder; the only alternative is a manager-signed, time-limited exception | "Install the fixed version" alone; open-ended exceptions | An upgrade in one venv leaves old copies elsewhere; exceptions need an owner and an expiry | Decided |
| Track every Python interpreter and its version in the inventory, against a policy file (approved lines, minimum patch, end-of-life dates) | Track only packages; look up each version in a vulnerability database | A library can be safe on an unsupported interpreter, and a venv keeps its old Python. The patch minimum is a human decision from python.org; the lab has no outside access | Decided |
| The sender reads interpreter versions from `pyvenv.cfg` and file properties and never runs `python.exe` | Run `python.exe --version` | The sender is SYSTEM and the file may be user-writable: running it would give that user SYSTEM rights | Decided |
| Python install manager is recorded as its own type (`manager`) and exempt from the version policy | Treat every `python.exe` as Python | The manager's `python.exe` carries the manager's version (25.x); checking it against Python policy produced false flags | Decided |
| Vetting evidence comes from several independent sources, and a vendor firewall or scanning service is treated as one more source, not as the decision | Hand the decision to a commercial product; rely on one scanner | Different sources catch different things; a vendor moves the work and the evidence, but the organization still owns the decision and the consequences ([scenario 1](../scenarios/1-seeding-the-repository.md)) | Decided |
| Python itself (interpreters) is tracked and judged by policy; hosting approved Python builds in the repository is a later design | Leave Python outside the controls, or host it now | Interpreters have flaws and end-of-life dates, and a venv keeps its old one. Today Python is fetched once with the install manager and installed by IT (guide 5); keeping users off python.org needs the network cut-off and run control ([Gap 3](known-gaps.md)) | Tracking decided (7-12, 7-13); hosting proposed |
| The README is organised around three problems and four questions, with numbered pieces shared by every diagram, table and scenario | Two pillars (check what comes in, know where it went) | A reader can follow one thread from a problem to the piece that solves it to the test that proves it; the old pillars hid the controls that stop shortcuts | Decided |
