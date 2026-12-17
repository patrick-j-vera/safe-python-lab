# How the home lab mirrors an enterprise design

**Purpose:** show that each piece of the lab is a free stand-in for a control an organization would run for real, and be honest about where the stand-in stops being a faithful model.

**Reading it:** *Control point* is the job to be done. *Enterprise* is what a large organization typically uses. *Lab* is what this repository builds. *Same* is what carries over unchanged. *Changes at scale* is what you would add.

## The map

| Control point | Enterprise | Lab | Same | Changes at scale |
|---|---|---|---|---|
| **Identity** (who is asking) | Active Directory, single sign-on | Samba AD, groups `PyUsers` | One identity per person; group membership is the permission | Joiner/mover/leaver process, MFA, many groups and owners |
| **Policy delivery** to laptops | Group Policy, MECM, Intune | Group Policy | The same settings reach every laptop and users cannot edit them | Staged rollouts, compliance reporting, exceptions by group |
| **Repository** (what may they get) | Nexus Repository (or similar) with a firewall product | Nexus Community Edition: `pypi-quarantine` (proxy), `pypi-approved` (hosted), `pypi-virtual` (group readable only by `PyUsers`) | Three-stage structure; users can only see the approved set | High availability, storage and cleanup policies, a commercial firewall product doing automatic quarantine |
| **Vetting** (should it be approved) | Vendor scanning plus a review board | Our own rules (`vetting/policy.toml`, deny list), a vulnerability scan, and a human decision | Scan, then rules, then a person; fail closed; every decision recorded | Many reviewers, service levels, a risk acceptance process, scanning at volume |
| **Decision record** | Ticket or approval workflow | Signed receipt per package (`ssh-keygen -Y sign`), hash-checked against the real file | Evidence that survives: who approved, what, under which policy version | A signing service or hardware-protected key; records in a ledger the approver cannot edit |
| **Laptop settings** | Managed image plus configuration | `pip.ini` with `require-virtualenv`, the repository as the only index, a trusted certificate, managed Python in a protected folder | The default path is the safe path | Application control makes it enforceable, not just the default |
| **Network control** | Firewalls, web proxy | A Hyper-V switch with no internet, tested with the cable pulled | Laptops cannot reach the public index at all | Egress allow-lists by group; separate paths for build machines |
| **TLS and certificates** | Enterprise PKI | Caddy internal CA, trusted by policy | The laptop verifies the repository's identity | Certificate lifecycle, revocation, automated renewal |
| **Endpoint inventory** | Endpoint tooling such as Tanium, EDR | osquery cross-check plus a folder scan, a collector with one token per computer | One scheduled scan per laptop; the server never trusts a silent laptop; reports cannot be replayed or sent as another computer | Coverage reporting for the whole fleet, agents managed by the endpoint team |
| **Response** (notify, escalate, verify) | Ticketing, email, SOAR | `respond.py`: cases, notices in an outbox, 0/24/48/72 hour ladder, manager-signed exceptions, re-scan to verify | Only holders are told; a claim is not a fix; hour 72 asks a person, never an automatic cutoff | Real email and chat, a directory feed for managers, integration with incident process |
| **Audit** | SIEM, log retention | Nexus request log joins the inventory; audit export is planned | "Who downloaded what, from which address" | Retention, tamper-proof storage, reporting to auditors |
| **Stop unapproved programs running** | AppLocker or WDAC, plus endpoint protection | **Not built** (documented gap; detection only) | n/a | This is the control that turns settings into rules |

## What the lab cannot show

- **Scale and availability.** One server, one laptop, a handful of users. Nothing here shows what happens with thousands of laptops, or when the repository is down.
- **People and process.** The 0/24/48/72-hour ladder is a policy sketch. Real wording, who is told, and what sanctions follow need legal and HR review ([guide 8](08-response.md) says so).
- **Prevention against an administrator.** The sender runs as SYSTEM and the lab trusts what a laptop reports about itself ([known gaps](known-gaps.md), Gap 5).
- **Commercial detection quality.** The lab's scanner and rules catch what the lab's test packages do. A commercial product's depth and update feed are not modelled.

## Where the stand-ins differ in an important way

- **Samba AD is not Active Directory.** It speaks the same protocols well enough for a lab, but real group, replication and tooling behavior differs.
- **Group Policy delivery** in the lab is proven for the settings used (extension allow-list), not for a full fleet.
- **Windows** is Microsoft's time-limited evaluation image, not a licensed enterprise deployment.

## How to use this page in a conversation

For each row, the question to ask an organization is: **"Which of these do you already have, and which are missing?"** Most already have identity, policy delivery, network control and a repository. The gaps are usually the vetting decision record, inventory by package version, and a response process that tells only the people affected.
