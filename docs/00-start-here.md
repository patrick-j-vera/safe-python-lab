# Start here: the map

Read this before anything else, and come back whenever you lose the thread. The [README](../README.md) explains the three problems this project solves and shows the architecture; this page is the builder's version of the same map. If you want to see what the system *does* before learning how it is built, read the three [scenarios](../scenarios/1-seeding-the-repository.md) ([2](../scenarios/2-requesting-a-package.md), [3](../scenarios/3-when-something-becomes-unsafe.md)), and for a plain-words tour of the pieces see [how it fits together](enterprise-mapping.md).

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

That route has to fix three problems (the [README](../README.md#the-pain) tells the full story):

1. **How do users know what is safe to download?** They should not have to: only reviewed packages exist for them.
2. **How do I contact a user who downloaded something that is now an issue?** The inventory knows who has what, and the response tool tells only those people.
3. **How do we prevent Shadow IT?** The safe route must work, and the unsafe routes must be closed or visible.

To fix them you must answer four questions. The numbers are the piece numbers used in the README's diagrams, key table and scenarios.

| Question | In plain words | Pieces | Guides | Fixes pain |
|---|---|---|---|---|
| **WHO** is asking? | Every person signs in as themselves; a group decides what they may use | 1 Identity, 2 Policy delivery | 2 | 1, 3 |
| **WHAT** may they get? | A private repository holding only reviewed packages, each with a signed decision | 3 to 7 | 3, 4, 4b | 1 |
| **HOW** do we stop shortcuts? | Laptop settings, no network route to the public index, and (planned) rules about what may run | 8 Laptop settings, 9 Network control, 10 Run control | 5, 6, 11 | 3 |
| **WHERE** did it end up? | Inventory of every computer, a response process, audit records | 11 Inventory, 12 Response, 13 Audit records | 7, 8, 9 | 2 |

Guide 1 builds the machines all thirteen pieces run on. To see these questions answered as stories, read the [scenarios](../scenarios/1-seeding-the-repository.md).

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
 |                                    |  audit ledger (planned)   | |
 |                                    |  test email (planned)     | |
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

| Order | You build | README pieces | Needs first | Why it cannot come earlier |
|---|---|---|---|---|
| 1 | Two VMs and a private network | 9 (the network cut-off), and the machines for the rest | Nothing | Somewhere to put everything |
| 2 | Domain | 1, 2 | VMs | Every later control needs named users |
| 3 | Repository | 3 (fake copy), 4, 6 | Domain | It asks the domain who may download |
| 4 | Vetting | 5, 7 | Repository | It moves packages between repositories |
| 4b | Prove the gate refuses | 5, 6, 7 | Vetting, and the domain sign-in from 3 | Nothing after this is worth building if "approved" can leak. It also finishes guide 3's sign-in setup, which needs a published package to test |
| 5 | Python and VS Code | 8 | Domain | The policy that controls them comes from the domain |
| 6 | Laptop settings | 8, 9 | 3 and 5 | They point Python at the repository |
| 7 to 9 | Inventory, response, audit | 11, 12, 13 | 6 | There must be installs to track |
| 10, 11 | Recordings (a demonstration), packaged executables (guide 11 is where piece 10, run control, is designed) | 10, and extends 11, 12 | The rest | They demonstrate and extend it |

## 6. What is real, and what is still to be written
| Ready to follow | Needs code that does not exist yet |
|---|---|
| Guides 1 to 8 (run on the lab, tests in the [register](tests.md)). Two response tests, 8-4 and 8-5, are unit-tested but not yet run on the lab | Audit ledger (9), recordings (10), packaged executables (11), the job that runs vetting unattended and publishes, and application control |

In `vetting/`: the deny list checker, the fake package builder and the policy file have been run on the lab. The evaluator, receipt writer and `scripts/vet-request.sh` are tested on sample files; the wrapper is not yet proven end to end on the lab server. The inventory collector (guide 7) and response tool (guide 8) are built and tested on fixtures and on the lab.

**Error codes.** A number or message you do not recognize is explained in [error codes](error-codes.md).

**Tests.** Every guide ends with tests, and [one register](tests.md) lists them all in order. The [known gaps](known-gaps.md) page lists what the lab does not stop and how a real organisation would. Do not skip them: they are how you know a control works, not just that it exists.

## 7. Passwords: which one is which
| Name | Lives on | Used for |
|---|---|---|
| Ubuntu user, e.g. `labadmin` | `lab-server` | Logging into the server, `sudo` |
| Windows local account | `win11-analyst` | Signing in without the domain |
| `LAB\Administrator` | Domain | Managing the domain, joining computers |
| `LAB\brock`, `alex`, `rick`, `morgan`, `riley`, `priya` | Domain | The demo people (who is who: [guide 2, step 6](02-domain.md)). One shared lab password |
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
