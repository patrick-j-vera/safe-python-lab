# Scenario 3: Something we approved is no longer safe

**The question a manager asks:** _"A package, or a version of Python, that we told people was fine has just been reported as dangerous. Who has it, how do we tell them, and how do we know it was fixed?"_

**Short answer.** Stop new downloads first. Then use the inventory to find exactly who has it, tell only those people, and escalate on a clock if nothing changes. A person saying "I fixed it" is recorded, but only a later scan showing it gone closes the case. After a set time, a human, never the software, decides whether to cut the computer off.

|                        |                                                                                                                                                                                                                                                                                                     |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Pain it addresses**  | 2. How do I contact a user who downloaded something that is now an issue?                                                                                                                                                                                                                           |
| **Questions answered** | **WHERE** did it end up? (and **WHO** is told, **WHAT** is still allowed)                                                                                                                                                                                                                           |
| **Pieces involved**    | 5 Vetting, 6 Approved repository, 11 Inventory, 12 Response, 13 Audit records (see the [key](../README.md#key-to-the-numbers))                                                                                                                                                                      |
| **Status in the lab**  | Run on the lab for the recall, the targeting and the first escalation (8-1 to 8-3), and for tracking Python versions (7-12, 7-13). The malicious path and the 72-hour decision (8-4, 8-5) and the Python-version case are unit-tested only. Notices are files, not email; sunsetting is policy only |
| **Technical detail**   | [Guide 7: Inventory](../docs/07-inventory.md), [Guide 8: Response](../docs/08-response.md)                                                                                                                                                                                                          |

## The timeline

```mermaid
sequenceDiagram
  autonumber
  participant SEC as Security
  participant REPO as 6 Approved repository
  participant INV as 11 Inventory
  participant RESP as 12 Response
  participant USER as Affected person
  participant MGR as Their manager
  participant SM as Security manager

  SEC->>REPO: Advisory arrives. Remove the version so nobody new gets it
  SEC->>RESP: Open a case: package, versions, class, safe version
  RESP->>INV: Who has it installed now?
  RESP->>REPO: Who downloaded it? (request log)
  RESP->>USER: Hour 0: notice with what, where, how to fix, and the deadline
  Note over RESP,USER: Only people who actually have it are told
  USER-->>RESP: Optional: "I removed it" (recorded as a claim, not proof)
  INV->>RESP: Next scan shows it gone, or still there
  RESP->>MGR: Hour 24: still there, so the manager is told
  RESP->>USER: Hour 48: formal notice
  RESP->>SM: Hour 72: decision request to isolate the computer or wait
  SM->>RESP: Decision recorded with a reason (the tool never isolates anything itself)
  RESP->>SEC: Case closes when the scan shows nobody still has it
```

For a **malicious** package the clock is skipped: the urgent notice and the decision request go out at the same moment, because waiting a day helps the attacker.

## The three kinds of problem

| Kind           | Example                           | Response                                                   | Why                                         |
| -------------- | --------------------------------- | ---------------------------------------------------------- | ------------------------------------------- |
| **Notice**     | A bug that is not a security risk | Tell people; no deadline                                   | Forcing a change has a cost with no benefit |
| **Vulnerable** | Honest code with a known flaw     | The full 0 / 24 / 48 / 72 hour ladder                      | People need time to fix it, but not forever |
| **Malicious**  | Code written to do harm           | Ladder skipped: urgent notice and decision request at once | It is already acting                        |

## Step by step

| Step               | What happens                                                                                                                                                                       | Question | Piece  | What you can expect to see                                                              |
| ------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- | ------ | --------------------------------------------------------------------------------------- |
| 1. Detect          | An advisory is published, or a version falls out of policy (end of life, below the minimum patch)                                                                                  | WHERE    | 5, 11  | A flagged row in the inventory, or an entry in an advisory feed                         |
| 2. Stop the spread | The version is removed from the approved repository (the file is kept as evidence)                                                                                                 | WHAT     | 6      | New installs fail. Copies already on laptops **stay**, which is why step 3 exists (8-1) |
| 3. Find holders    | The inventory says who has it installed **now**. The repository's request log says who **downloaded** it. A computer that has not reported is listed to chase, never assumed clean | WHERE    | 11, 12 | A list of people with their computers and folders (8-3)                                 |
| 4. Notify          | Each holder gets a notice naming the package, the folder, how to fix it, and the deadline. People without it get nothing                                                           | WHO      | 12     | One notice file per holder (8-2, 8-3)                                                   |
| 5. Escalate        | If a person still has it at 24 hours, their manager is told. At 48 hours, a formal notice. At 72 hours a human is asked to decide                                                  | WHO      | 12     | Files appear at each step; people who already fixed it are skipped (8-2)                |
| 6. Verify          | The next scan decides, not the person's word. A download-only holder stays open while any computer is silent                                                                       | WHERE    | 11     | The case shows each person as `open` or `fixed`                                         |
| 7. Exceptions      | If a person truly cannot fix it, their **manager** signs a time-limited exception with a reason. Escalation pauses; the case stays open                                            | WHO      | 12     | An exception on record, with an end date and a signer                                   |
| 8. Decide          | At 72 hours the security manager chooses: isolate or wait. The tool records the choice and changes nothing on any computer                                                         | WHO      | 12     | A decision with name, time and reason (8-5, simulated clock)                            |
| 9. Close           | When no holder remains, the case closes. The restore after a false alarm goes back through approval with a recorded reason                                                         | WHAT     | 6, 13  | A closed case with the full history                                                     |

## The same flow for a Python version

Python itself is software with its own flaws and an end-of-life date. The inventory records every Python on every laptop, and each virtual environment's Python (a virtual environment keeps the Python it was built with, so upgrading elsewhere does not fix it).

|                      | Packages                                              | Python versions                                                                                        |
| -------------------- | ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| What is checked      | Installed package and version                         | Interpreter version, against a written policy: approved lines, lowest allowed patch, end-of-life dates |
| How it is found      | Folder scan, cross-checked with osquery               | Each virtual environment's `pyvenv.cfg`, and each `python.exe`'s file properties (never run)           |
| How a case is opened | `respond.py open --package lab-vuln --versions 2.0.0` | `respond.py open --package python --versions "3.10.*"`                                                 |
| The fix asked for    | Remove it from every folder listed                    | Replace Python and **recreate** every virtual environment that used the old one                        |

The Python install manager (a tool that lets a user install their own Python) is recorded as its own type and is not judged against the Python version policy.

## How everything is tracked

A manager's best question here is "how do you know?". The answer is that each fact has one home, and the pieces are joined by package name and version.

| What we need to know                                         | Where it is recorded                                                                                                       | Piece |
| ------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------- | ----- |
| **Why** was it approved?                                     | The signed receipt (evidence, rules version, who decided)                                                                  | 7     |
| **Who downloaded** it, and from which address?               | The repository's request log                                                                                               | 6     |
| **Who has it right now**, and since when? Who had it before? | The inventory, with history                                                                                                | 11    |
| **What were they told**, and did they acknowledge?           | The case record and notice files                                                                                           | 12    |
| **Who claimed a fix**, and what did the scan say?            | The case record (claims are separate from scans)                                                                           | 12    |
| **Who excused whom**, until when?                            | Exceptions, with the signing manager                                                                                       | 12    |
| **Who decided to isolate or wait**, and why?                 | Decisions, with name and reason                                                                                            | 12    |
| Can anyone edit these records afterwards?                    | Planned: a chained audit log where editing an entry breaks every later one ([Guide 9](../docs/09-audit.md), not yet built) | 13    |

## Decisions for and against

| Decision                          | For                       | Against                                                            | What we chose                                                                |
| --------------------------------- | ------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------- |
| Believe "I fixed it"              | Fast, respects the person | People make mistakes or say it to stop the emails                  | **Record it, do not accept it.** Only a scan closes                          |
| Notify everyone, or only holders  | Simple                    | Noise teaches people to ignore real alerts                         | **Only holders** (installed now, or downloaded it)                           |
| Isolate automatically at 72 hours | Fast, no argument         | Software can be wrong; a laptop cut off at a bad moment has a cost | **A person decides**; the tool only asks                                     |
| Allow exceptions                  | Real business needs exist | Exceptions can become permanent by neglect                         | **Allowed**, but only by the person's manager, with a reason and an end date |
| Silent computer counts as clean   | Fewer alerts              | Exactly the computer you most need to find                         | **Never**: silence shows as unknown                                          |

## What it proves in the lab

| Test       | Shows                                                                                                      | Result                               |
| ---------- | ---------------------------------------------------------------------------------------------------------- | ------------------------------------ |
| 8-1        | After removing the package from the repository, new installs fail but the old copy is found and attributed | Passed                               |
| 8-2        | Three holders, one fixes it: only the others are chased                                                    | Passed                               |
| 8-3        | A person who never had it receives nothing                                                                 | Passed                               |
| 8-4        | A malicious package skips the ladder                                                                       | Unit-tested; lab result not recorded |
| 8-5        | A simulated clock jumps 72 hours, and the record says the time was simulated                               | Unit-tested; not yet run on the lab  |
| 7-12, 7-13 | Every Python and its version is listed; changing the policy flags the right ones                           | Passed                               |

## Limits to be honest about

- **Notices are files, not email.** The logic of who and when is the same; connecting a mail system is the only missing piece.
- **People and consequences are policy, not software.** The software records facts: notice sent, acknowledged, version still present. It does not decide negligence or assign liability. Have legal and HR review real wording first.
- **A silent computer cannot be verified**, only chased.
- **Repository logs rotate**, so a very old download may be invisible. The inventory still catches anything installed.
- **Retirement on a schedule** (warn 90 days ahead, then 30, then stop) is written as policy in the guide but is not built.

## Evidence checklist (screenshots to add)

| File in `scenarios/images/`                    | Take it from  | Shows                                                                       | Test       |
| ---------------------------------------------- | ------------- | --------------------------------------------------------------------------- | ---------- |
| `s3-01-recall-404-and-holder-still-listed.png` | **SERVER VM** | `inv who-has` still naming the holder after the repository entry is removed | 8-1        |
| `s3-02-case-opened-people-told.png`            | **SERVER VM** | `respond.py open` listing who was told and how they were found              | 8-3        |
| `s3-03-notice-in-outbox.png`                   | **SERVER VM** | One notice, with the removal instructions and deadline                      | 8-3        |
| `s3-04-fixed-person-not-chased.png`            | **SERVER VM** | `show` with one person `fixed`, and manager notices only for the others     | 8-2        |
| `s3-05-malicious-no-ladder.png`                | **SERVER VM** | Notice and decision request together, no manager step                       | 8-4        |
| `s3-06-simulated-decision-request.png`         | **SERVER VM** | The decision file beginning with the simulated-time banner                  | 8-5        |
| `s3-07-inv-pythons-and-flagged.png`            | **SERVER VM** | `inv pythons` and a flagged out-of-policy Python                            | 7-12, 7-13 |
