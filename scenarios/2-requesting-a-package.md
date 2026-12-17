# Scenario 2: An employee needs a package

**The question a manager asks:** _"An employee wants a Python library. What happens, and what stops them from just grabbing it?"_

**Short answer.** There is exactly one door, and it only opens for packages that were reviewed in advance ([Scenario 1](1-seeding-the-repository.md)). What happens depends on which of three situations the package is in. The employee never has to understand the reasons; IT can see them.

|                        |                                                                                                                                                        |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Pain it addresses**  | 1. How do users know what is safe? 3. Shadow IT                                                                                                        |
| **Questions answered** | **WHO** is asking, **WHAT** may they get, **HOW** do we stop shortcuts                                                                                 |
| **Pieces involved**    | 1 Identity, 6 Approved repository, 8 Laptop settings, 9 Network control, 10 Run control, 11 Inventory (see the [key](../README.md#key-to-the-numbers)) |
| **Status in the lab**  | Routes A and B run and proven. Route C is a design only                                                                                                |
| **Technical detail**   | [Guide 3](../docs/03-repository.md), [Guide 6](../docs/06-endpoint-config.md), [Guide 11](../docs/11-packaged-executables.md)                          |

## The one picture

```mermaid
flowchart TD
  U["Employee types: pip install something"] --> W["8 Laptop settings send the request to the company repository only"]
  W --> N{"9 Network: can the laptop reach the public index at all?"}
  N -->|"no, the route is closed"| REPO["6 Company repository"]
  REPO --> G{"1 Is this person in the allowed group?"}
  G -->|"no"| D403["Refused: signed in but not allowed"]
  G -->|"yes"| P{"Is the package in the approved repository?"}
  P -->|"Route A: yes, reviewed"| OK["Installs. The download is logged against the person's name"]
  P -->|"Route B: no, because it failed review or is on the deny list"| NF["Not found. The employee files a request"]
  NF --> REQ["Scenario 1 decides. A rejection comes back with the reason"]
  U2["Route C: the employee turns a script into a program and shares the file"] --> BUILD["Only IT's build machine produces programs. It records every library inside"]
  OK --> INV["11 Inventory records what is installed, per person and version"]
  BUILD --> INV
```

## Route A: the package is approved

**What the employee sees:** nothing unusual. `pip install` works, with no warnings, inside a virtual environment.

| Step | What happens                                                                                         | Question | Evidence                                                                                                |
| ---- | ---------------------------------------------------------------------------------------------------- | -------- | ------------------------------------------------------------------------------------------------------- |
| 1    | The laptop's settings point `pip` at the company repository and nothing else                         | HOW      | The shared `pip.ini`; users cannot edit it (6-8)                                                        |
| 2    | The person signs in as themselves (a stored login, a known weakness: [Gap 4](../docs/known-gaps.md)) | WHO      | The repository's log names the person and the laptop's address (6-11)                                   |
| 3    | The repository checks the person's **group**. Membership is the permission                           | WHO      | A member gets the package; a non-member gets a refusal (`403`), proven for a second account (6-5, 4b-E) |
| 4    | Only approved packages are visible, and only approved **versions**                                   | WHAT     | A package with a flawed older version installs the fixed one only (6-4)                                 |
| 5    | Within a few minutes the inventory records the new package, version, folder and person               | WHERE    | `inv who-has` lists it ([Guide 7](../docs/07-inventory.md))                                             |

**Why the venv rule exists:** projects stay separate, and a package installed outside a virtual environment is flagged by the inventory (7-10).

## Route B: the package is unsafe, or never allowed

This is the case that stops the shortcut: the employee asks for something that failed review, or something on the **deny list**.

| Step | What happens                                                                                                                       | Question    | Evidence                                                                       |
| ---- | ---------------------------------------------------------------------------------------------------------------------------------- | ----------- | ------------------------------------------------------------------------------ |
| 1    | The package is not in the approved repository, so `pip` reports "no matching distribution"                                         | WHAT        | Quarantined packages do not exist for users (6-3)                              |
| 2    | The employee files a request. Scenario 1 runs. The **deny list** is checked first, so a never-allowed name is rejected immediately | WHAT        | Rejection with a reason, before any scanning (4b-A7, A8)                       |
| 3    | The employee is told **why** by a person. The employee is never shown the rules directly                                           | WHO         | The rejection is recorded; an exception needs a named approver and an end date |
| 4    | If the employee tries another way (a different installer, a download from the public site), three things catch it                  | HOW / WHERE | See below                                                                      |

**Three layers behind the refusal, from strongest to weakest:**

| Layer           | What it does                                                                                                                                                                  | Lab status                                                                                    |
| --------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| **Network**     | The laptop cannot reach the public index at all                                                                                                                               | Proven with the cable pulled (1-1)                                                            |
| **Run control** | Only approved programs may run, so an unapproved installer cannot start                                                                                                       | **Not built.** Called out as [Gap 3](../docs/known-gaps.md); a company uses AppLocker or WDAC |
| **Detection**   | The inventory finds unsupported installers (`uv`, `conda`, `poetry`, ...), packages outside a virtual environment, and Pythons that break the version policy, then lists them | Proven (7-4, 7-10, 7-13)                                                                      |

**Be honest about this:** pip settings are defaults a user can override. The lab's real prevention is the network, plus run control in a production setting; detection is what the lab can prove today.

## Route C: the package is embedded

> **Assumption in this page.** I have read "embedded" as: a script and its libraries **packaged inside a program** (an `.exe`) that people then share. If you meant something else, for example a package vendored inside another package, this section is the one to change.

**What goes wrong with embedded code.** An employee (`alex` in the lab) turns `budget.py` into `budget.exe`, with every library copied inside, and emails it to a colleague (`rick`) who has no Python. Later a flaw is found in one of those libraries. A normal inventory sees nothing, because the libraries are not installed anywhere: they are inside the file.

**What the lab designs** ([Guide 11](../docs/11-packaged-executables.md), not yet built):

| Step | What happens                                                                                                              | Question |
| ---- | ------------------------------------------------------------------------------------------------------------------------- | -------- |
| 1    | Programs are built only by IT's **build machine**, from approved packages. A package that is not approved stops the build | WHAT     |
| 2    | The build machine **records every library and version** that went into the program                                        | WHERE    |
| 3    | It **signs** the result, and laptops run only signed programs (needs run control)                                         | HOW      |
| 4    | It **registers fingerprints** of the program, so a renamed or emailed copy is still recognised                            | WHERE    |
| 5    | When a library is later flagged, the **record** (not the laptop) says which programs contain it                           | WHERE    |

People can share the result by email or chat. IT controls the file, not the channel.

## A fourth case you will be asked about

_"The package we need is not in the repository yet."_ That is a **request**, and it goes through [Scenario 1](1-seeding-the-repository.md). The employee waits for the decision; nothing is installed in the meantime.

## Who decides what

| Decision                                       | Owner                                              |
| ---------------------------------------------- | -------------------------------------------------- |
| Who may use the repository at all              | The identity team (group membership)               |
| Whether a requested package is added           | The reviewer, using the written rules              |
| Whether a refusal is overridden for one person | A manager, with a time-limited, recorded exception |

## Evidence checklist (screenshots to add)

| File in `scenarios/images/`        | Take it from             | Shows                                                        | Test      |
| ---------------------------------- | ------------------------ | ------------------------------------------------------------ | --------- |
| `s2-01-route-a-install.png`        | **LAPTOP VM**            | An approved package installs in a venv                       | 6-2       |
| `s2-02-route-b-not-found.png`      | **LAPTOP VM**            | An unapproved package is "not found"                         | 6-3       |
| `s2-03-nonmember-403.png`          | **YOUR PC or LAPTOP VM** | A user outside the group gets `403`                          | 6-5       |
| `s2-04-inventory-sees-install.png` | **SERVER VM**            | `inv who-has` naming the person and version                  | 7-1       |
| `s2-05-flagged-shortcut.png`       | **SERVER VM**            | `inv flagged` listing an installer or an out-of-venv package | 7-4, 7-10 |
