# Troubleshooting: what has actually gone wrong

Find your symptom. Each entry is something hit while building this lab. For what a number or message means (`401`, `403`, `127`, `HOLD`, `52e`), see [error codes](error-codes.md). For certificates and revocation, see [concepts](00-concepts.md#certificates-trust-and-revocation).

## Run the health check first
It only looks, and changes nothing. Copy it to the server (guide 3 step 2), then:

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo bash ~/safe-python-lab/scripts/check-server.sh 2    # domain only
sudo bash ~/safe-python-lab/scripts/check-server.sh 3    # domain and repository
```
Fix the **first** `FAIL` and run it again. Later failures often come from the first.

## Logging in and passwords
| Symptom | Cause | Fix |
|---|---|---|
| Numeric password rejected in a VM | The number pad may not register | Use the top row of the keyboard |
| Forgot the Ubuntu password | | Guide 1, "Forgot the Ubuntu password". **Help** appears inside the installer, after "Try or Install" |
| Not sure which password is asked | Two prompts look alike | `[sudo] password for NAME` is Ubuntu; `Password for [LAB\administrator]` is the domain |
| `LAB/administrator` not found | `samba-tool user` wants the bare name | `administrator` |
| `whoami` differs from `labadmin` | `labadmin` is only an example | Use your own name |

## Copying files and SSH
| Symptom | Cause | Fix |
|---|---|---|
| Which address do I use? | Docker adds similar `172.` addresses | Server: `ip -4 route get 1.1.1.1`, use the one after `src` |
| Password rejected by `scp` | Wrong username or password | It is the **Ubuntu** login |
| "Connection closed" | Likely a temporary block after failed tries | Server: `sudo systemctl restart ssh` |
| A script is "not found" after copying the zip | An older download with the plain name was sent | Send the newest copy (guide 3 step 2) |
| `.env` seems missing | Names starting with a dot are hidden | `ls -a` |

## Domain and policy
| Symptom | Cause | Fix |
|---|---|---|
| `krb5.conf`: no such file | `ect` typed for `etc` | Press Tab to complete paths |
| "GPO does not exist" | The ID was mistyped or lost its braces | Guide 2 step 8, let the server fill in the ID |
| `gpupdate` on YOUR PC shows nothing new | Your PC is not in the lab domain | Run it on the **LAPTOP VM** |
| `gpresult` "Access denied" | Window not elevated | Run as administrator, enter `LAB\Administrator` |
| "Path does not exist" | Policy has not arrived | Guide 2, "If policies do not apply" |

## Samba and DNS
| Symptom | Cause | Fix |
|---|---|---|
| `dns add` "connection refused" | `dc1` likely points at the wrong address | `getent hosts dc1` must show `10.10.10.10` |
| `is-active` says `inactive` | Stopped, **or the name is misspelled** | It is `samba-ad-dc` |
| `sig[15] terminate`, `status=127` in the log | Appears when Samba is stopped or restarted | Not a crash by itself. Look for a later `Started` |
| `testparam` not found | Spelling | `testparm` |
| `status` rejects `-1` | It is a lowercase letter L | `-l` |

## Repository
| Symptom | Cause | Fix |
|---|---|---|
| `yaml:` or "not allowed" from Docker | Indentation or a typo | Copy `lab-files/compose.yaml` |
| `no configuration file provided` | Wrong folder | `cd ~/lab` |
| `No module named http:server` | Colon typed for a dot | `http.server` |
| "Failed to resolve host: fake-pypi" | That container is not running | `docker compose ps -a`, then its logs |
| "host resolves to private/local IP" | Nexus SSRF protection blocks private addresses | Allow only that host. See guide 3, step 8b ("Allow the domain controller"). The allow list is replaced, not added to, each time it is set, so always list every host: `fake-pypi` and `dc1.lab.internal` |

## Inventory and response
| Symptom | Cause and fix |
|---|---|
| `inv who-has` is empty after an install | The sender runs every 15 minutes. Wait for the next scan, or run the scheduled task `LabInventory` by hand (guide 7, step 6). If it stays empty, check `inv stale` for the computer |
| A new user's `pip install` asks for a password again | Each user needs their **own** `_netrc` (guide 6). The file lives in the user's profile, so it is not shared |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | PowerShell's execution policy. As that user: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`, or skip activation and call `.venv\Scripts\python.exe` directly |
| `inv pythons` lists a `python.exe` with a version like `25.x` | That is the Python install manager, recorded as its own `manager` type and not judged against the version policy. If it shows as `interpreter`, the server has an old `collector.py` |
| The recall test passed but the package is still downloadable | A delete that did not take. Check with an independent request: the user's `pypi-virtual` page must return `404`. Re-publishing the same version later gives `409` (guide 8, 8-1) |
| A notice's acknowledgement code is refused | Copy it exactly from that person's notice file. Codes are plain hex and single-use per person and case |
| `respond.py` says a holder is `open` after they fixed it | The next scan has not run yet, or the venv copy remains. `inv who-has <package>` shows what the scan sees. A claim never closes a case |
| Copied the new zip but the server still behaves as before | Re-copy the whole `safe-python-lab` folder to the server and unzip with overwrite (`unzip -o`), then copy `collector.py` into `~/lab/inventory/` and restart the collector (guide 8, step 1) |

## When asking for help
Send the exact command, the exact message and which machine you were on. Never send a password.

## Shutting down a VM
| Symptom | Cause and fix |
|---|---|
| `Stop-VM` says the machine is locked | A VM is at its lock screen. Add `-Force`, which still shuts Windows down but does not keep unsaved work. Do not use `-TurnOff` for this; it is like pulling the plug |

## Signing in to the laptop VM window
| Symptom | Cause and fix |
|---|---|
| "To sign in remotely, you need the right to sign in through Remote Desktop Services" | The VM window is in Enhanced session mode, which signs in the same way Remote Desktop does, and `LAB\brock` lacks that right. In the VM window choose **View** and untick **Enhanced session**, then sign in. You lose clipboard sharing in this mode |

## Vetting tools
| Symptom | Cause and fix |
|---|---|
| `Failed to build installable wheels ... (pygit2, yara-python)` | The tools environment uses Python 3.14. Rebuild it with 3.13 as in guide 4, "Before you start" |

## Nexus cannot reach the fake site
| Symptom | Cause and fix |
|---|---|
| `404` from `pypi-quarantine`, no requests in the `fake-pypi` log, or `curl` from the `nexus` container fails to connect | Test one hop at a time. `sudo docker compose ps -a` should show `fake-pypi` running. Compare your `compose.yaml` with `~/safe-python-lab/lab-files/compose.yaml`, then `sudo docker compose up -d --force-recreate` and invalidate the repository's cache |

## OSV-Scanner offline database
| Symptom | Cause and fix |
|---|---|
| `could not load db for PyPI ecosystem ... no offline version of the OSV database is available` | The file must be at `/opt/osv/osv-scalibr/PyPI/all.zip`, and `export OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/opt/osv` must be set in this session. A scan with this error checked nothing |

## Nexus answers 429 during the access tests
| Symptom | Cause and fix |
|---|---|
| `429` (Too Many Requests) instead of `401` or `403` | Nexus slows down sign-in after repeated failed attempts (default: after 3 in a row, with a growing delay). Stop retrying and wait a minute or more. Find the real cause of the earlier failures first (LDAP realm not active, wrong password: see guide 3, step 8c). Do not turn the protection off. A `429` is not a result for tests E1 to E6: repeat the test once the wait is over |

## Vetting runs
| Symptom | Cause and fix |
|---|---|
| Scanner "did not complete (exit 127)" | `osv-scanner` not found: `source ~/vet/bin/activate` and `export OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/opt/osv` in every new terminal |
| "cannot access parent directories" / `getcwd` error, outcome HOLD | You deleted the folder you were standing in. `cd ~` first, then delete and rebuild the work folder |
| Domain user in the right group gets `403` | The group shows as an "external role" but no Nexus role with that exact ID carries privileges. Check or create it (guide 3, step 8d) |
| LDAP "Verify connection" says "Host resolves to private/local IP" | SSRF protection. Allow `dc1.lab.internal` (guide 3, step 8b) |
| LDAP error `52e` | Wrong bind password for `svc-nexus`. Reset it in Samba and retype it in the wizard |
| `docker compose exec nexus bash` says "bash not found" | The Nexus container has no bash. Use `sh`, or run checks from the host. Add `-T` when scripting `exec` |
| Sign-in shows `PyUsers` on a user but downloads give `403` | See guide 3, step 8d, "Prove the role exists" |
| Two codes printed for one test (`400` then `0`) | A pasted command was split across lines. Paste each test as one line |
| Everyone gets `404` or wrong codes right after you deleted or edited a role, though the role and `admin` access look right | Nexus keeps a cache of who may do what. Restart it: `cd ~/lab && sudo docker compose restart nexus`, wait 1-2 minutes, retest. Repositories and roles live on the data volume and survive the restart |
