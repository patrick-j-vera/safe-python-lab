# 10. Recordings

**Status:** Design. Nothing recorded yet.

**On the map:** not a piece of the system: it demonstrates the pieces. Each recording is one of the [scenarios](../scenarios/1-seeding-the-repository.md) filmed. The screenshot checklists at the bottom of each scenario are the shot list.

## Why record
A recording shows leadership the workflow without a live demo that can fail, and proves the lab did what you say on that day.

## What must work first
| Recording | Guides that must be finished |
|---|---|
| 1 to 4 | 1 to 6 |
| 5, 6 | 7, 8 |
| 7 | 9 |
| 8 | 11 |

## Tool
[OBS Studio](https://obsproject.com/): free and open source. Windows' built-in recorder is easier but offers less control. Run it on the host, capturing the VM window.

## Before each take
| Step | Why |
|---|---|
| Restore the checkpoint for that workflow | Same starting point every time |
| Disconnect the internet cards | Shows the sealed network |
| Set the simulated clock | Escalations happen on camera |
| Check no password or personal detail is visible | Recordings get forwarded |

## The set

| # | Recording | Audience takeaway | Scenario |
|---|---|---|---|
| 1 | Seeding a package, request to receipt | "Safe" has a definition | [1](../scenarios/1-seeding-the-repository.md) |
| 2 | Request: already available | Getting Python is easy | [2, route A](../scenarios/2-requesting-a-package.md) |
| 3 | Request: rejected as unsafe | The gate works, with a reason | [2, route B](../scenarios/2-requesting-a-package.md) |
| 4 | Request: never seen before | New packages have a path | [2, fourth case](../scenarios/2-requesting-a-package.md), then [1](../scenarios/1-seeding-the-repository.md) |
| 5 | Sunsetting a version | Retirement is planned. The lab has the policy and the Python-version tracking, but no automated sunset, so show the policy and the flagged version | [3, Python versions](../scenarios/3-when-something-becomes-unsafe.md) |
| 6 | Targeted notice and escalation | Only affected people hear about it | [3](../scenarios/3-when-something-becomes-unsafe.md) |
| 7 | Auditor trace | We can prove what happened | [3, how everything is tracked](../scenarios/3-when-something-becomes-unsafe.md) (needs guide 9) |
| 8 | A shared `.exe` turns out to be vulnerable | Hidden copies can still be found | [2, route C](../scenarios/2-requesting-a-package.md) (needs guide 11) |

## Shape of each
Keep it to three to five minutes: state the problem, show the action, end with what a manager should conclude. Show a failure being caught, not only success.

Also capture your build attempts, including ones that break. Say honestly in the video what the lab does not cover.

Do not commit video files. Link to them from the README.
