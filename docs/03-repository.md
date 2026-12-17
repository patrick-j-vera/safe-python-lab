# 3. Repository

**Status:** Run on the lab. Containers, Nexus, the three repositories, LDAP sign-in with Samba groups and the vetting login all work (3-1 to 3-3 passed). Attribution is confirmed; the Base URL setting, reboot survival (3-5) and `check-server.sh 3` (3-6) were not recorded as run.

**On the map:** pieces 3 (a fake public index), 4 (Quarantine) and 6 (Approved repository). Question: WHAT. Pain 1.

## Where this fits
```
1 VMs -> 2 Domain -> [3 Repository] -> 4 Vetting -> 5-6 Laptop -> 7-9 Follow-up
                      ^ you are here
```

## The goal in plain words
Run your own private version of the public package site. Laptops download only from it, and it contains only what you approved.

In software terms: your own **package registry**, with a staging area and a production area.

```
 lab-server
 +--------------------------------------------------------------------------+
 |                        Docker containers                                 |
 |                                                                          |
 |  [fake-pypi] --> [Nexus: pypi-quarantine] --(vetting, guide 4)--+        |
 |  pretend            staging, copies            checks           |        |
 |  public site        of upstream                                 v        |
 |                  [Nexus: pypi-virtual] <-- [Nexus: pypi-approved]        |
 |                        ^                        production               |
 |                        |                                                 |
 |                    [Caddy]  adds HTTPS                                   |
 +------------------------|-------------------------------------------------+
                          |
                    laptop: pip install
```

| Repository type | What it does | Like |
|---|---|---|
| Proxy | Fetches from upstream and caches | A read-through cache |
| Hosted | Holds only what you upload | Your release bucket |
| Group (virtual) | One address in front of others | A stable API endpoint |

**Why the group contains only approved:** if it also contained the proxy, anything unapproved would still be downloadable. Listing approved first does not prevent that.

| Option | Verdict |
|---|---|
| **Nexus Community** | Same concepts as the enterprise product. It has [usage limits and no Repository Firewall](https://www.sonatype.com/products/nexus-community-edition-download), so your vetting job does the gatekeeping |
| devpi, pypiserver | Much lighter, but teach different concepts |

## Before you start
- Guide 2 works, and both network cards are connected.
- SSH from your PC works (guide 1). You will paste a lot.

## Step 1: Install Docker
**Where:** `lab-server`.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo apt update
sudo apt install docker.io docker-compose-v2 unzip curl
sudo docker version
```
**Docker** runs each service in a **container**: its own files and settings, rebuilt from one description, so the lab is repeatable.

**You should see** a Client and a Server section. **If `apt` cannot resolve names,** check `dns forwarder` from guide 2 step 4.

## Step 2: Copy the lab files to the server
**Why:** step 3 runs a script from the zip. You need the **newest** download: Windows names repeats `name (1).zip`, so a plain name can be an old one.

**Server address and username.** On the server, `ip -4 route get 1.1.1.1` (use the address after `src`) and `whoami`.

> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
$zip = Get-ChildItem $env:USERPROFILE\Downloads\safe-python-lab*.zip | Sort-Object LastWriteTime | Select-Object -Last 1
$zip.Name
scp $zip.FullName "<your-username>@<server address>:safe-python-lab.zip"
```
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo apt install unzip
cd ~ && unzip -o safe-python-lab.zip && mkdir -p ~/lab
ls safe-python-lab/vetting safe-python-lab/scripts
```
**Check:** you see `make_fake_index.py` and `check-server.sh`. `-o` overwrites the old project files and leaves `~/lab` alone.

## Step 3: Build the pretend public site
**Why:** you need packages that misbehave on purpose, without real malware. A script writes harmless ones.

**Where:** `lab-server`. **You should see** `Built 6 wheels`.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
python3 ~/safe-python-lab/vetting/make_fake_index.py ~/lab/fake-pypi
ls ~/lab/fake-pypi/simple
```
| Package | What it will demonstrate |
|---|---|
| `lab-good` | Approval |
| `lab-vuln` 1.0.0 and 2.0.0 | A known flaw and its fix |
| `lab-young` | Too new |
| `lab-gpl` | License not allowed |
| `lab-suspicious` | Runs code at Python startup (it only sets a variable) |

It also writes `metadata.json` with pretend upload dates, because a fake site has no history.

## Step 4: Describe the services
**Where the files live:** everything goes in `lab` inside your home folder. `~` is short for that folder, such as `/home/labadmin`.
```
/home/labadmin/lab/        <- run every docker compose command from here
 |-- compose.yaml          (this step)
 |-- .env                  (this step)
 |-- Caddyfile             (step 5)
 |-- fake-pypi/            (created in step 3)
```
`compose.yaml` refers to the others as `./...`, meaning "next to me", so they must sit together. Do not use `/` or `/root`: those belong to the system, and you would need `sudo` to edit anything.

**Where:** `lab-server`. `cd ~/lab`, then `nano compose.yaml`:
```yaml
services:
  nexus:
    image: sonatype/nexus3:${NEXUS_VERSION}
    restart: unless-stopped
    environment:
      INSTALL4J_ADD_VM_PARAMS: "-Xms2703m -Xmx2703m -XX:MaxDirectMemorySize=2703m -Djava.util.prefs.userRoot=/nexus-data/javaprefs"
    ports: ["127.0.0.1:8081:8081"]
    volumes: ["nexus-data:/nexus-data"]
    extra_hosts: ["dc1.lab.internal:10.10.10.10"]
    networks: [front, upstream]
  fake-pypi:
    image: python:3.13-slim
    restart: unless-stopped
    command: python -m http.server 8080 --directory /srv
    volumes: ["./fake-pypi:/srv:ro"]
    networks: [upstream]
  caddy:
    image: caddy:2
    restart: unless-stopped
    ports: ["443:443"]
    volumes: ["./Caddyfile:/etc/caddy/Caddyfile:ro", "caddy-data:/data"]
    networks: [front]
volumes: {nexus-data: {}, caddy-data: {}}
networks: {front: {}, upstream: {internal: true}}
```
Also create `.env` in the same folder. Pinning a version means a rebuild gives the same thing.

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
echo "NEXUS_VERSION=3.99.2" > ~/lab/.env
ls -a ~/lab
```
3.99.2 was a current Docker Hub tag on 2026-12-14 and is not yet tested with this lab. Names starting with a dot are hidden from plain `ls`.

| Line | Meaning |
|---|---|
| `ports: 127.0.0.1:8081` | The unencrypted admin port answers only to the server itself |
| `volumes` | Data that survives when a container is replaced |
| `extra_hosts` | Lets the Nexus container find the domain controller by name |
| `upstream: internal` | A network with no route out: the stand-in for the company firewall |
| `restart` | Start again after a reboot |

Sonatype's [stated minimum](https://help.sonatype.com/en/nexus-repository-memory-overview.html) is an 8 GB host with a 2703 MB heap. This one shares a 10 GB VM, so watch memory with `free -h`.

**Avoid typing it.** YAML breaks on one wrong space. The same files are in `lab-files/`, so after step 2 you can copy them:

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
cp ~/safe-python-lab/lab-files/compose.yaml ~/safe-python-lab/lab-files/Caddyfile ~/lab/
cd ~/lab && sudo docker compose config -q      # silence means the file is valid
```
"mapping values are not allowed in this context" with a line number means indentation is wrong at or just above that line.

## Step 5: Set up HTTPS
**Why:** pip sends the user's password to the repository, so the connection must be encrypted.

**What is Caddy?** A small web server, used here as a **reverse proxy**: a receptionist that takes every request and passes it to Nexus. The **Caddyfile** is its settings file. It is a plain text file named `Caddyfile`, with a capital C and no extension.
```
 laptop --- HTTPS (encrypted), port 443 ---> [Caddy] --- HTTP, port 8081 ---> [Nexus]
                                              inside lab-server, on Docker's private network
```
| Line | Meaning |
|---|---|
| `packages.lab.internal {` | These rules apply to requests for this name |
| `tls internal` | Encrypt, using a certificate Caddy issues itself |
| `reverse_proxy nexus:8081` | Pass requests on to the service called `nexus` in `compose.yaml` |
| `}` | End of the rules |

| Option | Verdict |
|---|---|
| **Caddy** | Creates and renews certificates itself, with four lines of settings |
| nginx | Very common, but you make and configure the certificate yourself |
| HTTPS inside Nexus | No extra service, but fiddly Java certificate files |
| No HTTPS | Passwords cross the network readable. Not acceptable |

**Create the file before `docker compose up`.** If it is missing, Docker makes a folder with that name instead, and Caddy fails.

`nano ~/lab/Caddyfile`:
```
packages.lab.internal {
    tls internal
    reverse_proxy nexus:8081
}
```
**Caddy** is a small web server that sits in front of Nexus and handles HTTPS. `tls internal` makes it issue its own certificate; guide 6 teaches the laptop to trust it.

Give it a name in DNS:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo samba-tool dns add dc1 lab.internal packages A 10.10.10.10 -U administrator
host packages.lab.internal
```

**If `dns add` says "connection refused":** it talks to the running server, so check on the SERVER VM:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
systemctl is-active samba-ad-dc     # want: active (a misspelled name also says inactive)
getent hosts dc1                    # want: 10.10.10.10
```
If `dc1` shows another address, fix `/etc/hosts` (guide 2, step 2) and retry. In the logs, `sig[15] terminate` and `status=127` lines can appear each time Samba is stopped or restarted. On their own they are not a crash.

## Step 6: Start and sign in
**Before starting, check:**

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo bash ~/safe-python-lab/scripts/check-server.sh 3
```
Only the three "Service ... is running" lines should fail at this point.

**Where:** `lab-server`, in `~/lab`.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo docker compose up -d
sudo docker compose ps
sudo docker compose exec nexus cat /nexus-data/admin.password
```
`up -d` downloads and starts everything in the background. Allow a few minutes. The last command prints a one-time admin password.

**Opening the web page.** The server has no browser, and port 8081 is closed to the network. Use an **SSH tunnel**, which forwards a port on your PC to the server:

**Where:** YOUR PC.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
ssh -L 8081:127.0.0.1:8081 labadmin@<server address>
```
The server address can change after a restart; look it up again as in step 2. Leave that window open and browse to `http://localhost:8081`. Sign in as `admin`, set a new password, accept the license, and **disable anonymous access** when asked. Uploads and downloads are blocked until the license is accepted.

**If Nexus keeps restarting:** `sudo docker compose logs nexus`. Memory is the usual cause.

**Two prompts you may see after signing in.** Nexus sits behind Caddy, so:

| Prompt | Answer | Why |
|---|---|---|
| Accept reverse proxy (forwarded) headers | Yes, enable | Caddy passes on who really sent each request, so logs do not show only Caddy |
| Base URL | `https://packages.lab.internal` | The address users use. Nexus builds its links from it |

**Also turn on the Force option for the Base URL.** Without it, Nexus can build links from whatever host name a request claims to use. With it, links always use your address. Sonatype's record of [CVE-2026-136953](https://www.cve.org/CVERecord?id=CVE-2026-136953) says Force is needed to stop that. If a link fails while you use the SSH tunnel, this is why: your PC does not know `packages.lab.internal`. To undo it, clear the option under the Base URL capability.

Trusting those headers is safe here because port 8081 is not open to the network. Sonatype advises [keeping forwarded headers on behind a reverse proxy](https://help.sonatype.com/en/run-behind-a-reverse-proxy.html).

## Step 7: Create the three repositories
**Easiest:** run the script instead of pasting the commands below, since pasting can break the quotes (you may see `name:...: command not found`, or a `>` prompt: press Ctrl+C).

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
bash ~/safe-python-lab/scripts/create-repos.sh
```

**Allowing the fake site.** Newer Nexus refuses a proxy whose address is private ("proxy URL blocked: host resolves to private/local IP address(es)"). This protects against **SSRF**, where someone tricks a server into calling internal machines. The script keeps the protection on and allows only `fake-pypi`. A company proxying public PyPI needs no exception. The commands typed by hand below do not include this step.


**Where:** `lab-server`. A script is repeatable and reviewable; clicking is not. `read -s` asks for the password without showing or recording it.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
read -rsp "Nexus admin password: " NEXUS_PW; echo
API=http://127.0.0.1:8081/service/rest/v1/repositories/pypi
post() { curl -fsS -u "admin:$NEXUS_PW" -H 'Content-Type: application/json' -X POST "$API/$1" -d "$2"; }

post hosted '{"name":"pypi-approved","online":true,
 "storage":{"blobStoreName":"default","strictContentTypeValidation":true,"writePolicy":"allow_once"}}'

post proxy '{"name":"pypi-quarantine","online":true,
 "storage":{"blobStoreName":"default","strictContentTypeValidation":true},
 "proxy":{"remoteUrl":"http://fake-pypi:8080","contentMaxAge":1440,"metadataMaxAge":1440},
 "negativeCache":{"enabled":true,"timeToLive":1440},
 "httpClient":{"blocked":false,"autoBlock":true}}'

post group '{"name":"pypi-virtual","online":true,
 "storage":{"blobStoreName":"default","strictContentTypeValidation":true},
 "group":{"memberNames":["pypi-approved"]}}'
unset NEXUS_PW
```
`allow_once` means a published version cannot be silently replaced.

**You should see** no output, and three new repositories on the web page. An error means that one was not created; read the message.

## Step 8: Control who can read what
**Why:** without this anyone can download, and you cannot say who did.

**Do these in two sittings, because the order matters.**

| When | Do | Why then |
|---|---|---|
| **Now** | **Who has this role?** Nexus has no "members of this role" screen, because group membership lives in the domain and Nexus asks at sign-in. Look in three places:

| Question | Where |
|---|---|
| Who *should* have it (source of truth)? | **SERVER VM:** `sudo samba-tool group listmembers PyUsers` |
| What does Nexus see for one person? | **Security > Users** (source: LDAP), search the name, read the roles. Or **Security > LDAP > Verify user mapping** |
| Everyone at once | Loop over `sudo samba-tool user list` and ask `GET /service/rest/v1/security/users?userId=<name>&source=LDAP`, printing `externalRoles` |

Change membership in the domain (`samba-tool group addmembers` / `removemembers PyUsers <user>`), never in Nexus. Nexus caches group lists for about 5 minutes. Onboarding and offboarding are then a single action in one place.

**8e** (the vetting account), then the Nexus tests under "Check it worked" below | Guide 4 needs this account to publish |
| **After guide 4** | **8a to 8d** (domain sign-in), as Part E of [guide 4b](04b-prove-the-gate.md) | Testing who may download needs a published package, and guide 4 makes the first one |

You may do 8a to 8d now if you prefer; the tests for them are in 4b either way.

**How to read a permission name.** `nx-repository-view-pypi-pypi-approved-read` is:

| Piece | Meaning |
|---|---|
| `nx-repository-view` | Permission on the contents of a repository |
| `pypi` | The repository's format |
| `pypi-approved` | The repository's name (which is why `pypi` appears twice) |
| `read` | The action: `browse` lists, `read` downloads, `add` uploads new files, `edit` changes existing ones |

In the role screen, type the repository name (such as `pypi-approved`) in the privilege filter, then move across **exactly** the names listed. Leave out any containing `*` or `delete`.

**8a. A lookup account for Nexus.** Nexus needs to ask the domain about users. Give it its own account, never the Administrator's. **Where:** `lab-server`.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo samba-tool user create svc-nexus          # choose a password, save it
sudo samba-tool user setexpiry svc-nexus --noexpiry
```

**8b. Connect Nexus to the domain.** **Where:** the Nexus web page, settings (gear), **Security > LDAP > Create connection**. LDAP is the protocol for querying the user directory. Menu names vary by version.

| Field | Value |
|---|---|
| Protocol, host, port | `ldaps`, `dc1.lab.internal`, `636` |
| Search base | `DC=lab,DC=internal` |
| Authentication | Simple |
| Bind user | `CN=svc-nexus,CN=Users,DC=lab,DC=internal` |
| User relative DN | `CN=Users` |
| Object class, ID, name, email | `user`, `sAMAccountName`, `cn`, `mail` |
| Groups | Dynamic, member-of attribute `memberOf` |

**Allow the domain controller first (SSRF protection).** Nexus refuses to connect anywhere that resolves to a private address, and the domain controller is `10.10.10.10`. The message reads "Host resolves to private/local IP address(es)". The protection stays on; you allow one named host. `create-repos.sh` now does this for you. By hand:

> **RUN ON: SERVER VM** (`lab-server`). Linux terminal.
```bash
read -rsp "Nexus admin password: " NEXUS_PW; echo
curl -sS -o /dev/null -w '%{http_code}\n' -u "admin:$NEXUS_PW" -H 'Content-Type: application/json' \
  -X PUT http://127.0.0.1:8081/service/rest/v1/security/ssrf-protection \
  -d '{"enabled":true,"allowedIPs":[],"allowedDomains":["fake-pypi","dc1.lab.internal"]}'
```
Expect `200` or `204`. The list is **replaced**, not added to, so `fake-pypi` is repeated here or the fake package site would be blocked again. If `dc1.lab.internal` is still blocked, put `"allowedIPs":["10.10.10.10"]` instead.

**Trust the certificate.** Tick **Use the Nexus Repository truststore**, press **View certificate** (check the name says `dc1.lab.internal`) and **Add certificate to truststore**. Without this, Verify fails with "PKIX path building failed": the domain controller's certificate is self-made and Java refuses it until you trust it. Alternative: **Security > SSL Certificates > Add certificate > Load from server** with `dc1.lab.internal:636`. If Verify then says `52e`, the `svc-nexus` password in the wizard differs from the one in Samba: reset it with `sudo samba-tool user setpassword svc-nexus` and retype it in both places. `ldaps` is LDAP with encryption; Samba refuses passwords sent without it. Press **Verify** before saving.

**8c.** **Security > Realms:** move **LDAP Realm** from **Available** to **Active**, place it **below** *Local Authenticating Realm*, and press **Save**. A realm here is a source of accounts Nexus will accept; the Active list is asked in order.

| Why this way | |
|---|---|
| Local stays on top | `admin` and `vetting` still sign in if the domain controller is down |
| Only two realms may be listed | Some Nexus versions list a separate "Local Authorizing Realm". Yours may not, and that's fine |
| Skipping Save or leaving LDAP in Available | Every domain sign-in gets `401`, because Nexus never asks the domain |


**8d. Permission for the group.** **Security > Roles > Create role > External role mapping > LDAP**, choose `PyUsers`, and add these **2** privileges only:

| # | Privilege | Lets users |
|---|---|---|
| 1 | `nx-repository-view-pypi-pypi-virtual-browse` | List packages |
| 2 | `nx-repository-view-pypi-pypi-virtual-read` | Download them |

**One role, named exactly like the group.** Create a single role whose **ID is identical to the Samba group name** (case-sensitive). Nexus matches the ID, not the display name, so a lookalike role with a different ID (for example `NX-Py users` mirroring the same privileges) is never triggered and only adds confusion: delete it.

**Prove the role exists.** A domain user shows the group as an "external role" even when no permissions are attached. Without a Nexus role whose **ID is exactly the group name**, members sign in fine and get `403`. Check it, and create it directly if it is missing:

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
read -rsp "Nexus admin password: " PW; echo
curl -s -u "admin:$PW" http://127.0.0.1:8081/service/rest/v1/security/roles/PyUsers | python3 -m json.tool | grep -E '"id"|pypi-virtual'
# If that printed nothing, create the role (200 or 204 is success):
curl -sS -o /dev/null -w "%{http_code}\n" -u "admin:$PW" -H 'Content-Type: application/json' -X POST http://127.0.0.1:8081/service/rest/v1/security/roles \
  -d '{"id":"PyUsers","name":"PyUsers","description":"Domain group PyUsers: read approved packages only","privileges":["nx-repository-view-pypi-pypi-virtual-browse","nx-repository-view-pypi-pypi-virtual-read"],"roles":[]}'
unset PW
```
The first command should print the role `id` and both privileges. Group changes can take about 5 minutes to reach Nexus.

**8e. An account for the vetting job.** Nexus gives permissions to **roles**, and users get roles. So make the role first.

1. **Security > Roles > Create role > Nexus role**, ID and name `vetting-role`. Add these **6** privileges:

| # | Privilege | Lets the vetting job |
|---|---|---|
| 1 | `nx-repository-view-pypi-pypi-quarantine-browse` | List packages waiting to be checked |
| 2 | `nx-repository-view-pypi-pypi-quarantine-read` | Download them |
| 3 | `nx-repository-view-pypi-pypi-approved-browse` | List approved packages |
| 4 | `nx-repository-view-pypi-pypi-approved-read` | Download them |
| 5 | `nx-repository-view-pypi-pypi-approved-add` | Publish a new package |
| 6 | `nx-repository-view-pypi-pypi-approved-edit` | Update what is there, needed when uploading |

2. **Security > Users > Create local user** `vetting`: status Active, role `vetting-role`. Use a password with no spaces and save it in your password manager.

This is **least privilege**: a stolen user password cannot publish anything.

## Check it worked
Without a published package there is nothing to download, so the tests of who may read what wait for [guide 4b, Part E](04b-prove-the-gate.md). What you can prove now:

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo docker compose -f ~/lab/compose.yaml ps                          # nexus, caddy and fake-pypi: running
curl -n -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8081/repository/pypi-quarantine/simple/lab-good/   # 200: the vetting login reaches the fake site through Nexus
```
| Test | Why |
|---|---|
| All three containers running | The base of everything |
| `200` above | Proves the whole chain: your login, then Nexus, then the fake public site. A `404` with no request in the `fake-pypi` log means Nexus cannot reach it (see troubleshooting) |
| Reboot the server, wait a few minutes, rerun both | Proves the `restart: unless-stopped` setting works and Nexus keeps its data. A lab that works only until the first reboot isn't one you can rebuild from |

Checkpoint (YOUR PC, both VMs shut down with `Stop-VM win11-analyst,lab-server -Force`): `Checkpoint-VM -Name win11-analyst,lab-server -SnapshotName "03-repository"`.
