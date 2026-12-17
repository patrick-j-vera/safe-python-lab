# Scenario 1: Seeding the repository

**The question a manager asks:** *"How do we know a package is safe before we let anyone download it?"*

**Short answer.** We never know for certain. We gather evidence from several independent sources, apply written rules, and have a person make the final call. The decision is recorded and signed, so it can be shown to an auditor later. Anything we cannot judge is held back, never approved by default.

| | |
|---|---|
| **Pain it addresses** | 1. How do users know what is safe to download? 3. Shadow IT |
| **Questions answered** | **WHAT** may they get? (also **WHO** decides) |
| **Pieces involved** | 3 Public index, 4 Quarantine, 5 Vetting, 7 Decision record, 6 Approved repository (see the [key](../README.md#key-to-the-numbers)) |
| **Status in the lab** | Run by hand end to end, and the refusals proven. The wrapper script that does it in one command is not yet proven on the lab server |
| **Technical detail** | [Guide 4: Vetting](../docs/04-vetting.md), [Guide 4b: prove the gate refuses](../docs/04b-prove-the-gate.md) |

## What "seeding" means

The private repository starts empty. Seeding is filling it with the packages the organization has decided to allow, one reviewed package at a time. A company usually starts with what its teams already use (their dependency lists), then grows on request ([Scenario 2](2-requesting-a-package.md)).

One package is never just one package: it brings its own dependencies. So a request is first **resolved** into the full list of everything it would pull in, and **every item on that list** goes through the checks below.

## The route, step by step

```mermaid
flowchart TD
  R["Someone asks for a package"] --> S1["Resolve: the full list of packages it brings with it"]
  S1 --> S2["3 Fetch exact files from the public index into 4 Quarantine"]
  S2 --> S3{"Deny list: is this name or version never allowed?"}
  S3 -->|"yes"| REJ["Rejected"]
  S3 -->|"no"| S4["5 Checks: known flaws, age, licence, behaviour"]
  S4 --> S5{"Suggested outcome"}
  S5 -->|"clear"| PASS["Pass"]
  S5 -->|"too new, or cannot be judged"| HOLD["Hold: wait or investigate"]
  S5 -->|"unusual licence or suspicious behaviour"| REV["Review: a person decides"]
  S5 -->|"known flaw"| REJ
  REV --> PASS
  PASS --> S6["7 Signed receipt: what, who decided, under which rules"]
  S6 --> S7["6 Publish to the approved repository"]
  REJ --> LOG["Recorded, with the reason"]
  HOLD --> LOG
```

| Step | What happens | Question | What you can expect to see |
|---|---|---|---|
| Resolve | The request becomes a complete list of packages and exact versions | WHAT | A list, not one name |
| Fetch to quarantine | Exact files are downloaded into a repository nobody but the reviewer can read | WHAT | Files in `pypi-quarantine`; users cannot see them |
| Deny list | Names and versions that are never allowed (other installers, known-bad versions, lookalike spellings) | WHAT | Instant rejection with a reason, even before scanning |
| Checks | Four independent kinds of evidence, below | WHAT | One result per check, and one overall suggestion |
| Decision | The script **suggests**; a person **decides**. Disagreeing needs a recorded reason | **WHO** | An override is possible but always leaves a trace |
| Receipt | A signed record of the package's fingerprint, the checks, the decision and the policy version | WHAT | A file that fails verification if one character changes |
| Publish | The approved file is copied to the repository users can read | WHAT | The package appears for users; nothing else does |

## The four kinds of evidence

| Evidence | What it tells you | Where the facts come from | In the lab |
|---|---|---|---|
| **Known flaws** (CVE and advisories) | Someone has publicly reported a weakness in this exact version | A **CVE** is a public ID for a known flaw. Databases such as [OSV](https://osv.dev), the [GitHub Advisory Database](https://github.com/advisories) and the [NVD](https://nvd.nist.gov) list which versions are affected. A severity score (CVSS) says how bad; the [CISA known-exploited list](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) says which flaws attackers are using right now; [EPSS](https://www.first.org/epss) estimates how likely exploitation is | `OSV-Scanner` reads a local advisory file (`LAB-2026-0001`), because the lab has no internet |
| **Age gate** | A brand-new release has had no time for the world to notice a problem. Many malicious uploads are reported soon after they appear, so waiting is cheap protection | The upload date from the package index | Packages younger than 14 days are **held** (`policy.toml`) |
| **Licence gate** | The licence says what the organization may legally do with the code. Some licences impose obligations (for example sharing your own code) that legal should approve | The package's own metadata | Only a short list is accepted automatically; anything else goes to **review** |
| **Behaviour** | Does the package do things honest packages rarely do, such as run code the moment Python starts, or hide what it does? | Static analysis. [GuardDog](https://github.com/DataDog/guarddog) is an open-source example | A package that runs code at startup goes to **review** |

Plus two checks that need no outside source: the **deny list** (our own list of never-allowed names) and **name normalisation**, so that `Lab_Vuln` and `lab-vuln` are recognised as the same package and a renamed copy cannot slip past.

### What a larger organization adds

These are signals the lab does not build, but a company would consider. They are examples, not endorsements.

- **Reputation and provenance:** who maintains it, how it is built, whether the publisher signed it (for example [OpenSSF Scorecard](https://securityscorecards.dev)).
- **A commercial or open-source "firewall" in front of the repository.** Products such as Sonatype Repository Firewall, JFrog Curation or Socket, and open-source tools such as OSV-Scanner, pip-audit and GuardDog, do the evidence-gathering automatically and keep their data feeds current.
- **An AI-era check:** AI coding assistants sometimes suggest package names that **do not exist**, and attackers can register those names with malicious code in them ([why this matters](../README.md#why-this-matters-more-in-the-age-of-ai)). A repository that only contains reviewed packages makes that attack fail: the invented name is simply not there.

## Does a firewall or vendor service transfer the risk?

Partly, and it is worth being exact about which part.

| What can move to a vendor | What stays with the organization |
|---|---|
| The **work** of gathering evidence and keeping data feeds current | The **decision** to allow a package, and being able to show who made it |
| **Speed:** a vendor sees patterns across many customers | **Liability** for what happens on your own systems. A contract may share some cost; it rarely removes it. Ask legal and read the terms |
| **Evidence of due diligence** that insurers and auditors recognise | **Responsibility to act** when the vendor reports a problem (that is [Scenario 3](3-when-something-becomes-unsafe.md)) |

The practical answer: a firewall or service **lowers the cost and raises the quality of the evidence**; it does not remove the need for a recorded decision, a person who owns it, and a way to recall what was approved.

## Who decides what

| Decision | Owner | Recorded as |
|---|---|---|
| Which rules apply (age limit, accepted licences, deny list) | Security, through a reviewed change to a file | A new policy version; every receipt names the version that judged it |
| Approve, hold or reject a package | The reviewer (two people for a "review") | The signed receipt |
| Override the script's suggestion | The reviewer, with a written reason | The receipt shows suggestion, decision and reason |

## What it proves in the lab

All of these passed on 2026-12-15 (see the [test register](../docs/tests.md)):

| Test | Shows |
|---|---|
| 4-1 | One package goes from request to published, with a signed receipt |
| 4-2 | The scanner really reports the planted flaw (a scanner that never reports anything is untested) |
| 4b-A1 to A8 | Good package passes; the vulnerable version is rejected while the fixed one passes; a too-new package is held; an unusual licence and a suspicious startup file go to review; other installers and a lookalike name are denied |
| 4b-B1 to B3 | A broken scanner, missing evidence or an unknown package all **hold** (fail closed) |
| 4b-C1 to C4 | Receipts verify; one changed character fails; the wrong file fails; an override needs a reason |
| 4b-D1 to D3 | Re-publishing an approved version is refused; users see only approved files |

All "bad" packages are fictional and harmless. No real malware is used.

## Evidence checklist (screenshots to add)

| File in `scenarios/images/` | Take it from | Shows | Test |
|---|---|---|---|
| `s1-01-quarantine-vs-approved.png` | Nexus web page, Browse | The same package in quarantine and, after approval, in approved | 4-1 |
| `s1-02-evaluate-hold-review-reject.png` | **SERVER VM** terminal | The suggested outcomes for the planted packages | 4b-A |
| `s1-03-receipt-verified-and-tampered.png` | **SERVER VM** terminal | One verification passing, one failing after a one-character change | 4b-C |
| `s1-04-users-see-only-approved.png` | **LAPTOP VM** | `pip install` of an approved package works; a held one is "not found" | 6-3 |

## Limits to be honest about

- The scanners catch what they know about. A brand-new attack with no report and no suspicious behaviour can pass. This is why [Scenario 3](3-when-something-becomes-unsafe.md) exists.
- The lab's vulnerability feed is a local test file. A real deployment connects to live feeds.
- The age gate delays fixes too. The rules allow a reviewed exception for urgent security updates.
