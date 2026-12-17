# How it fits together: a guide for decision-makers

**Purpose:** explain, without the technical detail, how software moves from the public internet to an employee's laptop, who decides at each point, and what a company would run for each piece. Every piece has a number that matches the [diagrams and key in the README](../README.md#the-architecture).

**Read this if** you are accountable for the outcome but do not need to know how the tools work. Each section can be read alone. The technical guides are linked from the [map](00-start-here.md).

## The three problems, and where each is solved

| The problem | In plain words | Solved by pieces | Story |
|---|---|---|---|
| **1. What is safe to download?** | Employees cannot judge a package. Do not ask them to | 3 to 7 (review before anyone can download), 1 (only the right group) | [Scenario 1](../scenarios/1-seeding-the-repository.md), [Scenario 2](../scenarios/2-requesting-a-package.md) |
| **2. Who do I contact when something turns bad?** | Know exactly who has it, and tell only them | 11, 12, 13 (inventory, response, audit) | [Scenario 3](../scenarios/3-when-something-becomes-unsafe.md) |
| **3. Shadow IT** | Make the safe route work, and close or watch the others | 8, 9, 10 (settings, network, run control), with 11 as the watch | [Scenario 2](../scenarios/2-requesting-a-package.md) |

These are asked as four questions in the [README](../README.md#the-approach-four-questions): **WHO** is asking, **WHAT** may they get, **HOW** do we stop shortcuts, **WHERE** did it end up.

## The idea in one picture: a supply chain for software

Think of how a hospital or a factory receives goods. Nothing goes straight from the delivery truck to the work floor.

| In a physical supply chain | In this design | Piece |
|---|---|---|
| The **loading dock**: goods arrive, are not yet allowed inside | **Quarantine**: downloaded packages wait here, unreachable by employees | 4 |
| **Inspection**: checked against rules, a person signs off | **Vetting**: automated checks plus a human decision | 5 |
| The **signed inspection report** stays with the goods | **Decision record**: a signed receipt for every approval | 7 |
| The **warehouse**: only inspected goods are stocked | **Approved repository**: the only place employees can get software | 6 |
| **Badge access**: only certain staff may enter | **Identity and groups**: who may use the warehouse | 1 |
| **Locked doors and cameras**: no side entrance | **Laptop settings, network control, run control** | 8, 9, 10 |
| The **asset register**: what is where, and with whom | **Inventory**: every laptop reports what it has | 11 |
| The **product recall**: find every unit, tell only the owners, confirm it came back | **Response**: notices, escalation, verification | 12 |
| The **audit file** | **Audit records**: evidence nobody can quietly change | 13 |

## How data moves

```mermaid
flowchart LR
  subgraph IN["Comes in"]
    A["3 Public index"] --> B["4 Quarantine"]
  end
  subgraph DECIDE["Gets a decision"]
    B --> C["5 Vetting: rules and a person"]
    C --> D["7 Signed record"]
  end
  subgraph SERVE["Is handed out"]
    D --> E["6 Approved repository"]
    E --> F["Employee laptop"]
  end
  subgraph WATCH["Is watched"]
    F --> G["11 Inventory"]
    G --> H["12 Response"]
    H -->|"recall"| E
  end
```

Two things are worth noticing:
1. **Data only moves forward through gates.** Employees only ever touch the third box.
2. **The loop at the bottom is what makes it safe over time.** Approval is not the end: the same system that finds who has something can pull it back.

## How decisions are made

Five gates. At each one, someone or something says yes or no, and the reason is written down.

| Gate | Question | Who decides | On what basis | Where it is recorded |
|---|---|---|---|---|
| **1. Who may ask** | Is this a known person in the right group? | Identity team | Group membership | Sign-in and download logs |
| **2. Is it allowed in** | Is it on the never-allowed list? | The written rules (set by Security) | Deny list and policy | The rule file, version-controlled |
| **3. Is it safe enough** | Known flaws? Too new? Unusual licence? Suspicious behaviour? | The checks suggest; a **person** decides | Evidence, with an override only by written reason | Signed receipt |
| **4. Can it still be there** | Has anything changed since approval? | Security, on a new advisory or an expiring version | Advisory feeds, version policy | Case record |
| **5. Can this computer stay online** | Did the owner fix it? Is an exception justified? | **Never the software.** A manager signs exceptions; the security manager decides isolation | The scan result, a written reason | Decision record with name and time |

**The rule behind the table:** software suggests, people decide, and everything that matters leaves a record.

## What a company would run, piece by piece

Each row says what the job is in plain words, what organizations typically use, what the home lab uses in its place, and what changes with scale.

| # | Piece | The job, in plain words | Typical enterprise tooling | The lab uses | What changes at scale |
|---|---|---|---|---|---|
| 1 | **Identity and groups** | Know who is asking and which group they belong to | Active Directory, single sign-on | Samba AD (a free, compatible directory) | Joiner/mover/leaver process, multi-factor sign-in, group owners |
| 2 | **Policy delivery** | Push the same settings to every laptop; users cannot change them | Group Policy, MECM, Intune | Group Policy | Staged rollouts, compliance reporting |
| 3 | **Public index** | Where the world publishes packages (a source of risk) | The real public package index | A fake copy of one, so the lab is safe and offline | Not under your control: that is the point |
| 4 | **Quarantine** | A holding area nobody but the reviewer can open | Proxy repository inside a repository manager | Nexus Community Edition | High availability, cleanup rules |
| 5 | **Vetting** | Decide whether a package is acceptable | Commercial firewall products plus a review board | Our own rules, an open-source vulnerability scanner, a behaviour scanner, and a human decision | Many reviewers, service levels, volume, live data feeds |
| 6 | **Approved repository** | The only source employees can use | Repository manager (hosted and virtual views) | Nexus Community Edition (`pypi-approved` and `pypi-virtual`) | Backup, replication, retention |
| 7 | **Decision record** | Proof of who approved what, under which rules | Approval workflow or ticket, plus a signing service | Signed receipts using standard SSH signing | A hardware-protected signing key; records the approver cannot edit |
| 8 | **Laptop settings** | Make the safe path the default one | Managed image and configuration | `pip.ini` pointing only at the company repository, a virtual-environment rule | Application control makes it a rule, not a default |
| 9 | **Network control** | The laptop cannot reach the public internet for packages | Firewalls and a web proxy | A private virtual switch with no internet, tested with the cable pulled | Allow-lists by group, separate path for build machines |
| 10 | **Run control** | Only approved programs may start | AppLocker or WDAC, endpoint protection | **Not built** (a documented gap) | The control that turns settings into enforcement |
| 11 | **Inventory** | Know what is installed, per person and version | Endpoint tooling such as Tanium or an EDR | osquery plus a small collector with one secret per computer | Fleet-wide coverage reporting |
| 12 | **Response** | Notify the right people, escalate, confirm | Ticketing, email, security automation | A small tool that writes notices, runs the 0/24/48/72-hour ladder and records exceptions and decisions | Real email and chat, directory feed for managers |
| 13 | **Audit records** | Evidence of everything above, hard to alter | A log system with retention | Request logs today; a chained audit log is **planned** | Retention rules, tamper-evident storage |

## Plain-words glossary

| Term | Meaning |
|---|---|
| **Package** | A bundle of ready-made code someone else wrote, installed with one command |
| **Public index (PyPI)** | The open website where anyone can publish a package. Convenient and unreviewed |
| **Repository** | A private store of packages the company controls |
| **Quarantine** | A holding area where things wait for a decision before anyone can use them |
| **CVE** | A public ID number for a known security flaw |
| **Deny list** | A written list of things that are never allowed |
| **Fail closed** | If a check breaks or cannot decide, the answer is "hold", never "approved" |
| **Signed receipt** | A record that breaks visibly if even one character is changed |
| **Virtual environment** | A separate folder of packages for one project |
| **Inventory** | The list of what each laptop actually has |
| **Shadow IT** | People installing what they need on their own, outside IT's view |
| **Isolation** | Cutting a computer off from the network |

## Questions to put to your own teams

For each numbered piece, ask: **"Do we have this, who owns it, and how would we prove it works?"** Most organizations already have 1, 2, 4, 6, 8 and 9. The usual gaps are:

- **7 and 13:** a record of *why* something was allowed that survives an audit.
- **11:** an inventory by package **and version**, not only by application.
- **12:** a process that tells **only the people affected** and confirms the fix by looking, not by asking.
- **10:** run control, without which every setting is only a default.

## What the lab cannot show

- **Scale and availability.** One server, one laptop, a handful of users.
- **People and process.** The 0/24/48/72-hour ladder is a sketch. Real wording, who is told, and what follows need legal and HR review.
- **Protection from an administrator.** The sender runs as the system, and the lab trusts what a laptop reports about itself ([known gaps](known-gaps.md), Gap 5).
- **Commercial detection depth.** The lab's checks catch what the lab's test packages do, not what a commercial feed knows.
- **Samba is not Active Directory, and the Windows image is a time-limited evaluation.** The same protocols, not the same product.
