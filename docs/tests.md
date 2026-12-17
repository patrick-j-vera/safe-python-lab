# Test register

Every test in the plan, in build order. Each one answers "how do I know this control works?" and records what it proves. Do them in order: a later test assumes the earlier ones passed.

**How to use it.** Run the test described in the guide named in the second column. Change **Result** to `Passed` with the date, or to `Failed` with a note on what you saw. A failure is a finding: fix it, rerun, and keep the note. Do not delete failures: a history of what broke is part of the evidence.

**Status key:** `Passed <date>` as reported by you, `Not run`, `Not confirmed` (done, but the result was not seen), `Failed`.

## Guide 1: Machines and network
| ID | Guide | Expected | Why | Result |
|---|---|---|---|---|
| 1-1 | [1](01-host-and-vms.md) step 9 | Public site fails with internet unplugged | Untested controls are assumptions | Passed 2026-12-16 (`pypi.org` unreachable, `packages.lab.internal` reachable, after disconnecting the internet card) |
| 1-2 | [1](01-host-and-vms.md) | Both VMs restart cleanly | The lab must be restartable | Passed 2026-12-15 |
| 1-3 | [1](01-host-and-vms.md) | `01-installed` checkpoint exists | A way back | Passed 2026-12-15 |
| 1-4 | [1](01-host-and-vms.md) | SSH from your PC works | All later work depends on it | Passed 2026-12-15 |

## Guide 2: Domain
| ID | Guide | Expected | Why | Result |
|---|---|---|---|---|
| 2-1 | [2](02-domain.md) | `check-server.sh 2` all PASS | Catch a broken base early | Not run |
| 2-2 | [2](02-domain.md) | `Stage0 : ok` on the laptop | Policy delivery works | Shown 2026-12-15: the VS Code extension rule loaded on the server reached the laptop and took effect (5-5). The `Stage0` line itself was not checked |
| 2-3 | [2](02-domain.md) | `LAB\brock` signs in | Domain accounts work | Passed 2026-12-14 |
| 2-4 | [2](02-domain.md) | `LAB\rick` also signs in | Login is not the download right | Not run |
| 2-5 | [2](02-domain.md) | Clocks within a few minutes | Kerberos needs it | Not run |
| 2-6 | [2](02-domain.md) | Domain controller restarts by itself | No hidden manual step | Not run |

## Guide 3: Repository
| ID | Guide | Expected | Why | Result |
|---|---|---|---|---|
| 3-1 | [3](03-repository.md) | Three containers running; Nexus admin sign-in works | The base of everything | Passed 2026-12-15 |
| 3-2 | [3](03-repository.md) | Three repositories exist; `pypi-virtual` contains only `pypi-approved` | The structure of the promise | Passed 2026-12-15 (created; group membership not separately checked) |
| 3-3 | [3](03-repository.md) | `vetting` login returns `200` for the quarantine page | Whole chain works: login, Nexus, fake site | Passed 2026-12-15 |
| 3-4 | [3](03-repository.md) | Forwarded headers on; Base URL set with Force | Correct links and attribution | Attribution confirmed 2026-12-16 (6-11: the log shows the laptop's address, so forwarded headers work). The Base URL with Force was not checked separately |
| 3-5 | [3](03-repository.md) | After a server reboot, services and data return | Restart policy and storage work | Not run |
| 3-6 | [3](03-repository.md) | `check-server.sh 3` all PASS | One-command health check | Not run |

## Guide 4: Vetting (by hand)
| ID | Guide | Expected | Why | Result |
|---|---|---|---|---|
| 4-1 | [4](04-vetting.md) | `lab-good` goes request to published, with a signed receipt | The full path works once | Passed 2026-12-15 |
| 4-2 | [4](04-vetting.md) step 5 | The scanner reports `LAB-2026-0001` for `lab-vuln` | A scanner that never reports anything is untested | Passed 2026-12-15 |

## Guide 4b: The gate refuses
| ID | Where | Expected | Why | Result |
|---|---|---|---|---|
| 4b-A1 | [4b](04b-prove-the-gate.md) A | `lab-good` pass | Control case | Passed 2026-12-15 (by hand) |
| 4b-A2 | A | `lab-vuln==2.0.0` pass | Deny list is version-aware | Passed 2026-12-15 |
| 4b-A3 | A | `lab-vuln==1.0.0` reject | Deny list works | Passed 2026-12-15 |
| 4b-A4 | A | `lab-young` hold | Waiting period works | Passed 2026-12-15 |
| 4b-A5 | A | `lab-gpl` review | License rule works | Passed 2026-12-15 |
| 4b-A6 | A | `lab-suspicious` review | Startup-file check works | Passed 2026-12-15 |
| 4b-A7 | A | `uv`, `poetry`, `conda` denied | "pip only" is enforced at approval | Passed 2026-12-15 |
| 4b-A8 | A | `Lab_Vuln` denied | Renaming tricks do not work | Passed 2026-12-15 |
| 4b-B1 | B | Broken scanner gives hold | Fail closed | Passed 2026-12-15 |
| 4b-B2 | B | Missing evidence gives hold | No result is not a pass | Passed 2026-12-15 |
| 4b-B3 | B | Unknown package gives hold | Mistakes do not become approvals | Passed 2026-12-15 |
| 4b-C1 | C | Receipt signature verifies | Signing works | Passed 2026-12-15 (for `lab-good`) |
| 4b-C2 | C | One changed character fails verification | Tampering is visible | Passed 2026-12-15 |
| 4b-C3 | C | A different file fails the hash check | Receipt matches the real file | Passed 2026-12-15 |
| 4b-C4 | C | Overriding needs a recorded reason | Exceptions leave a trace | Passed 2026-12-15 |
| 4b-D1 | D | Second good package publishes | Repeatable | Passed 2026-12-15 |
| 4b-D2 | D | Republishing the same version is refused | Approved files cannot be swapped | Passed 2026-12-15 |
| 4b-D3 | D | Only approved files appear in `pypi-virtual` | The core promise | Passed 2026-12-15 |
| 4b-E1 to E6 | E | `brock` reads, `rick` refused, quarantine refused, anonymous refused, `vetting` cannot read, `brock` cannot upload | Who can reach what | Passed 2026-12-15 (after creating the `PyUsers` role and restarting Nexus; a non-member was needed for E2) |
| 4b-E7 | E | Repeated wrong passwords give `429` | Password guessing is slowed down | Passed 2026-12-15 (rate limiting re-enabled after Part E) |

Checkpoint after all pass: `04-gate-proven`.

## Guide 5: Python and VS Code
| ID | Expected | Why | Result |
|---|---|---|---|
| 5-1 | Approved Python runs | Users can work | Passed 2026-12-15 (by full path, then by name after the machine path was repaired) |
| 5-2 | Cannot edit the Python folder | Users cannot alter the interpreter | Passed 2026-12-15 (access denied for `brock`) |
| 5-3 | Venv works | Daily use survives the rules | Passed 2026-12-15 |
| 5-4 | The three named extensions install | Allowed set is usable | Passed 2026-12-15 |
| 5-5 | Any other extension is refused | The restriction is really on | Passed 2026-12-15 |
| 5-6 | Still refused after policy refresh and reboot | It comes from policy | Passed 2026-12-15 |
| 5-7 | Record whether a second Python can be installed | Honest gap until guide 11 | Recorded 2026-12-15: as standard user `brock`, the Python install manager ran without admin and installed a second Python in their profile; `py list` shows it. `python` by name still resolves to the approved 3.13 (machine path comes first), but `py` and a full path reach their own copy. Closed by application control (guide 11) and by cutting direct internet access |

## Guide 6: Laptop configuration
| ID | Expected | Why | Result |
|---|---|---|---|
| 6-1 | HTTPS to `packages.lab.internal` without warning | Certificate trust | Passed 2026-12-15 |
| 6-2 | `pip install lab-good` works | The promise from the user's side | Passed 2026-12-16 (first with credentials typed at pip's prompt, then from `_netrc` after quoting the password) |
| 6-3 | Unapproved packages "not found" | Quarantined things do not exist for users | Passed 2026-12-16 |
| 6-4 | `lab-vuln` installs 2.0.0 only | Only approved versions | Passed 2026-12-16 |
| 6-5 | `rick` refused | Group membership is the control | Passed 2026-12-16 (`403` for `rick`, shown with `curl.exe --ssl-no-revoke`; pip only says "No matching distribution") |
| 6-6 | Install outside a venv refused | Guardrail in force | Passed 2026-12-16 |
| 6-7 | Public PyPI fails | No way around | Passed 2026-12-16, but weak: with the whole lab internet cut it only repeats 1-1. Stronger version (internet on, only PyPI blocked) not done |
| 6-8 | Cannot edit `pip.ini` | Settings are protected | Passed 2026-12-16 |
| 6-9 | Works with the lab's internet off | No hidden dependency | Passed 2026-12-16 (as `brock`, with the laptop's internet card disconnected) |
| 6-10 | uv, conda, poetry blocked | "pip only" | Passed 2026-12-16 for the repository half (`uv`, `poetry` not offered); the run-blocking half waits for guide 11 |
| 6-11 | `request.log` names `brock` and the laptop's address | Attribution works | Passed 2026-12-16 (the log shows `brock` and the laptop's own address) |
| 6-12 | Password is not stored in plain text on the laptop | A leaked file is a leaked domain login | **Known gap 2026-12-15:** lab uses `_netrc` in plain text; replace with keyring (Windows Credential Manager) before the design is called finished |

## Guide 7: Inventory
| ID | Expected | Why | Result |
|---|---|---|---|
| 7-1 | Installs in venv and user folder appear (user folder needs the one-window override in [Gap 1](known-gaps.md), because `require-virtualenv` blocks it) | Both real places | Passed 2026-12-16: venv copy and a user-folder copy (installed with the one-window override) both appeared, each with the right user and path |
| 7-2 | Uninstall drops out | Current state | Passed 2026-12-16: after uninstalling, the user-folder rows left `who-has` and showed a `removed_at` time in `--history`; the venv copy stayed |
| 7-3 | Attributed to the right user | Feeds guide 8 | Partly passed 2026-12-16: two accounts (Administrator and the pyuser) each appeared under their own name with their own path. **Completed 2026-12-16 (evening):** two ordinary pyusers (`brock`, `alex`) each had `lab-vuln` 2.0.0 in their own venv and `inv who-has` listed them as separate rows. Lesson: a new user needs their own `_netrc`, and PowerShell blocks `Activate.ps1` until `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` |
| 7-4 | Banned installers flagged | Finds what the repository never saw | Passed 2026-12-16: a dummy `uv.exe` in the pyuser's Downloads folder showed in `inv flagged` as `unsupported installer`, and the row went when the file was deleted |
| 7-5 | Silent laptop shows as missing, not clean | Silence is not safety | Passed 2026-12-16: a computer enrolled but never reporting shows `UNKNOWN (never reported)`; the real laptop showed `STALE` after its scheduled task was disabled for longer than the threshold, and returned to `OK` when re-enabled |
| 7-6 | A token from one computer cannot report as another | No impersonation | Passed 2026-12-16: a report claiming `WIN11-01` with `TESTBOX`'s own token got `403`, the real laptop's `last_seen` did not change, and `TESTBOX` reporting as itself got `200` |
| 7-7 | Sending the same report twice is refused | No replay | Passed 2026-12-16: from a baseline report, the same time again `409`, five minutes earlier `409`, an hour ahead `400`, a fresh genuine report `200`; after `inv revoke` the next report got `403`. Also seen by accident: an empty token gives `401` |
| 7-8 | A user cannot read the token or change the sender | A user cannot silence or forge their own laptop | Passed 2026-12-16: as the standard pyuser (no Administrators group in `whoami /groups`) reading the token, listing the folder, appending to `collect.ps1` and creating a new file all gave access denied |
| 7-9 | Collector unit tests (46) pass on fixtures | Logic proven before the lab | Passed 2026-12-16 (on fixtures only, not on the lab) |
| 7-10 | A package installed outside a venv is flagged (`inv flagged` shows reason `package outside a venv (user-site)`) | Detects the guardrail being stepped around ([Gap 1](known-gaps.md)) | Passed 2026-12-16: `inv flagged` showed `package outside a venv (user-site)` for the pyuser, and also for Administrator, whose earlier forgotten `--user` install nobody had noticed |
| 7-11 | After removing it, the flag disappears | The flag follows reality | Passed 2026-12-16: after both uninstalls the flags disappeared and history kept all three rows |
| 7-12 | `inv pythons` lists LabPython and every venv's Python with versions equal to `--version` / `pyvenv.cfg` | Unseen or wrongly-read interpreters cannot be patched | Passed 2026-12-16: LabPython global row matched `--version`, venv rows matched `pyvenv.cfg`. First run also listed the Python install manager as a Python (its `python.exe` carries the manager's 25.x version); fixed with a `type` column (`interpreter` / `venv` / `manager`) and verified |
| 7-13 | Changing `approved_lines` in `python-policy.json` makes the 3.13 interpreters flagged; restoring clears them | The version policy drives the flags | Passed 2026-12-16 after the manager fix: only real interpreters were flagged when `approved_lines` was changed, and the flags cleared on restore |
| 7-14 | A test venv whose `pyvenv.cfg` says 3.10.11 is flagged end-of-life with the user's name | A user's own old Python is found (Gap 3) | Not run |

## Guide 8: Response
| ID | Expected | Why | Result |
|---|---|---|---|
| 8-1 | Recall: new installs fail, old install found and attributed | Why inventory exists | Passed 2026-12-16 (second attempt; the first was a false pass, see below). After deleting `lab-vuln` 2.0.0 from `pypi-approved`, the user's `pypi-virtual` page for it returned `404`, while `inv who-has lab-vuln --version 2.0.0` still named the holder; after re-publishing, the page returned `200`. The laptop-side pip failure was not separately reported. **First attempt:** recorded as passed on a vague "confirmed"; the version was in fact still listed (and re-publishing gave `409`). A recall is done when an independent check shows the package gone, not when the delete button was pressed |
| 8-2 | Three holders, one fixes: two escalate | Targeted reminders | Passed 2026-12-16 on the lab (reported by the tester): three-way fixture tests plus a real run with `brock` and `alex`; `brock` fixed it and only `alex` was chased, his notice addressed to his manager |
| 8-3 | Non-holder receives nothing | Avoid noise | Passed 2026-12-16 on the lab (reported by the tester): people told matched `inv who-has`; nobody else received a notice |
| 8-4 | Malicious skips the ladder | Speed for malware | Unit-tested (34 fixture tests); lab steps given 2026-12-16 but the result was not reported (not confirmed) |
| 8-5 | Simulated 72 hours triggers the next step | Demonstrable without waiting | Unit-tested (34 fixture tests); not yet run on the lab |

## Guide 9: Audit
| ID | Expected | Why | Result |
|---|---|---|---|
| 9-1 | One package traced end to end | What an auditor does | Not run |
| 9-2 | Rejects, holds and overrides are in the ledger | Not just approvals | Not run |
| 9-3 | Edited entry detected | Tamper evidence | Not run |
| 9-4 | Deleted entry detected | Removal is tampering too | Not run |
| 9-5 | Rewritten chain differs from the stored hash | Anchor outside the ledger | Not run |

## Guide 11: Packaged executables
| ID | Expected | Why | Result |
|---|---|---|---|
| 11-1 | Laptop-built executable blocked | Trust only the build machine | Not run |
| 11-2 | Build-machine executable runs for another user | Legitimate path works | Not run |
| 11-3 | Renamed file still found by hash | Rename does not hide it | Not run |
| 11-4 | Build needing `lab-young` fails | Build machine obeys the gate | Not run |
| 11-5 | Flagged package leads to affected executables | Recall reaches executables | Not run |

## The final test: one package, the whole story
Do this last. It uses every guide and shows the system working as one thing, which is what you will record in guide 10.

1. A user (`brock`) asks for a new package. It is not in the repository. *(guides 4, 6)*
2. Vet it, approve it, sign the receipt, publish it. *(4, 4b)*
3. `brock` installs it on the laptop, attributed to them. *(6)*
4. The inventory shows their copy. *(7)*
5. Declare it unsafe. Remove it from the approved repository. New installs fail; their copy remains. *(8)*
6. The system finds their copy, tells them, and escalates after the deadline. *(8)*
7. Every step above is in the ledger, and the ledger verifies. *(9)*

**Expected:** you can answer, from records alone, "who asked, who approved, on what evidence, who had it, when were they told, and has anything been altered?" That is the product.
