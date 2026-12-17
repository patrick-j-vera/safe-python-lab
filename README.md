# Safe Python Lab

![alt text](images/image.png)

**How to give an organization the Python it needs, without giving up control of what runs on its computers.**

This repository is a working home-built model of a controlled software supply chain: a reviewed route for packages to reach employees, and a way to find and fix them later if one turns out to be dangerous. Everything runs on one Windows PC with free software. Each piece mirrors a control an enterprise would run, so the lab can be shown to a decision-maker on paper and demonstrated on a screen.

> **Status (2026-12-17):** the lab is built and tested through guide 8. Every test and its result is in the [test register](docs/tests.md). Audit records, recordings and packaged executables (guides 9 to 11) are designs. What the lab does **not** stop is written down in [known gaps](docs/known-gaps.md).

---

## The pain

Employees who automate their work need Python. The organization's usual answer is "no", because a single `pip install` downloads other people's code that then runs with the employee's own access. That answer rarely holds. Three problems keep coming back:

1. **How do users know what is safe to download?** They don't. The public index is open to anyone, so a package that looks right can be a lookalike, abandoned, or malicious. Asking every employee to judge is not a control.
2. **How do I contact a user who downloaded something we thought was safe but is now an issue?** Most organizations cannot say who has what. When a flaw is announced, they either warn everybody (and are ignored) or find out too late.
3. **How do we prevent Shadow IT?** If the safe route is slower than the unsafe one, people take the unsafe one, and nobody in IT or security can see it.

### Why this matters more in the age of AI

Security and IT teams are now accountable for more than they were: more code is written, by more people, faster, and the same tools that speed up honest work also lower the effort for attackers to produce convincing fakes ([TechTarget](https://www.techtarget.com/it-strategy/feature/Slopsquatting-explained-When-AI-code-turns-malicious)). One concrete example is **slopsquatting**: AI coding assistants sometimes suggest package names that do not exist, and an attacker can register that name and fill it with malicious code ([Socket](https://socket.dev/glossary/slopsquatting), [The Register](https://www.theregister.com/2025/04/12/ai_code_suggestions_sabotage_supply_chain/)). A developer, or an AI agent installing on their behalf, can then install the attacker's code without noticing. Defences based on similar-looking names do not catch this, because the invented name may not resemble anything real.

A repository that contains only reviewed packages defeats that attack by construction: the invented name is simply not there. That is the idea this lab demonstrates.

---

## The approach: four questions

The design answers four questions in order. Each of the three pains is solved by some of them.

| Question                      | In plain words                                                                                            | Answered by     | Fixes pain |
| ----------------------------- | --------------------------------------------------------------------------------------------------------- | --------------- | ---------- |
| **WHO** is asking?            | Every person signs in as themselves, and a group decides what they may use                                | Pieces 1, 2     | 1, 3       |
| **WHAT** may they get?        | A private repository that holds only reviewed packages, each with a signed decision                       | Pieces 3 to 7   | 1          |
| **HOW** do we stop shortcuts? | Laptop settings, a network with no way to the public index, and (in production) rules about what may run  | Pieces 8 to 10  | 3          |
| **WHERE** did it end up?      | An inventory of every computer, a response process that tells only the people affected, and audit records | Pieces 11 to 13 | 2          |

---

## The architecture

Thirteen numbered pieces. **The numbers are the same in every diagram, table and scenario.** Colour shows the question the piece answers: blue is WHO, green is WHAT, orange is HOW, purple is WHERE. A dashed outline means the piece is planned or not built.

```mermaid
flowchart LR
  subgraph WHO["WHO is asking?"]
    N1["1 · Identity<br/>and groups"]
    N2["2 · Policy<br/>delivery"]
  end
  subgraph WHAT["WHAT may they get?"]
    N3["3 · Public<br/>package index"] -->|"copied in"| N4["4 · Quarantine"]
    N4 --> N5{"5 · Vetting:<br/>rules and a person"}
    N5 --> N7["7 · Decision<br/>record"]
    N5 -->|"approved only"| N6["6 · Approved<br/>repository"]
  end
  subgraph HOW["HOW do we stop shortcuts?"]
    N8["8 · Laptop<br/>settings"]
    N9["9 · Network<br/>control"]
    N10["10 · Run<br/>control"]
  end
  LAP(["Employee laptop"])
  subgraph WHERE["WHERE did it end up?"]
    N11["11 · Inventory"]
    N12["12 · Response"]
    N13["13 · Audit<br/>records"]
  end
  N1 -->|"who may read"| N6
  N2 -->|"pushes"| N8
  N6 -->|"only source"| LAP
  N8 & N9 & N10 -.->|"guard rails"| LAP
  LAP -->|"reports what it has"| N11
  N11 --> N12
  N12 -->|"notify and verify"| LAP
  N12 -->|"recall"| N6
  N5 & N6 & N11 & N12 -.->|"evidence"| N13

  classDef who fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef what fill:#dcfce7,stroke:#15803d,color:#0f172a
  classDef how fill:#ffedd5,stroke:#c2410c,color:#0f172a
  classDef where fill:#f3e8ff,stroke:#7e22ce,color:#0f172a
  classDef planned stroke-dasharray:5 5
  class N1,N2 who
  class N3,N4,N5,N6,N7 what
  class N8,N9,N10 how
  class N11,N12,N13 where
  class N10,N13 planned
```

**How to read it:** follow a package left to right through the green box: it comes in, waits in quarantine, gets a decision, and only then is stocked. Employees only ever reach the approved repository. The loop at the bottom is what keeps it safe over time: the laptop reports what it has, and the response piece can notify the owner and pull the package back.

New to this? [How it fits together](docs/enterprise-mapping.md) explains each piece in plain words, who decides at each gate, and a glossary.

### The same architecture, as built in the lab

Same numbers, same colours. This shows where each piece physically lives and what it is built with.

```mermaid
flowchart TB
  subgraph PC["YOUR PC · Windows 11 Pro with Hyper-V"]
    subgraph LV["LAPTOP VM · Windows 11 Enterprise, evaluation"]
      LAP(["Employee laptop"])
      N8["8 · pip.ini and<br/>require-virtualenv"]
      N11a["11 · osquery and sender<br/>every 15 minutes"]
    end
    subgraph SV["SERVER VM · Ubuntu Server"]
      N1["1 · Samba AD"]
      N2["2 · Group Policy"]
      N5["5 · Vetting scripts:<br/>OSV-Scanner, GuardDog,<br/>policy.toml, deny list"]
      N7["7 · Signed receipts<br/>ssh-keygen"]
      N12["12 · respond.py<br/>and outbox"]
      subgraph DK["Docker containers"]
        CAD["Caddy<br/>HTTPS"]
        N3["3 · Fake public<br/>package index"]
        N4["4 · Nexus<br/>pypi-quarantine"]
        N6["6 · Nexus pypi-approved<br/>and pypi-virtual"]
        N11b["11 · Collector"]
      end
    end
    N9["9 · Private virtual switch,<br/>no internet"]
  end
  N10["10 · Run control<br/>not built"]
  N13["13 · Audit log<br/>planned"]
  N1 --> N6
  N2 --> N8
  N3 --> N4 --> N5
  N5 --> N7
  N5 --> N6
  N6 --> CAD --> LAP
  N9 -.-> LAP
  N10 -.-> LAP
  N11a --> CAD --> N11b --> N12
  N12 --> N6
  N5 & N6 & N11b & N12 -.-> N13

  classDef who fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef what fill:#dcfce7,stroke:#15803d,color:#0f172a
  classDef how fill:#ffedd5,stroke:#c2410c,color:#0f172a
  classDef where fill:#f3e8ff,stroke:#7e22ce,color:#0f172a
  classDef planned stroke-dasharray:5 5
  class N1,N2 who
  class N3,N4,N5,N6,N7 what
  class N8,N9,N10 how
  class N11a,N11b,N12,N13 where
  class N10,N13 planned
```

### Key to the numbers

| #   | Piece                | Question | A company would typically run                   | The lab is built with                                  | Status                                                        |
| --- | -------------------- | -------- | ----------------------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------- |
| 1   | Identity and groups  | WHO      | Active Directory                                | Samba AD                                               | Run                                                           |
| 2   | Policy delivery      | WHO      | Group Policy, MECM, Intune                      | Group Policy                                           | Run                                                           |
| 3   | Public package index | WHAT     | The real public index                           | A fake copy, so the lab is safe and offline            | Run                                                           |
| 4   | Quarantine           | WHAT     | Proxy repository                                | Nexus Community Edition (`pypi-quarantine`)            | Run                                                           |
| 5   | Vetting              | WHAT     | Commercial firewall product plus a review board | Our own rules, OSV-Scanner, GuardDog, a human decision | Run by hand; wrapper script not yet proven                    |
| 6   | Approved repository  | WHAT     | Repository manager                              | Nexus (`pypi-approved`, `pypi-virtual`)                | Run                                                           |
| 7   | Decision record      | WHAT     | Approval workflow and signing service           | Signed receipts                                        | Run                                                           |
| 8   | Laptop settings      | HOW      | Managed image                                   | `pip.ini` and a virtual-environment rule               | Run (an overridable default, see [Gap 1](docs/known-gaps.md)) |
| 9   | Network control      | HOW      | Firewalls and web proxy                         | A virtual switch with no internet                      | Run                                                           |
| 10  | Run control          | HOW      | AppLocker or WDAC                               | Not built                                              | **Gap** ([Gap 3](docs/known-gaps.md))                         |
| 11  | Inventory            | WHERE    | Tanium or an EDR                                | osquery and a small collector                          | Run                                                           |
| 12  | Response             | WHERE    | Ticketing, email, security automation           | `respond.py` with an outbox (no email sender)          | Run                                                           |
| 13  | Audit records        | WHERE    | A log system with retention                     | Request logs today; chained audit log planned          | Planned                                                       |

Plain-words versions of every row, and what changes at scale: [How it fits together](docs/enterprise-mapping.md).

---

## Scenarios: what happens if...

This is the quickest way to see what the system does. Each scenario shows the route on the diagram, who decides at every step, what you can expect to see, which tests prove it, and which parts are still honest gaps. As the project reaches completion, the scenario list will grow

| Scenario                                                                                       | The question it answers                                                                                                                                               | Pain | Status                                  |
| ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- | --------------------------------------- |
| [**1. Seeding the repository**](scenarios/1-seeding-the-repository.md)                         | _How do we know a package is safe?_ Known flaws (CVEs), the age gate, the licence gate, behaviour checks, firewall products, and whether a vendor takes the risk away | 1, 3 | Run                                     |
| [**2. An employee needs a package**](scenarios/2-requesting-a-package.md)                      | _What happens when it is approved, when it is refused, and when it arrives embedded in a program?_                                                                    | 1, 3 | Routes A and B run; route C is a design |
| [**3. Something we approved is no longer safe**](scenarios/3-when-something-becomes-unsafe.md) | _Who has it, how do we tell them, how do we escalate, and how do we know it was fixed?_ Packages and Python versions                                                  | 2    | Run                                     |

---

## What has been proven, and what has not

The [test register](docs/tests.md) lists 86 numbered rows: over 60 recorded as passed on the lab, a handful recorded as known gaps or partial results, and the rest not yet run. The code has 79 further automated tests (46 for the inventory collector, 33 for the response tool).

Examples of what is proven: a vulnerable version is refused while the fixed one is approved; a user outside the allowed group is refused; a silent computer shows as **missing**, not clean; a package installed outside a virtual environment is flagged; a recall stops new installs while the inventory still names every holder; people who already fixed a problem are not chased.

**Honest limits.** A user with full control of her own laptop can override pip settings, install her own Python, or keep a password in a plain-text file. The lab answers with the network, with detection, and with the production controls listed in [known gaps](docs/known-gaps.md) rather than pretending a setting is a lock.

---

## Build it yourself

Start with [the map](docs/00-start-here.md), then work through the guides in order. Each step says what it does, why, how to check it, and the alternatives considered. Every command says which machine it runs on (**YOUR PC**, **LAPTOP VM** or **SERVER VM**). A guide marked _Run_ was done on a real lab, and the test register records what was seen, so you can compare your result with a real one.

| #     | Guide                                                                                                                    | Status                           |
| ----- | ------------------------------------------------------------------------------------------------------------------------ | -------------------------------- |
| 0     | [Start here](docs/00-start-here.md), [concepts](docs/00-concepts.md), [how it fits together](docs/enterprise-mapping.md) | Reading                          |
| 1     | [Host and VMs](docs/01-host-and-vms.md)                                                                                  | Run                              |
| 2     | [Domain](docs/02-domain.md)                                                                                              | Run                              |
| 3     | [Repository](docs/03-repository.md)                                                                                      | Run                              |
| 4, 4b | [Vetting](docs/04-vetting.md), [prove the gate refuses](docs/04b-prove-the-gate.md)                                      | Run                              |
| 5     | [Python and VS Code](docs/05-runtime-and-vscode.md)                                                                      | Run                              |
| 6     | [Laptop configuration](docs/06-endpoint-config.md)                                                                       | Run                              |
| 7     | [Inventory](docs/07-inventory.md)                                                                                        | Run, including Python versions   |
| 8     | [Response](docs/08-response.md)                                                                                          | Built; 8-1 to 8-3 run on the lab |
| 9     | [Audit](docs/09-audit.md)                                                                                                | Design                           |
| 10    | [Recordings](docs/10-recordings.md)                                                                                      | Design                           |
| 11    | [Packaged executables](docs/11-packaged-executables.md)                                                                  | Design                           |

Stuck? [Troubleshooting](docs/troubleshooting.md) and [error codes](docs/error-codes.md). Why each choice was made: [decisions](docs/decisions.md).

Run the automated tests (no lab needed, Python 3.11 or newer):

```bash
python3 -I inventory/test_collector.py
python3 -I response/test_respond.py
```

## Repository layout

| Path                                 | What it holds                                                                          |
| ------------------------------------ | -------------------------------------------------------------------------------------- |
| `scenarios/`                         | The three scenario walk-throughs, and a folder for lab screenshots                     |
| `docs/`                              | Guides 1 to 11, the test register, decisions, known gaps, error codes, troubleshooting |
| `lab-files/`                         | `compose.yaml` and `Caddyfile` for the server                                          |
| `vetting/`, `scripts/`, `test-data/` | Package review: rules, deny list, receipts, helpers, a sample advisory                 |
| `inventory/`                         | The Windows sender, the collector service, the Python version policy, and tests        |
| `response/`                          | The response tool, a sample people file, and tests                                     |

## Safety rules

- Never commit passwords, private keys, ISO files or VM disks (the `.gitignore` blocks the common ones).
- All names, accounts and data are fictional. Every "bad" package is written for the lab and is harmless.
- This is a teaching and demonstration lab, not a hardened production system. See [SECURITY.md](SECURITY.md).

# Safe Python Lab

**How to give an organization the Python it needs, without giving up control of what runs on its computers.**

This repository is a working home-built model of a controlled software supply chain: a reviewed route for packages to reach employees, and a way to find and fix them later if one turns out to be dangerous. Everything runs on one Windows PC with free software. Each piece mirrors a control an enterprise would run, so the lab can be shown to a decision-maker on paper and demonstrated on a screen.

> **Status (2026-12-17):** the lab is built and tested through guide 8. Every test and its result is in the [test register](docs/tests.md). Audit records, recordings and packaged executables (guides 9 to 11) are designs. What the lab does **not** stop is written down in [known gaps](docs/known-gaps.md).

---

## The pain

Employees who automate their work need Python. The organization's usual answer is "no", because a single `pip install` downloads other people's code that then runs with the employee's own access. That answer rarely holds. Three problems keep coming back:

1. **How do users know what is safe to download?** They don't. The public index is open to anyone, so a package that looks right can be a lookalike, abandoned, or malicious. Asking every employee to judge is not a control.
2. **How do I contact a user who downloaded something we thought was safe but is now an issue?** Most organizations cannot say who has what. When a flaw is announced, they either warn everybody (and are ignored) or find out too late.
3. **How do we prevent Shadow IT?** If the safe route is slower than the unsafe one, people take the unsafe one, and nobody in IT or security can see it.

### Why this matters more in the age of AI

Security and IT teams are now accountable for more than they were: more code is written, by more people, faster, and the same tools that speed up honest work also lower the effort for attackers to produce convincing fakes ([TechTarget](https://www.techtarget.com/it-strategy/feature/Slopsquatting-explained-When-AI-code-turns-malicious)). One concrete example is **slopsquatting**: AI coding assistants sometimes suggest package names that do not exist, and an attacker can register that name and fill it with malicious code ([Socket](https://socket.dev/glossary/slopsquatting), [The Register](https://www.theregister.com/2025/04/12/ai_code_suggestions_sabotage_supply_chain/)). A developer, or an AI agent installing on their behalf, can then install the attacker's code without noticing. Defences based on similar-looking names do not catch this, because the invented name may not resemble anything real.

A repository that contains only reviewed packages defeats that attack by construction: the invented name is simply not there. That is the idea this lab demonstrates.

---

## The approach: four questions

The design answers four questions in order. Each of the three pains is solved by some of them.

| Question                      | In plain words                                                                                            | Answered by     | Fixes pain |
| ----------------------------- | --------------------------------------------------------------------------------------------------------- | --------------- | ---------- |
| **WHO** is asking?            | Every person signs in as themselves, and a group decides what they may use                                | Pieces 1, 2     | 1, 3       |
| **WHAT** may they get?        | A private repository that holds only reviewed packages, each with a signed decision                       | Pieces 3 to 7   | 1          |
| **HOW** do we stop shortcuts? | Laptop settings, a network with no way to the public index, and (in production) rules about what may run  | Pieces 8 to 10  | 3          |
| **WHERE** did it end up?      | An inventory of every computer, a response process that tells only the people affected, and audit records | Pieces 11 to 13 | 2          |

---

## The architecture

Thirteen numbered pieces. **The numbers are the same in every diagram, table and scenario.** Colour shows the question the piece answers: blue is WHO, green is WHAT, orange is HOW, purple is WHERE. A dashed outline means the piece is planned or not built.

```mermaid
flowchart LR
  subgraph WHO["WHO is asking?"]
    N1["1 · Identity<br/>and groups"]
    N2["2 · Policy<br/>delivery"]
  end
  subgraph WHAT["WHAT may they get?"]
    N3["3 · Public<br/>package index"] -->|"copied in"| N4["4 · Quarantine"]
    N4 --> N5{"5 · Vetting:<br/>rules and a person"}
    N5 --> N7["7 · Decision<br/>record"]
    N5 -->|"approved only"| N6["6 · Approved<br/>repository"]
  end
  subgraph HOW["HOW do we stop shortcuts?"]
    N8["8 · Laptop<br/>settings"]
    N9["9 · Network<br/>control"]
    N10["10 · Run<br/>control"]
  end
  LAP(["Employee laptop"])
  subgraph WHERE["WHERE did it end up?"]
    N11["11 · Inventory"]
    N12["12 · Response"]
    N13["13 · Audit<br/>records"]
  end
  N1 -->|"who may read"| N6
  N2 -->|"pushes"| N8
  N6 -->|"only source"| LAP
  N8 & N9 & N10 -.->|"guard rails"| LAP
  LAP -->|"reports what it has"| N11
  N11 --> N12
  N12 -->|"notify and verify"| LAP
  N12 -->|"recall"| N6
  N5 & N6 & N11 & N12 -.->|"evidence"| N13

  classDef who fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef what fill:#dcfce7,stroke:#15803d,color:#0f172a
  classDef how fill:#ffedd5,stroke:#c2410c,color:#0f172a
  classDef where fill:#f3e8ff,stroke:#7e22ce,color:#0f172a
  classDef planned stroke-dasharray:5 5
  class N1,N2 who
  class N3,N4,N5,N6,N7 what
  class N8,N9,N10 how
  class N11,N12,N13 where
  class N10,N13 planned
```

**How to read it:** follow a package left to right through the green box: it comes in, waits in quarantine, gets a decision, and only then is stocked. Employees only ever reach the approved repository. The loop at the bottom is what keeps it safe over time: the laptop reports what it has, and the response piece can notify the owner and pull the package back.

New to this? [How it fits together](docs/enterprise-mapping.md) explains each piece in plain words, who decides at each gate, and a glossary.

### The same architecture, as built in the lab

Same numbers, same colours. This shows where each piece physically lives and what it is built with.

```mermaid
flowchart TB
  subgraph PC["YOUR PC · Windows 11 Pro with Hyper-V"]
    subgraph LV["LAPTOP VM · Windows 11 Enterprise, evaluation"]
      LAP(["Employee laptop"])
      N8["8 · pip.ini and<br/>require-virtualenv"]
      N11a["11 · osquery and sender<br/>every 15 minutes"]
    end
    subgraph SV["SERVER VM · Ubuntu Server"]
      N1["1 · Samba AD"]
      N2["2 · Group Policy"]
      N5["5 · Vetting scripts:<br/>OSV-Scanner, GuardDog,<br/>policy.toml, deny list"]
      N7["7 · Signed receipts<br/>ssh-keygen"]
      N12["12 · respond.py<br/>and outbox"]
      subgraph DK["Docker containers"]
        CAD["Caddy<br/>HTTPS"]
        N3["3 · Fake public<br/>package index"]
        N4["4 · Nexus<br/>pypi-quarantine"]
        N6["6 · Nexus pypi-approved<br/>and pypi-virtual"]
        N11b["11 · Collector"]
      end
    end
    N9["9 · Private virtual switch,<br/>no internet"]
  end
  N10["10 · Run control<br/>not built"]
  N13["13 · Audit log<br/>planned"]
  N1 --> N6
  N2 --> N8
  N3 --> N4 --> N5
  N5 --> N7
  N5 --> N6
  N6 --> CAD --> LAP
  N9 -.-> LAP
  N10 -.-> LAP
  N11a --> CAD --> N11b --> N12
  N12 --> N6
  N5 & N6 & N11b & N12 -.-> N13

  classDef who fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef what fill:#dcfce7,stroke:#15803d,color:#0f172a
  classDef how fill:#ffedd5,stroke:#c2410c,color:#0f172a
  classDef where fill:#f3e8ff,stroke:#7e22ce,color:#0f172a
  classDef planned stroke-dasharray:5 5
  class N1,N2 who
  class N3,N4,N5,N6,N7 what
  class N8,N9,N10 how
  class N11a,N11b,N12,N13 where
  class N10,N13 planned
```

### Key to the numbers

| #   | Piece                | Question | A company would typically run                   | The lab is built with                                  | Status                                                        |
| --- | -------------------- | -------- | ----------------------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------- |
| 1   | Identity and groups  | WHO      | Active Directory                                | Samba AD                                               | Run                                                           |
| 2   | Policy delivery      | WHO      | Group Policy, MECM, Intune                      | Group Policy                                           | Run                                                           |
| 3   | Public package index | WHAT     | The real public index                           | A fake copy, so the lab is safe and offline            | Run                                                           |
| 4   | Quarantine           | WHAT     | Proxy repository                                | Nexus Community Edition (`pypi-quarantine`)            | Run                                                           |
| 5   | Vetting              | WHAT     | Commercial firewall product plus a review board | Our own rules, OSV-Scanner, GuardDog, a human decision | Run by hand; wrapper script not yet proven                    |
| 6   | Approved repository  | WHAT     | Repository manager                              | Nexus (`pypi-approved`, `pypi-virtual`)                | Run                                                           |
| 7   | Decision record      | WHAT     | Approval workflow and signing service           | Signed receipts                                        | Run                                                           |
| 8   | Laptop settings      | HOW      | Managed image                                   | `pip.ini` and a virtual-environment rule               | Run (an overridable default, see [Gap 1](docs/known-gaps.md)) |
| 9   | Network control      | HOW      | Firewalls and web proxy                         | A virtual switch with no internet                      | Run                                                           |
| 10  | Run control          | HOW      | AppLocker or WDAC                               | Not built                                              | **Gap** ([Gap 3](docs/known-gaps.md))                         |
| 11  | Inventory            | WHERE    | Tanium or an EDR                                | osquery and a small collector                          | Run                                                           |
| 12  | Response             | WHERE    | Ticketing, email, security automation           | `respond.py` with an outbox (no email sender)          | Run                                                           |
| 13  | Audit records        | WHERE    | A log system with retention                     | Request logs today; chained audit log planned          | Planned                                                       |

Plain-words versions of every row, and what changes at scale: [How it fits together](docs/enterprise-mapping.md).

---

## Scenarios: what happens if...

This is the quickest way to see what the system does. Each scenario shows the route on the diagram, who decides at every step, what you can expect to see, which tests prove it, and which parts are still honest gaps. As the project reaches completion, the scenario list will grow

| Scenario                                                                                       | The question it answers                                                                                                                                               | Pain | Status                                  |
| ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- | --------------------------------------- |
| [**1. Seeding the repository**](scenarios/1-seeding-the-repository.md)                         | _How do we know a package is safe?_ Known flaws (CVEs), the age gate, the licence gate, behaviour checks, firewall products, and whether a vendor takes the risk away | 1, 3 | Run                                     |
| [**2. An employee needs a package**](scenarios/2-requesting-a-package.md)                      | _What happens when it is approved, when it is refused, and when it arrives embedded in a program?_                                                                    | 1, 3 | Routes A and B run; route C is a design |
| [**3. Something we approved is no longer safe**](scenarios/3-when-something-becomes-unsafe.md) | _Who has it, how do we tell them, how do we escalate, and how do we know it was fixed?_ Packages and Python versions                                                  | 2    | Run                                     |

---

## What has been proven, and what has not

The [test register](docs/tests.md) lists 86 numbered rows: over 60 recorded as passed on the lab, a handful recorded as known gaps or partial results, and the rest not yet run. The code has 79 further automated tests (46 for the inventory collector, 33 for the response tool).

Examples of what is proven: a vulnerable version is refused while the fixed one is approved; a user outside the allowed group is refused; a silent computer shows as **missing**, not clean; a package installed outside a virtual environment is flagged; a recall stops new installs while the inventory still names every holder; people who already fixed a problem are not chased.

**Honest limits.** A user with full control of her own laptop can override pip settings, install her own Python, or keep a password in a plain-text file. The lab answers with the network, with detection, and with the production controls listed in [known gaps](docs/known-gaps.md) rather than pretending a setting is a lock.

---

## Build it yourself

Start with [the map](docs/00-start-here.md), then work through the guides in order. Each step says what it does, why, how to check it, and the alternatives considered. Every command says which machine it runs on (**YOUR PC**, **LAPTOP VM** or **SERVER VM**). A guide marked _Run_ was done on a real lab, and the test register records what was seen, so you can compare your result with a real one.

| #     | Guide                                                                                                                    | Status                           |
| ----- | ------------------------------------------------------------------------------------------------------------------------ | -------------------------------- |
| 0     | [Start here](docs/00-start-here.md), [concepts](docs/00-concepts.md), [how it fits together](docs/enterprise-mapping.md) | Reading                          |
| 1     | [Host and VMs](docs/01-host-and-vms.md)                                                                                  | Run                              |
| 2     | [Domain](docs/02-domain.md)                                                                                              | Run                              |
| 3     | [Repository](docs/03-repository.md)                                                                                      | Run                              |
| 4, 4b | [Vetting](docs/04-vetting.md), [prove the gate refuses](docs/04b-prove-the-gate.md)                                      | Run                              |
| 5     | [Python and VS Code](docs/05-runtime-and-vscode.md)                                                                      | Run                              |
| 6     | [Laptop configuration](docs/06-endpoint-config.md)                                                                       | Run                              |
| 7     | [Inventory](docs/07-inventory.md)                                                                                        | Run, including Python versions   |
| 8     | [Response](docs/08-response.md)                                                                                          | Built; 8-1 to 8-3 run on the lab |
| 9     | [Audit](docs/09-audit.md)                                                                                                | Design                           |
| 10    | [Recordings](docs/10-recordings.md)                                                                                      | Design                           |
| 11    | [Packaged executables](docs/11-packaged-executables.md)                                                                  | Design                           |

Stuck? [Troubleshooting](docs/troubleshooting.md) and [error codes](docs/error-codes.md). Why each choice was made: [decisions](docs/decisions.md).

Run the automated tests (no lab needed, Python 3.11 or newer):

```bash
python3 -I inventory/test_collector.py
python3 -I response/test_respond.py
```

## Repository layout

| Path                                 | What it holds                                                                          |
| ------------------------------------ | -------------------------------------------------------------------------------------- |
| `scenarios/`                         | The three scenario walk-throughs, and a folder for lab screenshots                     |
| `docs/`                              | Guides 1 to 11, the test register, decisions, known gaps, error codes, troubleshooting |
| `lab-files/`                         | `compose.yaml` and `Caddyfile` for the server                                          |
| `vetting/`, `scripts/`, `test-data/` | Package review: rules, deny list, receipts, helpers, a sample advisory                 |
| `inventory/`                         | The Windows sender, the collector service, the Python version policy, and tests        |
| `response/`                          | The response tool, a sample people file, and tests                                     |

## Safety rules

- Never commit passwords, private keys, ISO files or VM disks (the `.gitignore` blocks the common ones).
- All names, accounts and data are fictional. Every "bad" package is written for the lab and is harmless.
- This is a teaching and demonstration lab, not a hardened production system. See [SECURITY.md](SECURITY.md).

# Safe Python Lab

**How to give an organization the Python it needs, without giving up control of what runs on its computers.**

This repository is a working home-built model of a controlled software supply chain: a reviewed route for packages to reach employees, and a way to find and fix them later if one turns out to be dangerous. Everything runs on one Windows PC with free software. Each piece mirrors a control an enterprise would run, so the lab can be shown to a decision-maker on paper and demonstrated on a screen.

> **Status (2026-12-17):** the lab is built and tested through guide 8. Every test and its result is in the [test register](docs/tests.md). Audit records, recordings and packaged executables (guides 9 to 11) are designs. What the lab does **not** stop is written down in [known gaps](docs/known-gaps.md).

---

## The pain

Employees who automate their work need Python. The organization's usual answer is "no", because a single `pip install` downloads other people's code that then runs with the employee's own access. That answer rarely holds. Three problems keep coming back:

1. **How do users know what is safe to download?** They don't. The public index is open to anyone, so a package that looks right can be a lookalike, abandoned, or malicious. Asking every employee to judge is not a control.
2. **How do I contact a user who downloaded something we thought was safe but is now an issue?** Most organizations cannot say who has what. When a flaw is announced, they either warn everybody (and are ignored) or find out too late.
3. **How do we prevent Shadow IT?** If the safe route is slower than the unsafe one, people take the unsafe one, and nobody in IT or security can see it.

### Why this matters more in the age of AI

Security and IT teams are now accountable for more than they were: more code is written, by more people, faster, and the same tools that speed up honest work also lower the effort for attackers to produce convincing fakes ([TechTarget](https://www.techtarget.com/it-strategy/feature/Slopsquatting-explained-When-AI-code-turns-malicious)). One concrete example is **slopsquatting**: AI coding assistants sometimes suggest package names that do not exist, and an attacker can register that name and fill it with malicious code ([Socket](https://socket.dev/glossary/slopsquatting), [The Register](https://www.theregister.com/2025/04/12/ai_code_suggestions_sabotage_supply_chain/)). A developer, or an AI agent installing on their behalf, can then install the attacker's code without noticing. Defences based on similar-looking names do not catch this, because the invented name may not resemble anything real.

A repository that contains only reviewed packages defeats that attack by construction: the invented name is simply not there. That is the idea this lab demonstrates.

---

## The approach: four questions

The design answers four questions in order. Each of the three pains is solved by some of them.

| Question                      | In plain words                                                                                            | Answered by     | Fixes pain |
| ----------------------------- | --------------------------------------------------------------------------------------------------------- | --------------- | ---------- |
| **WHO** is asking?            | Every person signs in as themselves, and a group decides what they may use                                | Pieces 1, 2     | 1, 3       |
| **WHAT** may they get?        | A private repository that holds only reviewed packages, each with a signed decision                       | Pieces 3 to 7   | 1          |
| **HOW** do we stop shortcuts? | Laptop settings, a network with no way to the public index, and (in production) rules about what may run  | Pieces 8 to 10  | 3          |
| **WHERE** did it end up?      | An inventory of every computer, a response process that tells only the people affected, and audit records | Pieces 11 to 13 | 2          |

---

## The architecture

Thirteen numbered pieces. **The numbers are the same in every diagram, table and scenario.** Colour shows the question the piece answers: blue is WHO, green is WHAT, orange is HOW, purple is WHERE. A dashed outline means the piece is planned or not built.

```mermaid
flowchart LR
  subgraph WHO["WHO is asking?"]
    N1["1 · Identity<br/>and groups"]
    N2["2 · Policy<br/>delivery"]
  end
  subgraph WHAT["WHAT may they get?"]
    N3["3 · Public<br/>package index"] -->|"copied in"| N4["4 · Quarantine"]
    N4 --> N5{"5 · Vetting:<br/>rules and a person"}
    N5 --> N7["7 · Decision<br/>record"]
    N5 -->|"approved only"| N6["6 · Approved<br/>repository"]
  end
  subgraph HOW["HOW do we stop shortcuts?"]
    N8["8 · Laptop<br/>settings"]
    N9["9 · Network<br/>control"]
    N10["10 · Run<br/>control"]
  end
  LAP(["Employee laptop"])
  subgraph WHERE["WHERE did it end up?"]
    N11["11 · Inventory"]
    N12["12 · Response"]
    N13["13 · Audit<br/>records"]
  end
  N1 -->|"who may read"| N6
  N2 -->|"pushes"| N8
  N6 -->|"only source"| LAP
  N8 & N9 & N10 -.->|"guard rails"| LAP
  LAP -->|"reports what it has"| N11
  N11 --> N12
  N12 -->|"notify and verify"| LAP
  N12 -->|"recall"| N6
  N5 & N6 & N11 & N12 -.->|"evidence"| N13

  classDef who fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef what fill:#dcfce7,stroke:#15803d,color:#0f172a
  classDef how fill:#ffedd5,stroke:#c2410c,color:#0f172a
  classDef where fill:#f3e8ff,stroke:#7e22ce,color:#0f172a
  classDef planned stroke-dasharray:5 5
  class N1,N2 who
  class N3,N4,N5,N6,N7 what
  class N8,N9,N10 how
  class N11,N12,N13 where
  class N10,N13 planned
```

**How to read it:** follow a package left to right through the green box: it comes in, waits in quarantine, gets a decision, and only then is stocked. Employees only ever reach the approved repository. The loop at the bottom is what keeps it safe over time: the laptop reports what it has, and the response piece can notify the owner and pull the package back.

New to this? [How it fits together](docs/enterprise-mapping.md) explains each piece in plain words, who decides at each gate, and a glossary.

### The same architecture, as built in the lab

Same numbers, same colours. This shows where each piece physically lives and what it is built with.

```mermaid
flowchart TB
  subgraph PC["YOUR PC · Windows 11 Pro with Hyper-V"]
    subgraph LV["LAPTOP VM · Windows 11 Enterprise, evaluation"]
      LAP(["Employee laptop"])
      N8["8 · pip.ini and<br/>require-virtualenv"]
      N11a["11 · osquery and sender<br/>every 15 minutes"]
    end
    subgraph SV["SERVER VM · Ubuntu Server"]
      N1["1 · Samba AD"]
      N2["2 · Group Policy"]
      N5["5 · Vetting scripts:<br/>OSV-Scanner, GuardDog,<br/>policy.toml, deny list"]
      N7["7 · Signed receipts<br/>ssh-keygen"]
      N12["12 · respond.py<br/>and outbox"]
      subgraph DK["Docker containers"]
        CAD["Caddy<br/>HTTPS"]
        N3["3 · Fake public<br/>package index"]
        N4["4 · Nexus<br/>pypi-quarantine"]
        N6["6 · Nexus pypi-approved<br/>and pypi-virtual"]
        N11b["11 · Collector"]
      end
    end
    N9["9 · Private virtual switch,<br/>no internet"]
  end
  N10["10 · Run control<br/>not built"]
  N13["13 · Audit log<br/>planned"]
  N1 --> N6
  N2 --> N8
  N3 --> N4 --> N5
  N5 --> N7
  N5 --> N6
  N6 --> CAD --> LAP
  N9 -.-> LAP
  N10 -.-> LAP
  N11a --> CAD --> N11b --> N12
  N12 --> N6
  N5 & N6 & N11b & N12 -.-> N13

  classDef who fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef what fill:#dcfce7,stroke:#15803d,color:#0f172a
  classDef how fill:#ffedd5,stroke:#c2410c,color:#0f172a
  classDef where fill:#f3e8ff,stroke:#7e22ce,color:#0f172a
  classDef planned stroke-dasharray:5 5
  class N1,N2 who
  class N3,N4,N5,N6,N7 what
  class N8,N9,N10 how
  class N11a,N11b,N12,N13 where
  class N10,N13 planned
```

### Key to the numbers

| #   | Piece                | Question | A company would typically run                   | The lab is built with                                  | Status                                                        |
| --- | -------------------- | -------- | ----------------------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------- |
| 1   | Identity and groups  | WHO      | Active Directory                                | Samba AD                                               | Run                                                           |
| 2   | Policy delivery      | WHO      | Group Policy, MECM, Intune                      | Group Policy                                           | Run                                                           |
| 3   | Public package index | WHAT     | The real public index                           | A fake copy, so the lab is safe and offline            | Run                                                           |
| 4   | Quarantine           | WHAT     | Proxy repository                                | Nexus Community Edition (`pypi-quarantine`)            | Run                                                           |
| 5   | Vetting              | WHAT     | Commercial firewall product plus a review board | Our own rules, OSV-Scanner, GuardDog, a human decision | Run by hand; wrapper script not yet proven                    |
| 6   | Approved repository  | WHAT     | Repository manager                              | Nexus (`pypi-approved`, `pypi-virtual`)                | Run                                                           |
| 7   | Decision record      | WHAT     | Approval workflow and signing service           | Signed receipts                                        | Run                                                           |
| 8   | Laptop settings      | HOW      | Managed image                                   | `pip.ini` and a virtual-environment rule               | Run (an overridable default, see [Gap 1](docs/known-gaps.md)) |
| 9   | Network control      | HOW      | Firewalls and web proxy                         | A virtual switch with no internet                      | Run                                                           |
| 10  | Run control          | HOW      | AppLocker or WDAC                               | Not built                                              | **Gap** ([Gap 3](docs/known-gaps.md))                         |
| 11  | Inventory            | WHERE    | Tanium or an EDR                                | osquery and a small collector                          | Run                                                           |
| 12  | Response             | WHERE    | Ticketing, email, security automation           | `respond.py` with an outbox (no email sender)          | Run                                                           |
| 13  | Audit records        | WHERE    | A log system with retention                     | Request logs today; chained audit log planned          | Planned                                                       |

Plain-words versions of every row, and what changes at scale: [How it fits together](docs/enterprise-mapping.md).

---

## Scenarios: what happens if...

This is the quickest way to see what the system does. Each scenario shows the route on the diagram, who decides at every step, what you can expect to see, which tests prove it, and which parts are still honest gaps. As the project reaches completion, the scenario list will grow

| Scenario                                                                                       | The question it answers                                                                                                                                               | Pain | Status                                  |
| ---------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- | --------------------------------------- |
| [**1. Seeding the repository**](scenarios/1-seeding-the-repository.md)                         | _How do we know a package is safe?_ Known flaws (CVEs), the age gate, the licence gate, behaviour checks, firewall products, and whether a vendor takes the risk away | 1, 3 | Run                                     |
| [**2. An employee needs a package**](scenarios/2-requesting-a-package.md)                      | _What happens when it is approved, when it is refused, and when it arrives embedded in a program?_                                                                    | 1, 3 | Routes A and B run; route C is a design |
| [**3. Something we approved is no longer safe**](scenarios/3-when-something-becomes-unsafe.md) | _Who has it, how do we tell them, how do we escalate, and how do we know it was fixed?_ Packages and Python versions                                                  | 2    | Run                                     |

---

## What has been proven, and what has not

The [test register](docs/tests.md) lists 86 numbered rows: over 60 recorded as passed on the lab, a handful recorded as known gaps or partial results, and the rest not yet run. The code has 79 further automated tests (46 for the inventory collector, 33 for the response tool).

Examples of what is proven: a vulnerable version is refused while the fixed one is approved; a user outside the allowed group is refused; a silent computer shows as **missing**, not clean; a package installed outside a virtual environment is flagged; a recall stops new installs while the inventory still names every holder; people who already fixed a problem are not chased.

**Honest limits.** A user with full control of her own laptop can override pip settings, install her own Python, or keep a password in a plain-text file. The lab answers with the network, with detection, and with the production controls listed in [known gaps](docs/known-gaps.md) rather than pretending a setting is a lock.

---

## Build it yourself

Start with [the map](docs/00-start-here.md), then work through the guides in order. Each step says what it does, why, how to check it, and the alternatives considered. Every command says which machine it runs on (**YOUR PC**, **LAPTOP VM** or **SERVER VM**). A guide marked _Run_ was done on a real lab, and the test register records what was seen, so you can compare your result with a real one.

| #     | Guide                                                                                                                    | Status                           |
| ----- | ------------------------------------------------------------------------------------------------------------------------ | -------------------------------- |
| 0     | [Start here](docs/00-start-here.md), [concepts](docs/00-concepts.md), [how it fits together](docs/enterprise-mapping.md) | Reading                          |
| 1     | [Host and VMs](docs/01-host-and-vms.md)                                                                                  | Run                              |
| 2     | [Domain](docs/02-domain.md)                                                                                              | Run                              |
| 3     | [Repository](docs/03-repository.md)                                                                                      | Run                              |
| 4, 4b | [Vetting](docs/04-vetting.md), [prove the gate refuses](docs/04b-prove-the-gate.md)                                      | Run                              |
| 5     | [Python and VS Code](docs/05-runtime-and-vscode.md)                                                                      | Run                              |
| 6     | [Laptop configuration](docs/06-endpoint-config.md)                                                                       | Run                              |
| 7     | [Inventory](docs/07-inventory.md)                                                                                        | Run, including Python versions   |
| 8     | [Response](docs/08-response.md)                                                                                          | Built; 8-1 to 8-3 run on the lab |
| 9     | [Audit](docs/09-audit.md)                                                                                                | Design                           |
| 10    | [Recordings](docs/10-recordings.md)                                                                                      | Design                           |
| 11    | [Packaged executables](docs/11-packaged-executables.md)                                                                  | Design                           |

Stuck? [Troubleshooting](docs/troubleshooting.md) and [error codes](docs/error-codes.md). Why each choice was made: [decisions](docs/decisions.md).

Run the automated tests (no lab needed, Python 3.11 or newer):

```bash
python3 -I inventory/test_collector.py
python3 -I response/test_respond.py
```

## Repository layout

| Path                                 | What it holds                                                                          |
| ------------------------------------ | -------------------------------------------------------------------------------------- |
| `scenarios/`                         | The three scenario walk-throughs, and a folder for lab screenshots                     |
| `docs/`                              | Guides 1 to 11, the test register, decisions, known gaps, error codes, troubleshooting |
| `lab-files/`                         | `compose.yaml` and `Caddyfile` for the server                                          |
| `vetting/`, `scripts/`, `test-data/` | Package review: rules, deny list, receipts, helpers, a sample advisory                 |
| `inventory/`                         | The Windows sender, the collector service, the Python version policy, and tests        |
| `response/`                          | The response tool, a sample people file, and tests                                     |

## Safety rules

- Never commit passwords, private keys, ISO files or VM disks (the `.gitignore` blocks the common ones).
- All names, accounts and data are fictional. Every "bad" package is written for the lab and is harmless.
- This is a teaching and demonstration lab, not a hardened production system. See [SECURITY.md](SECURITY.md).
