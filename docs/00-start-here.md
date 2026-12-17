# Start here: the map

Read this before anything else, and come back whenever you lose the thread.

## The three machines: the names used in every guide
| Name in the guides | What it is | How you know you are on it | What you run there |
|---|---|---|---|
| **YOUR PC** | The physical computer, outside both VMs | `hostname` shows your PC's usual name | Hyper-V commands: create, start, stop, checkpoint |
| **LAPTOP VM** (`win11-analyst`) | The pretend employee laptop, inside its window | `hostname` shows `WIN11-01` after guide 2 | `gpupdate`, `pip`, policy checks |
| **SERVER VM** (`lab-server`, also `dc1`) | The pretend company server | The prompt ends `@dc1` | `samba-tool`, `docker`, other Linux commands |

Every command block has a **RUN ON** line above it. YOUR PC never joins the lab domain.

## 1. The situation
```
                 anyone in the world can publish
                               |
                               v
  [ public package index ] --pip install--> [ employee's laptop ]
                                             runs as that employee:
                                             their files, their access
```
One `pip install` downloads other people's code, which then runs with the employee's permissions. The organization's answer today is "no Python". Your project's answer is "yes, through a controlled route".

To say yes, you must answer four questions:

| Question | Answered by | Guide |
|---|---|---|
| **Who** is asking? | A domain (every person signs in as themselves) | 2 |
| **What** may they get? | A private repository holding only approved packages | 3, 4 |
| **How** do we stop them going around it? | Laptop settings, network blocking, application control | 5, 6, 11 |
| **Where** did a package end up, if it turns out bad? | Inventory, notices, audit records | 7, 8, 9 |

## 2. What you are building
```
 YOUR PC  (Windows 11 Pro, running Hyper-V)
 +------------------------------------------------------------------+
 |                                                                  |
 |   win11-analyst (10.10.10.20)      lab-server "dc1" (10.10.10.10)|
 |   "an employee's laptop"           "the company's servers"       |
 |   +---------------------+          +---------------------------+ |
 |   | Windows 11          |          | Ubuntu Server             | |
 |   | approved Python     |          |  Samba domain controller  | |
 |   | VS Code             |<=======> |  Nexus  (repository)      | |
 |   | pip.ini             | lab-     |  Caddy  (HTTPS)           | |
 |   | osquery             | private  |  vetting job              | |
 |   +---------------------+ network  |  fake public index        | |
 |                                    |  ledger, test email       | |
 |                                    +---------------------------+ |
 |          |                                      |                |
 |          +------ Default Switch (internet) -----+                |
 |                  used while BUILDING,                            |
 |                  unplugged while DEMONSTRATING                   |
 +------------------------------------------------------------------+
```
Each VM has **two network cards**, like a computer with two cables plugged in:

| Card | Purpose |
|---|---|
| `lab-private` | The pretend company network. Fixed addresses. No internet |
| Default Switch | Your real internet, only for installing things |

## 3. The route a package takes
```
 [fake public index]
        |
        v
 [pypi-quarantine]  <-- only the vetting job can read this
        |
        v
 [vetting job]  deny list, known flaws, age, license, behavior
        |
        |-- reject / review --> a person decides
        v pass (signed receipt)
 [pypi-approved]
        |
        v
 [pypi-virtual]  <-- the only address users have
        |
        v
 [laptop: pip install inside a venv]
        |
        v
 [inventory] --> flaw found later --> tell only the people who have it
```

## 4. The route a sign-in takes
```
 brock types a password on win11-analyst
        |
        | 1. "Where is the domain controller?"   DNS        port 53
        | 2. "Here is my password" -> ticket     Kerberos   port 88
        | 3. "Which groups am I in?"             LDAP       port 389
        | 4. "Give me the policy files"          SMB        port 445
        v
     lab-server (dc1)
```
This is why DNS must be right first: without step 1, nothing after it happens.

## 5. Build order, and why this order

| Order | You build | Needs first | Why it cannot come earlier |
|---|---|---|---|
| 1 | Two VMs and a private network | Nothing | Somewhere to put everything |
| 2 | Domain | VMs | Every later control needs named users |
| 3 | Repository | Domain | It asks the domain who may download |
| 4 | Vetting | Repository | It moves packages between repositories |
| 4b | Prove the gate refuses | Vetting, and the domain sign-in from 3 | Nothing after this is worth building if "approved" can leak. It also finishes guide 3's sign-in setup, which needs a published package to test |
| 5 | Python and VS Code | Domain | The policy that controls them comes from the domain |
| 6 | Laptop settings | 3 and 5 | They point Python at the repository |
| 7 to 9 | Inventory, response, audit | 6 | There must be installs to track |
| 10, 11 | Recordings, executables | The rest | They demonstrate and extend it |

## 6. What is real, and what is still to be written
| Ready to follow | Needs code that does not exist yet |
|---|---|
| Guides 1 to 8 (run on the lab, tests in the [register](tests.md)) | Audit ledger (9), recordings (10), packaged executables (11), the job that runs vetting unattended and publishes, and application control |

In `vetting/`: the deny list checker, the fake package builder and the policy file have been run on the lab. The evaluator, receipt writer and `scripts/vet-request.sh` are tested on sample files; the wrapper is not yet proven end to end on the lab server. The inventory collector (guide 7) and response tool (guide 8) are built and tested on fixtures and on the lab.

**Error codes.** A number or message you do not recognize is explained in [error codes](error-codes.md).

**Tests.** Every guide ends with tests, and [one register](tests.md) lists them all in order. The [known gaps](known-gaps.md) page lists what the lab does not stop and how a real organisation would. Do not skip them: they are how you know a control works, not just that it exists.

## 7. Passwords: which one is which
| Name | Lives on | Used for |
|---|---|---|
| Ubuntu user, e.g. `labadmin` | `lab-server` | Logging into the server, `sudo` |
| Windows local account | `win11-analyst` | Signing in without the domain |
| `LAB\Administrator` | Domain | Managing the domain, joining computers |
| `LAB\brock` and five others | Domain | The demo people |
| Nexus `admin` | Nexus | Setting up repositories (guide 3) |
| `svc-nexus` | Domain | Lets Nexus look people up (guide 3) |
| `vetting` | Nexus | Lets the vetting job move packages (guides 3, 4) |

Keep them in a password manager. Never put one in this repository.

## 8. Typing commands: the things that trip people up
- **Check which machine you are on.** Every command block in these guides says where to type it.
- **The Ubuntu server has no mouse or windows.** It is a terminal only. Press **Ctrl+Alt+Left Arrow** if the VM window captures your mouse.
- **To paste into it:** use the VM window's **Clipboard > Type clipboard text**, one line at a time, or connect with SSH (guide 1).
- **Press Tab** to complete file names. If it will not complete, something is misspelled (`/etc`, not `/ect`).
- **Passwords do not show** as you type. That is normal.
- **Silence usually means success** on Linux.
- **When something fails,** copy the exact command and message before changing anything.
