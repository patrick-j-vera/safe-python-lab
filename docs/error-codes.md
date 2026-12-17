# Error codes and messages: what they mean

When something fails, the number or message is usually the whole diagnosis. This page lists every code you will meet in this guide set, what it means, and the usual fix. Keep it open while you test. More detailed symptoms live in [troubleshooting](troubleshooting.md).

## Web (HTTP) codes from Nexus
A web request gets a three-digit answer. The first digit tells you whose problem it is: **2** worked, **4** the request or sign-in was wrong, **5** the server broke.

| Code | Plain meaning | Seen when | Usual fix |
|---|---|---|---|
| `200` | OK | A permitted user reads a package | Expected for tests E1, D3 and `curl -n` |
| `201` / `204` | Created, or done with nothing to return | Creating a role, setting the allow list | Expected |
| `400` | The server could not understand the request | A repeated publish ("already exists", test D2, expected). A mistyped or split command | Retype the command as one line. For D2 it is the pass |
| `401` | **Not signed in:** no or wrong password, or Nexus cannot ask the domain | Wrong password. LDAP realm not Active. LDAP connection not set up | Check the password, then Security > Realms and Security > LDAP > Verify. E4 expects `401` (nobody signed in) |
| `403` | **Signed in, not allowed** | A domain user without the right role. A normal user trying to publish or read the quarantine | Expected in E2, E3, E5, E6. If a *member* gets it: the role is missing or has no privileges (guide 3, step 8d), or restart Nexus to clear its cache |
| `404` | Not found, or not visible to you | A package that was never approved (expected in D3). A proxy that cannot reach `fake-pypi`. Stale permissions after editing a role | Check the name and the repository. Compare with `admin`: if `admin` also gets `404` it is the content, if `admin` gets `200` it is permissions: restart Nexus |
| `429` | Too many tries, wait | Repeated wrong logins | Wait a minute and retest once. Not a test result. Turn rate limiting back on after testing |
| `0` or `000` | curl got **no answer at all** | The server or container is down. Wrong address or port. A pasted command split across lines | Check `sudo docker compose ps -a`. Retype the command as one line |
| `5xx` | The server broke | Nexus still starting or out of memory | Wait 2 minutes, then `sudo docker compose logs nexus` |

## Exit codes from commands on the Linux servers
A command finishes with a number: `0` means success, anything else means something went wrong. See it with `echo $?` right after the command.

| Code | Meaning | Seen when | Usual fix |
|---|---|---|---|
| `0` | Success | Everything | |
| `1` | Failed or "denied" | `denylist.py`: a banned package (expected in test A7/A8) | If unexpected, read the message above it |
| `2` | Nothing was checked | `denylist.py` received no packages | Check the `requirements.txt` list is not empty |
| `126` / `127` | **Command not found** or not allowed to run | `osv-scanner` or `uv` not on the path in a new terminal | `source ~/vet/bin/activate` then `export OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/opt/osv` |
| `123` | A wrapper such as `xargs` reporting a failure inside | Why the scripts avoid `xargs` | Use the scripts as written |
| `255` | `ssh` or `ssh-keygen` could not do it | Missing file for `-f`, wrong path (a missing leading `/`), no network | Fix the path. Use `~/` not a typed folder |

## Vetting outcomes and their exit codes
`evaluate.py` and `vet-request.sh` judge each package. The outcome is the strongest finding, and the order is **reject > hold > review > pass**.

| Outcome | Exit code | Meaning | What you do |
|---|---|---|---|
| **PASS** | `0` | Every check came back clean | Sign a receipt and publish |
| **REVIEW** | `10` | A human must look (a licence outside the allowed list, a behavior warning) | Read the flagged rows. Approve only with a written reason |
| **HOLD** | `11` | A check could not run, or the package is too new | Fix the cause (below), rebuild the evidence. **An error is never a pass** |
| **REJECT** | `12` | A known flaw, or a banned package | Do not publish |

**Why HOLD appears:** read the `ERROR` or `FLAG` rows. Common ones: `scanner did not complete (exit 127)` (tools not active), `mkdir /nonexistent: permission denied` (the test setting from Part B is still set), `no offline version of the OSV database` (wrong database folder), `N days old, minimum 14` (too new), `no usable result` (GuardDog failed).

**`make_receipt.py` refusals:** `The checks suggest 'hold' but you chose 'pass'` means you need `--override "who approved and why"`. That is deliberate: an exception must leave a record. If you did not mean to override, fix the cause of the HOLD instead.

## Signature checks (`ssh-keygen`)
| Message | Meaning |
|---|---|
| `Good "receipt" signature for vetting` | Signature is valid. Expected in C1 |
| `Could not verify signature` (non-zero exit) | The receipt was changed, or the wrong key. Expected in C2. Only counts as a pass if C1 printed `Good` just before |
| `Unable to open allowed keys file` | The file `~/vetting_allowed_signers` is missing or its path is mistyped |
| `True pass` / `False pass` | Does the receipt describe this file? `False` means it is for a different file (expected in C3) |

## Messages from the Nexus LDAP connection
| Message | Meaning | Fix |
|---|---|---|
| `Host resolves to private/local IP address(es)` | SSRF protection: Nexus refuses private addresses | Allow `dc1.lab.internal` (guide 3, step 8b) |
| `PKIX path building failed` | Nexus does not trust the domain controller's certificate | Add it to the Nexus truststore (guide 3, step 8b) |
| `error code 49 ... data 52e` | **Wrong bind password** for `svc-nexus` | `sudo samba-tool user setpassword svc-nexus`, then retype it in the wizard |
| `Failed to connect to LDAP Server` | Wrong name or port, or the server is down | run `ss -tlnp` on the server and look for port `636`, and check the name |
| Domain user shows `PyUsers` but gets `403` | Group known, role with that exact ID missing | Guide 3, step 8d "Prove the role exists" |

## Inventory reports (guide 7)
The collector answers each laptop report with a web code. Most are tests passing: the refusal is the control working.

| Code | What the collector said | Meaning | Usual fix |
|---|---|---|---|
| `200` | (accepted) | The report was stored | Expected |
| `400` | `sent_at is in the future` | The laptop's clock is more than a few minutes ahead of the server's | Fix the laptop's time. Expected in test 7-7 |
| `400` | `body is not JSON` / `items must be a list...` / `location must be one of...` | The report was malformed, or an old sender is talking to a newer server | Copy the newest `collect.ps1` and `collector.py` (guides 7 and 8 are deployed together) |
| `401` | `unknown or missing token` | The laptop sent no token, or one the server has never issued | Re-enrol the computer (guide 7, step 6: `inv enroll`). An empty token also gives this |
| `403` | `this token belongs to a different computer` | A token was used to report as another computer | Expected in test 7-6 (impersonation refused) |
| `403` | `this computer has been revoked` | `inv revoke` retired this computer's token | Enrol it again, with a new token |
| `409` | `not newer than the last report` | A replayed or backdated report, or the laptop's clock went backwards | Expected in test 7-7. If a real laptop gets it, check its clock |

## Response tool messages (guide 8)
| Message | Meaning | Fix |
|---|---|---|
| `a vulnerable case needs --safe-version` | The notice must say what to install instead | Add `--safe-version`, or use `--class notice` if there is no fix |
| `Refused: only <person>'s manager (...) can sign an exception` | `--signed-by` is not that person's manager in `people.toml` | Fix `people.toml` if it is wrong. If it is right, the manager must sign |
| `--until must be in the future` | The exception would already be over | Pick a later end date |
| `That code does not match a notice sent to this person for this case` | An acknowledgement code was mistyped, or belongs to another person or case | Copy it from the person's own notice file |
| `That person is not a holder in this case` | Nobody told that person | Check `respond.py show` for who is listed |
| `None understood: the log format differs` | `check-log` could not read the Nexus request log | Send the first three lines of the log (no passwords are in them) so the pattern can be fixed |

## Docker and the lab servers
| Message | Meaning | Fix |
|---|---|---|
| `Failed to resolve host: fake-pypi` | That container is not running | `docker compose ps -a`, then its logs |
| `executable file not found in $PATH` (`bash`) | The Nexus container has no `bash` | Use `sh`, or run the check from the host |
| `Stop-VM`: machine is locked | A VM is at its lock screen | Add `-Force` |
| `getcwd: cannot access parent directories` | You deleted the folder you were standing in | `cd ~` first |
| `Connection refused` / `timed out` (ssh) | Server off, wrong address, or its address changed after a restart | `ip -4 route get 1.1.1.1` on the server and use the `src` address |

## Windows laptop messages
| Message | Meaning | Fix |
|---|---|---|
| "The term 'py ...' is not recognized as the name of a cmdlet" | The Python install manager is not installed, not on the path in this window, or the command was typed inside quote marks | Run `Get-Command py`. Install the manager, reopen PowerShell as administrator, and type the command without quotes |
| "This User Installer is not meant to be run as an Administrator" | You downloaded the VS Code **user** installer | Answer No. Download the **System Installer** (`VSCodeSetup-x64-...exe`, not `VSCodeUserSetup`) |
| "A positional parameter cannot be found that accepts argument '--version'" | Two PowerShell commands ended up on one line, so the second was handed to the first | Run each command on its own line. To run a program from a path in quotes, start with `&` |
| Access denied writing `C:\_netrc` (or any file at the top of `C:\`) | The profile folder variable was empty, so the path became the drive root, where standard users cannot write | Use `Join-Path $HOME "_netrc"` and print the path first |
| A file shows `nlogin` or `npassword` inside one line | A backtick-n (new line) lost its backtick when pasted, so a plain `n` was written | Write lines as a list of strings (`-Value @("line1","line2")`) and check the count |
| `NetrcParseError: bad toplevel token` | The `_netrc` file has an extra word: usually a space or `#` in the password | Write the password inside double quotes (guide 6, step 4), and check each line has two words |
| pip asks `User for packages.lab.internal` | The server answered `401` and pip found no usable login | Fix the `_netrc` file. The prompt itself proves the connection and certificate work |
| pip says "No matching distribution found" for a package that exists | pip hides the real reason. It prints this for `403` (not allowed), `404` (not visible) and a missing package alike | Run `pip install -v` and find the `403`/`404` line, or read `request.log` on the server |
| `curl.exe` prints `000`, or `(35) ... CRYPT_E_NO_REVOCATION_CHECK` | Windows curl cannot check whether the lab certificate was revoked, because the lab's own authority publishes no revocation list. Trust itself is fine | Test with `curl.exe --ssl-no-revoke` (lab diagnostic only). pip is unaffected. A company authority publishes revocation info. Explained in [concepts](00-concepts.md#certificates-trust-and-revocation) |

## When none of these fit
Send the **exact command**, the **exact message**, and **which machine** (YOUR PC, LAPTOP VM or SERVER VM). Never send a password.
