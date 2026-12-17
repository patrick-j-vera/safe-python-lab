# 0. Concepts

Read [the map](00-start-here.md) first. Then skim this, and come back when a guide uses a word you don't know.

## The problem in one picture
```
public index (anyone can publish)  ->  pip  ->  your laptop, running as you
```
`pip install` downloads code and you then run it. It can do anything you can do: read your files, use your network drives, send data out. The lab answers three problems around that path (what is safe, who has what, and how to stop shortcuts) with four questions: **who** is asking, **what** may they get, **how** do we stop shortcuts, and **where** did it end up. The [README](../README.md#the-approach-four-questions) has the table; the [map](00-start-here.md) shows which guide builds which.

## Python packaging

| Word | What it is | Why you care |
|---|---|---|
| Package | Reusable code someone published | The thing being controlled |
| Wheel (`.whl`) | A ready-built package. It is a zip file, and installing it mostly copies files | The only format this lab accepts |
| Source distribution (sdist) | Unbuilt source | Installing it can run the author's build code, so it is refused |
| Index | The server pip downloads from. The public one is PyPI | Controlling it controls what arrives |
| Dependency | A package your package needs | You ask for one and may receive twenty. All twenty need checking |
| Lockfile with hashes | Exact versions plus a fingerprint of each file | A changed file fails to install |
| Virtual environment (venv) | A folder holding one project's packages | Separates projects. **It is not a security barrier** |

"No sdists" removes build-time code execution. It does **not** make a wheel safe: its code still runs when imported.

## Repositories

| Type | What it does | Lab name |
|---|---|---|
| Proxy | Fetches from an upstream index and keeps a copy | `pypi-quarantine` |
| Hosted | Holds only what you upload | `pypi-approved` |
| Group (virtual) | One address in front of one or more repositories | `pypi-virtual` |

## Identity and management

- **Domain:** a shared directory of users and computers. It is how the organization knows that `brock` is a person with a manager.
- **Domain controller (DC):** the server that runs the domain.
- **Group Policy (GPO):** settings the domain pushes to computers, so nobody configures laptops by hand.
- **Organizational unit (OU):** a folder in the directory. Policies are attached to it.
- **DNS:** turns names into addresses. Windows uses it to *find* the domain controller, which is why DNS mistakes break domain joins.
- **Certificate:** proves a server is who it says it is and encrypts the connection.

## Infrastructure

- **Hypervisor:** software that runs virtual machines. Here, Hyper-V.
- **Virtual machine (VM):** a simulated computer with its own operating system.
- **Container:** an isolated process that shares the host's Linux kernel. Lighter than a VM, weaker isolation.
- **Checkpoint:** a saved VM state you can return to. Not a backup.

## Security words

- **Advisory:** a published record that a version has a flaw.
- **CVE:** the public ID of a particular flaw.
- **CVSS:** a 0 to 10 severity score. Not every advisory has one.
- **Zero-day:** a flaw being exploited before a fix is available.
- **Malicious vs vulnerable:** built to harm, versus honestly written with a flaw. They need different responses.
- **Application control:** an allow list of programs that may run.
- **Tamper-evident vs tamper-proof:** you can detect a change, versus nobody can make one. This lab only claims the first.

## IT ideas in software terms
The comparisons are approximate. They are for building intuition.

| IT term | Think of it as | Where the comparison breaks |
|---|---|---|
| Virtual machine | A container that brings its whole operating system | Heavier, with its own kernel |
| Virtual switch | A Docker network | You assign addresses yourself here |
| IP address | The host part of a URL | Belongs to a network card, not to an app |
| Port | The port your dev server binds to (`EADDRINUSE`) | Well-known services have expected numbers |
| DNS | A lookup table from name to address (service discovery) | Cached at many levels |
| Service (daemon) | A long-running background process | |
| `systemctl` | A process manager, like `pm2` or `docker compose` | Manages the whole machine |
| Socket activation | Lazy start: the first request launches the process | |
| `/etc/...` files | Config files for the machine | |
| `/etc/hosts` | A hard-coded override, like a stub in a test | |
| `sudo` | Run with admin rights | |
| Domain | One shared tenant for users and computers | Includes the machines, not only logins |
| Domain controller | Identity provider, config server and DNS in one | |
| LDAP | A queryable database of users and computers | Tree-shaped, not tables |
| Kerberos ticket | A signed, expiring session token | Encrypted and issued per service |
| Group Policy | Central config that machines pull and apply | Refreshes on a timer, not instantly |
| Provisioning the domain | Creating the database and running the seed script | Not safely repeatable |

### Stop, disable and mask
| Command | In software terms |
|---|---|
| `stop` | Kill the running process |
| `disable` | Remove it from startup |
| `mask` | Block it from being started by anything |

## Certificates, trust and revocation
You met this when `curl.exe` failed with `CRYPT_E_NO_REVOCATION_CHECK` while pip worked. Three separate questions get asked when a laptop connects to `https://packages.lab.internal`. Mixing them up causes most certificate confusion.

| Question | Name | Software analogy | Who answers it |
|---|---|---|---|
| Is this really the server I asked for? | **Identity** | Does the name on the certificate match the address, like checking a hostname | The certificate's name field |
| Do I trust whoever vouched for it? | **Trust chain** | A signed commit: do I trust the signer's key | The **root certificate** you imported (guide 6, step 3) |
| Has the vouching been cancelled since? | **Revocation** | A leaked API key that was rotated: the old key still "looks valid" until someone checks the revoked list | A **CRL** or **OCSP** service run by the authority |

**Why revocation exists:** a certificate is valid until its end date. If its private key leaks on day 10 of 90, nothing in the certificate says so. Revocation is the "recall notice": the authority publishes a list (a **CRL**, certificate revocation list) or answers live questions (**OCSP**, a status lookup for one certificate). A client that checks is protected from a stolen certificate.

**Why it failed here:** Caddy created a small private authority for the lab. It issues certificates but publishes **no** CRL and runs **no** OCSP service. Windows's own curl (`curl.exe`, built on the Windows security library, Schannel) checks revocation by default and treats "I could not check" as an error: `CRYPT_E_NO_REVOCATION_CHECK`. Trust was fine (the chain was accepted); only the "has it been cancelled?" lookup had nobody to ask. This is called a **hard fail**: no answer means stop.

| Approach | What it means | Where it is used |
|---|---|---|
| Hard fail | Cannot check, so refuse | Windows's curl by default; strict environments |
| Soft fail | Cannot check, so carry on | Many browsers and libraries, because revocation servers go down |
| No check | Never ask | Many Python and OpenSSL-based tools by default |

I did not verify exactly how pip's own library treats revocation. What was observed is that pip connected without complaint while `curl.exe` did not.

**What to do, by setting:**
- **Lab:** for `curl.exe` only, add `--ssl-no-revoke`. It skips just the revocation lookup, and the trust chain is still verified. Never put it in a script meant to last.
- **A company:** run an internal authority that **publishes** revocation information (a CRL address or OCSP responder in each certificate), and keep checking on. Then nothing is skipped.
- **Another defence, often better:** make certificates **short-lived**. A stolen certificate that expires in hours matters far less than a revoked-but-unchecked one that lives for years. Caddy's lab certificates are short-lived by default and renew themselves, which is part of why skipping revocation here is a smaller risk. Check your own version's lifetime before relying on this.

**Alternatives to skipping the check in the lab:**

| Option | Verdict |
|---|---|
| `--ssl-no-revoke` for `curl.exe` only | Best for the lab: one tool, one skipped lookup, the chain is still checked |
| Turn off revocation checking for the whole machine in Windows | Wrong: it weakens every program, not just one test |
| `--insecure` / `-k` / `--trusted-host` | Never: these turn off the **trust** check, so they accept an impostor |
| Run a CRL or OCSP service for the lab authority | Right for a company, and a good later exercise; overkill for the first run |
