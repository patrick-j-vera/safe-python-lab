# Safe Python Lab

**How to bring an organization that has no Python today to a safe "yes".**

Many organizations ban Python because one `pip install` downloads strangers' code that then runs with the employee's own permissions. This repository is a working, home-built model of the alternative: let people use Python, but only through a controlled route, and always know who has what so a flaw found later can be chased down.

Everything here runs on one Windows PC with free software and Microsoft's time-limited evaluation images. It is built to mirror the controls of an enterprise design one-for-one, so each home-lab piece has a named enterprise counterpart ([mapping](docs/enterprise-mapping.md)).

> **Status (2026-12-17):** guides 1 to 8 have been built and run on the lab, with every test recorded in the [test register](docs/tests.md). Guides 9 to 11 (audit, recordings, packaged executables) are still designs. Known weaknesses are written down, not hidden: [known gaps](docs/known-gaps.md).

## The idea in four questions

| Question | Answer in this project | Guide |
|---|---|---|
| **Who** is asking? | Every person signs in as themselves (a directory with groups) | [2](docs/02-domain.md) |
| **What** may they get? | A private repository that holds only reviewed packages; reviewing is scan + rules + a human decision + a signed receipt | [3](docs/03-repository.md), [4](docs/04-vetting.md), [4b](docs/04b-prove-the-gate.md) |
| **How** do we stop them going around it? | Managed Python, laptop settings, a network with no way to the public index | [5](docs/05-runtime-and-vscode.md), [6](docs/06-endpoint-config.md) |
| **Where** did a package end up, if it turns out bad? | An inventory of every laptop, a response tool that notifies only the people affected, and records of what happened | [7](docs/07-inventory.md), [8](docs/08-response.md), 9 |

## Architecture

```mermaid
flowchart LR
  PyPI["Public package index"] -->|"proxy"| Q["pypi-quarantine"]
  Q --> V{"Vetting: scan, rules, human decision, signed receipt"}
  V -->|"approved only"| A["pypi-approved"]
  A --> G["pypi-virtual (PyUsers group only)"]
  G -->|"pip over HTTPS"| L["Employee laptop"]
  L -->|"every 15 minutes: packages, Python versions, installers"| C["Collector"]
  C --> R["Response tool"]
  R -->|"notice, escalation, re-scan to verify"| L
```

Two pillars:

1. **Stop bad packages at the gate.** Nothing reaches a laptop unless it passed review. Anything unknown, broken or ambiguous is held, never approved (fail closed). The laptop's `pip` is pointed at the private repository only, and the lab network has no route to the public index.
2. **Find flawed ones afterwards.** A package that was fine last month can be flawed today. The inventory knows who has which version. The response tool tells only those people, escalates on a clock, and closes a case only when a later scan shows the package gone (a person saying "I fixed it" is recorded, but is not proof).

### The lab

```
Windows 11 Pro host (Hyper-V)
├── win11-analyst  (Windows 11 Enterprise evaluation)      "the employee's laptop"
├── lab-server     (Ubuntu Server)                          "the company's servers"
│     ├── Samba Active Directory   (identity, groups, policy)
│     └── containers: Caddy (HTTPS), Nexus (repository), a fake public PyPI,
│                     the inventory collector
└── lab-private    (virtual switch with no internet)
```

Bad packages in this lab are written by us and are harmless (a fake "vulnerable" package, a fake "suspicious" one). No real malware is used.

## How the home lab mirrors an enterprise

| Control point | Enterprise | This lab |
|---|---|---|
| Repository and proxy | Nexus Repository (with a firewall product) | Nexus Community Edition, plus our own vetting rules |
| Identity and groups | Active Directory | Samba AD |
| Policy delivery to laptops | Group Policy, MECM, Intune | Group Policy |
| Package decision record | Approval workflow and ticketing | Signed receipts (`ssh-keygen -Y sign`) |
| Endpoint inventory | Tanium or similar endpoint tooling | osquery plus a small collector |
| Notification and escalation | Email, ticketing, SOAR | `respond.py` writing notices to an outbox (an email sender is the only thing missing) |
| TLS and certificates | Enterprise PKI | Caddy internal CA |
| Network control | Firewalls and web proxy | A Hyper-V switch with no internet |
| Stop unapproved programs running | AppLocker or WDAC | Not built (a documented gap) |

The full table, with what changes at scale and what does not transfer, is in [docs/enterprise-mapping.md](docs/enterprise-mapping.md).

## What has been proven

The [test register](docs/tests.md) lists every test with its result. As of 2026-12-17 it has 86 rows: over 60 recorded as passed on the lab, a handful recorded as known gaps or partial results, and the rest not yet run. The code also has 79 automated tests on fixtures (46 for the collector, 33 for the response tool).

Examples of what the tests prove:
- A scanned, rule-checked package with a valid receipt installs; a vulnerable version, a too-new package, a copyleft license, a suspicious startup file, a lookalike name, and `uv`/`poetry`/`conda` are all refused.
- A laptop with the right group can download; one without gets `403`.
- One laptop cannot report as another, an old report cannot be replayed, and a silent laptop shows as **missing**, not clean.
- A package installed outside a virtual environment, an unsupported installer, and an out-of-policy Python version are flagged.
- Recalling a package stops new installs but leaves existing copies, so the inventory finds the holders. Notices go only to the people who have it; people who fixed it are not chased; a malicious package skips the ladder.

## What it does not stop (honest limits)

A user who controls her own laptop can still override pip settings, install her own Python, or store a password in a plain-text file. This is written up with the real-world controls in [known gaps](docs/known-gaps.md): application control, network cut-off, credential storage, and detection. The lab's answer is to **detect and report** these where it cannot prevent them.

## The guides

| # | Guide | Status |
|---|---|---|
| 0 | [Start here](docs/00-start-here.md), [concepts](docs/00-concepts.md), [enterprise mapping](docs/enterprise-mapping.md) | Reading |
| 1 | [Host and VMs](docs/01-host-and-vms.md) | Run |
| 2 | [Domain](docs/02-domain.md) | Run |
| 3 | [Repository](docs/03-repository.md) | Run |
| 4, 4b | [Vetting](docs/04-vetting.md), [prove the gate refuses](docs/04b-prove-the-gate.md) | Run |
| 5 | [Python and VS Code](docs/05-runtime-and-vscode.md) | Run |
| 6 | [Laptop configuration](docs/06-endpoint-config.md) | Run |
| 7 | [Inventory](docs/07-inventory.md) | Run, including Python versions |
| 8 | [Response](docs/08-response.md) | Built; 8-1 to 8-3 run on the lab |
| 9 | [Audit](docs/09-audit.md) | Design only |
| 10 | [Recordings](docs/10-recordings.md) | Design only |
| 11 | [Packaged executables](docs/11-packaged-executables.md) | Design only |

## Repository layout

| Path | What it holds |
|---|---|
| `docs/` | Step-by-step guides 1 to 11, [test register](docs/tests.md), [decisions](docs/decisions.md), [known gaps](docs/known-gaps.md), [error codes](docs/error-codes.md), [troubleshooting](docs/troubleshooting.md) |
| `lab-files/` | `compose.yaml` and `Caddyfile` for the server |
| `vetting/`, `scripts/`, `test-data/` | Package review: rules, deny list, receipts, helpers, sample advisory |
| `inventory/` | The Windows sender (`collect.ps1`), the collector service, the Python version policy, and tests |
| `response/` | The response tool, a sample people file, and tests |

## How to use it

New here? Read [the map](docs/00-start-here.md), then the [concepts](docs/00-concepts.md), then the guides in order. Every command block says which machine it runs on (**YOUR PC**, **LAPTOP VM** or **SERVER VM**), what it does, why, and how to check it. Alternatives are shown wherever a real choice was made.

Run the automated tests (no lab needed, Python 3.11 or newer):

```bash
python3 -I inventory/test_collector.py
python3 -I response/test_respond.py
```

## Safety rules

- Never commit passwords, private keys, ISO files or VM disks (the `.gitignore` blocks the common ones).
- All names, accounts and data are fictional.
- This is a teaching and demonstration lab, not a hardened production system. See [SECURITY.md](SECURITY.md).
