# 2. Domain (Stage 0)

**Status:** Run on the lab. The domain works, the laptop is joined and domain accounts sign in (2-3), and policy delivery to the laptop is proven by the VS Code rule in guide 5 (5-5). Tests 2-1, 2-4 to 2-6 and the literal `Stage0 : ok` line were not recorded as run.

**On the map:** pieces 1 (Identity and groups) and 2 (Policy delivery). Question: WHO. Pain 1 and 3.

## Where this fits
```
1 VMs -> [2 Domain] -> 3 Repository -> 4 Vetting -> 5-6 Laptop -> 7-9 Follow-up
          ^ you are here
```

## The picture
```
 win11-analyst                              lab-server (dc1)
 +----------------+    "where is it?"  53   +-----------------------------+
 | joins the      | ----------------------> | Samba domain controller     |
 | domain         |    "sign me in"    88   |   DNS       phone book      |
 |                | ----------------------> |   Kerberos  sign-in tickets |
 |                |    "my groups?"   389   |   LDAP      list of users,  |
 |                | ----------------------> |             groups, laptops |
 |                |    "my settings?" 445   |   SMB       policy files    |
 |                | <---------------------- |                             |
 +----------------+                         +-----------------------------+
```
In software terms this is a **single sign-on service that also pushes config files to computers**.

## What you are building, and why
A **domain controller** on `lab-server`, a few fictional people, and a Windows laptop that joins the domain and receives a setting from it.

The project promises two things that both need a domain:

| Promise | What the domain provides |
|---|---|
| "We know who downloaded it" | Each person signs in with their own name |
| "Laptops are configured the same way" | Group Policy pushes settings without anyone visiting the laptop |

Without this, a download is only an IP address and every laptop is set up by hand.

**Samba** is free software that does the job of Microsoft Active Directory. It bundles four services into one:

| Service | Plain meaning | Port |
|---|---|---|
| DNS | Phone book: names to addresses | 53 |
| Kerberos | Sign-in: issues time-limited tickets | 88 |
| LDAP | The directory of users and computers | 389, 636 |
| SMB | File sharing: delivers policy files to laptops | 445 |

A **port** is a numbered door on a machine. Only one program can normally listen on a given door at a given address. That fact explains most of step 3.

| Option | Verdict |
|---|---|
| **Samba AD, installed directly** | Free, no extra VM |
| Windows Server evaluation | More faithful, needs a third VM. The fallback |
| Samba in a container | Many ports, own DNS, fixed address: more to debug |

## Before you start
Set up SSH first (guide 1, "Connect to the server with SSH"). This guide has long commands, and pasting them prevents most mistakes.

Do not go past a **Check** that fails. A later step will fail in a confusing way instead.

## Step 1: Give the server a fixed lab address
**Where:** `lab-server`.

**Why:** the laptop will be told "ask `10.10.10.10` for everything about the domain". If the address changed, the laptop would lose its domain. The lab network has nothing that hands out addresses, so you set it yourself.

Run `ip a` (lists the network cards). The lab card is the one without an `inet` address. Create the file with `sudo nano /etc/netplan/60-lab.yaml`, using your card's name and spaces for indenting. In nano, **Ctrl+O** then Enter saves and **Ctrl+X** exits.
```yaml
network:
  version: 2
  ethernets:
    eth1:
      dhcp4: false
      addresses: [10.10.10.10/24]
```
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo chmod 600 /etc/netplan/60-lab.yaml
sudo netplan apply
ip a
```
| Part | Why |
|---|---|
| `dhcp4: false` | Do not wait for an address that will never be offered |
| `/24` | `10.10.10.1` to `.254` are local neighbors |
| No gateway | This card leads nowhere else, by design |
| `chmod 600` | Only the administrator may read or change network settings; netplan warns otherwise |

**Check:** `ip a` shows `10.10.10.10`.

## Step 2: Name the server and install the software
**Where:** `lab-server`, with the internet card connected.

**Why now:** the domain records the server's name and address when it is created. Changing either later is painful, so they must be right first.

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo hostnamectl set-hostname dc1
sudo apt update
sudo apt install samba samba-ad-dc krb5-user winbind
samba --version
```
| Command or package | What it does |
|---|---|
| `set-hostname` | Names the server `dc1` (domain controller 1) |
| `apt update` | Refreshes the list of available software; installs nothing |
| `samba`, `samba-ad-dc` | The domain controller |
| `krb5-user` | `kinit` and `klist`, to test sign-in |
| `winbind` | Lets Linux recognize domain users |

Install **before** step 3: step 3 turns off name lookups for a while, so downloads would fail.

Kerberos prompts: realm `LAB.INTERNAL` (capitals by convention), both servers `dc1.lab.internal`. A **realm** is Kerberos's name for the domain.

Then make the server's name point at its lab address. In `/etc/hosts`, delete the `127.0.1.1` line and add:
```
10.10.10.10 dc1.lab.internal dc1
```
**Why:** Ubuntu maps its own name to `127.0.1.1`, meaning "myself". A laptop given that answer would try to contact itself.

**Check:** `getent hosts dc1` shows `10.10.10.10`.

## Step 3: Clear the way and create the domain
**Where:** `lab-server`.

Three moves: free up the ports, remove the old config, create the domain.

### 3a. Stop the services that would get in the way
**Why:** installing Samba also started it in "file server" mode, and Ubuntu already runs its own DNS helper. Both sit on doors the domain controller needs.

```
Before:  systemd-resolved holds port 53      smbd holds port 445
After:   samba-ad-dc holds 53, 88, 389, 445
```

| Service | What it does today | Why it must stop |
|---|---|---|
| `smbd` | Shares files | The domain controller does this itself, on the same port |
| `nmbd` | Old-style Windows name announcements | Part of file server mode |
| `winbind` | Looks up domain users | The domain controller starts its own copy |
| `systemd-resolved` | Forwards the server's name lookups, listening on port 53 | Samba must be the DNS server |

**How this affects Samba:** stopping these does not remove or damage the Samba software. You are turning off one way of running it so another, the domain controller, can take over.

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo systemctl disable --now smbd nmbd winbind systemd-resolved
```
`disable` means do not start at boot. `--now` means stop immediately too.

You will likely see a warning that "triggering units are still active". A **socket** is a doorbell: systemd listens, and starts the service when something arrives. So stop the sockets and **mask** the service, which forbids starting it at all:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo systemctl stop systemd-resolved-monitor.socket systemd-resolved-varlink.socket
sudo systemctl mask --now systemd-resolved
sudo ss -tulpn | grep ':53 '
```
The last command lists programs listening on port 53. **No output is what you want.**

To undo: `sudo systemctl unmask systemd-resolved` and `sudo systemctl enable --now systemd-resolved`.

**Expect:** internet names stop resolving on the server until step 4.

**Alternative:** keep `systemd-resolved` and turn off only its port 53 listener (`DNSStubListener=no`). It works, but then two things have a say in name lookups. One is easier to debug.

### 3b. Set aside the old Samba settings
**Why:** the existing file describes a file server. Creating a domain writes a new one and will not mix the two.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo mv /etc/samba/smb.conf /etc/samba/smb.conf.orig
```
Renaming keeps a copy to return to.

### 3c. Create the domain
**Why:** this "provision" command builds the directory database, the DNS records, the security keys and the administrator account. It is the moment the domain starts to exist.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo samba-tool domain provision --realm=LAB.INTERNAL --domain=LAB \
  --server-role=dc --dns-backend=SAMBA_INTERNAL --use-rfc2307 \
  --host-ip=10.10.10.10
```
| Option | Meaning | Why |
|---|---|---|
| `--realm` | Full domain name | Kerberos and DNS use it |
| `--domain` | Short name, as in `LAB\brock` | What people type |
| `--server-role=dc` | Be a domain controller | |
| `--dns-backend=SAMBA_INTERNAL` | Samba runs DNS itself | One less service to manage |
| `--use-rfc2307` | Store Linux user details too | Hard to add later |
| `--host-ip` | Publish the lab address | The server has two cards; laptops must get the lab one |

`.internal` is reserved for private use, so it cannot collide with a public website.

A random **Administrator password** is printed. Save it in a password manager. You need it to join the laptop.

**Hard to copy?** The server console cannot select text. Replace the generated password with one from your password manager:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo samba-tool user setpassword administrator
sudo samba-tool user setexpiry administrator --noexpiry   # lab only
```
Enter it with the VM window's **Clipboard > Type clipboard text**, or paste it over SSH. The second command stops the password expiring during the life of the lab.

If provisioning fails partway, read the last error before retrying.

### 3d. Use the Kerberos settings Samba generated
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo cp /var/lib/samba/private/krb5.conf /etc/krb5.conf
```
**Why:** your earlier answers to the prompts were a guess. This file matches the domain that was actually created.

**If it says "No such file or directory",** check the spelling of `/etc`. **Check:** `grep default_realm /etc/krb5.conf` shows `LAB.INTERNAL`.

## Step 4: Point the server at its own DNS
**Where:** `lab-server`.

**Why:** the server now runs the DNS service that knows about the domain, so it should ask itself. Anything else would answer "no such domain".

`/etc/resolv.conf` is the file listing which DNS server to ask. It is a link managed by the service you just masked, so replace it:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo rm /etc/resolv.conf
printf 'nameserver 127.0.0.1\nsearch lab.internal\n' | sudo tee /etc/resolv.conf
```
`127.0.0.1` means "this machine".

Then `sudo nano /etc/samba/smb.conf` and set these under `[global]` (replace any existing `dns forwarder` line):
```ini
dns forwarder = 1.1.1.1
interfaces = lo eth1
bind interfaces only = yes
```
| Setting | Why |
|---|---|
| `dns forwarder` | Samba answers for `lab.internal` and passes other names on, so you can still download software |
| `interfaces`, `bind interfaces only` | Serve and advertise the domain only on the lab card (use your card's name) |

A company would forward to its own DNS servers instead of a public one.

## Step 5: Start and verify the domain
**Where:** `lab-server`.

**Why:** nothing is running as a domain controller yet. Test on the server first, so that later problems on the LAPTOP VM are not confused with server problems.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo systemctl unmask samba-ad-dc
sudo systemctl enable --now samba-ad-dc
host -t A dc1.lab.internal
host -t SRV _ldap._tcp.lab.internal
kinit administrator
klist
```
| Command | What a success proves |
|---|---|
| `unmask`, `enable --now` | The service may run, is running, and starts at boot |
| `host -t A` | The name gives `10.10.10.10` **and nothing else** |
| `host -t SRV` | Windows will be able to find a domain controller |
| `kinit`, `klist` | A password produces a ticket: sign-in works |

**If it fails:** `sudo systemctl status samba-ad-dc` says whether it is running, and `sudo journalctl -u samba-ad-dc -n 40` shows its last log lines. "Address already in use" means step 3a did not free a port.

## Step 6: Add people and a place for laptops
**Where:** `lab-server`.

```
Domain lab.internal
 |-- Users:   brock, morgan, rick, alex, riley, priya
 |-- Group:   PyUsers = brock, alex
 |-- OU:      Laptops = WIN11-01   <-- policy is attached here
```
**Why:** later demos need distinct people, with and without permission, and with managers (guide 8 escalates to them).

| Account | Role in every guide and scenario | In `PyUsers`? | Reports to |
|---|---|---|---|
| `brock` | An employee who uses Python | Yes | `morgan` |
| `alex` | A second employee who uses Python | Yes | `brock` |
| `rick` | An employee who may log in but is **not** allowed to download packages | No | `brock` |
| `morgan` | The senior manager: signs exceptions for `brock`, never needs Python | No | nobody |
| `riley`, `priya` | Spares for extra demos | No | |

`Administrator` is the domain's built-in administrator and is not one of the demo people.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo samba-tool ou create "OU=Laptops,DC=lab,DC=internal"
sudo samba-tool group add PyUsers
read -rsp "Lab user password: " LABPW; echo     # type once, not shown
for u in brock morgan rick alex riley priya; do
  sudo samba-tool user create "$u" "$LABPW"
  sudo samba-tool user setexpiry "$u" --noexpiry
done
unset LABPW
sudo samba-tool group addmembers PyUsers brock,alex
```
| Item | Why |
|---|---|
| OU (organizational unit) | A folder for laptops, so a policy can target them and nothing else |
| Group `PyUsers` | Permission is given to the group. Onboarding becomes "add to group" |
| Some users left out | Lets you demonstrate a refusal |

**Check:**
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo samba-tool user list                    # also shows built-in accounts such as krbtgt
sudo samba-tool group listmembers PyUsers
```
**A group on its own allows or denies nothing.** It is a label, like a role on a user record. It matters when a system checks it: the repository will (guide 3). Someone outside `PyUsers` can still run Python already on a laptop. Stopping that needs application control (guide 11).

**One shared password** is a lab shortcut. In a company each person has their own, because a shared one means you cannot prove who signed in. For a user that already exists, use `sudo samba-tool user setpassword NAME`.

## Step 7: Join the laptop
**Why:** joining creates an account for the computer itself and a trusted link to the domain. Only then can it receive policy. Think of registering a new client with a central service: only an admin of the service can approve it.

**Where:** `win11-analyst`, signed in with the local account, PowerShell run as administrator. Find the lab card with `Get-NetAdapter` (it is the one that is not your internet card):
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
New-NetIPAddress -InterfaceAlias "Ethernet 2" -IPAddress 10.10.10.20 -PrefixLength 24
Set-DnsClientServerAddress -InterfaceAlias "Ethernet 2" -ServerAddresses 10.10.10.10
Resolve-DnsName dc1.lab.internal
Rename-Computer -NewName WIN11-01 -Restart
```
| Command | Why |
|---|---|
| `New-NetIPAddress` | A fixed address on the lab network |
| `Set-DnsClientServerAddress` | Windows finds the domain **through DNS**. This is the most common mistake |
| `Resolve-DnsName` | Proves it before you try joining |
| `Rename-Computer` | A clear name in the directory and in reports |

After the restart:
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
Add-Computer -DomainName lab.internal -Credential LAB\Administrator -Restart
```
**Which password?** The **domain** Administrator password, set on `lab-server` when you created the domain.

| Account | Lives on | Used for |
|---|---|---|
| Ubuntu user (e.g. `labadmin`) | `lab-server` | Logging into the server, `sudo` |
| Windows local account | `win11-analyst` only | Signing in before and outside the domain |
| `LAB\Administrator` | The domain | Joining computers, managing the domain |
| `LAB\brock` and the others | The domain | The demo people signing in to Windows |

- If the internet card competes for DNS, disconnect it while joining.
- Kerberos needs clocks within about five minutes of each other. This stops old tickets being replayed.
- **Check:** after the restart, choose **Other user**, sign in as `LAB\brock`, and run `whoami` (shows `lab\brock`).

`brock` is an ordinary user, not an administrator. If Windows asks for an admin password while they are signed in, give `LAB\Administrator` for that one action.

**To switch users:** Start, your name, **Sign out**, then **Other user**. Use the VM window's Ctrl+Alt+Delete button if asked. For the local account type `.\name`.

## Step 8: Create a policy and prove it arrives
**Why:** every later control (pip settings, certificate, extension list) travels this way. A harmless test value proves the route before you depend on it.

**What is a policy (GPO)?** A bundle of settings stored on the domain controller. Laptops fetch it at startup, at sign-in and on a timer. You push nothing; they pull.

**Where:** `lab-server`. `gpo create` prints a long ID in braces; replace `{GUID}` below with yours, braces included.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo samba-tool computer move WIN11-01 "OU=Laptops,DC=lab,DC=internal"
sudo samba-tool gpo create "Lab Laptops" -U administrator     # note the {GUID}
sudo samba-tool gpo setlink "OU=Laptops,DC=lab,DC=internal" "{GUID}" -U administrator
```
| Command | Why |
|---|---|
| `computer move` | A new computer lands in a default folder your policy does not cover |
| `gpo create` | An empty policy, identified by a long ID (GUID) |
| `gpo setlink` | A policy does nothing until linked to a folder |

**Do not type the ID by hand.** Let the server fill it in. The braces are part of it.

> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
GUID=$(sudo samba-tool gpo listall | grep -B1 "Lab Laptops" | grep -o "{.*}")
echo "$GUID"       # exactly one ID, in braces
sudo samba-tool gpo setlink "OU=Laptops,DC=lab,DC=internal" "$GUID" -U administrator
```
Use `"$GUID"` in place of `"{GUID}"` below. The variable is forgotten when you close the terminal, so run the first line again after reconnecting. Nothing from `echo` means the policy was not created; two IDs mean it was created twice.

Create the file with `nano policy-test.json` and paste this. It means "write the value `Stage0 = ok` into this place in the Windows registry" (Windows' settings database):
```json
[{"keyname": "Software\\Policies\\SafePythonLab", "valuename": "Stage0", "class": "MACHINE", "type": "REG_SZ", "data": "ok"}]
```
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo samba-tool gpo load "{GUID}" --content=policy-test.json -U administrator
```
Confirm the syntax with `samba-tool gpo load --help`. Format: [Samba Group Policy book](https://dmulder.github.io/group-policy-book/regpol.html).

## Check it worked
**Why:** every later control depends on named users and on policy reaching the laptop. If either is wrong, every "blocked" result later is meaningless, because you would not know whether the block or the broken policy caused it.

First on the server, a one-command health check:
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo bash ~/safe-python-lab/scripts/check-server.sh 2
```
Every line should say `PASS`. Then on the laptop:

**Where:** `win11-analyst`, administrator PowerShell.
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
gpupdate /force
gpresult /r /scope computer
Get-ItemProperty HKLM:\Software\Policies\SafePythonLab
```
| Command | Tells you |
|---|---|
| `gpupdate /force` | Apply policy now instead of waiting |
| `gpresult` | Which policies applied |
| `Get-ItemProperty` | Whether the value arrived: `Stage0 : ok` |

| Test | Expected | Why it matters |
|---|---|---|
| **2-1** `check-server.sh 2` | All PASS | Catches a wrong hosts file, DNS or stopped service before you build on it |
| **2-2** The three commands above | `Stage0 : ok` | Proves policy reaches the laptop. This is how every later restriction is delivered |
| **2-3** Sign in as `LAB\brock` on the LAPTOP VM | Succeeds | Domain accounts work |
| **2-4** Sign in as `LAB\rick` (not in `PyUsers`) | Also succeeds | Logging in and downloading packages are different rights. Membership of `PyUsers`, not login, will control downloads (proved in [4b](04b-prove-the-gate.md), part E) |
| **2-5** Compare the clock on both machines (`Get-Date`; `date` on the server) | Within a few minutes | Kerberos, the sign-in protocol, refuses logins when clocks differ by more than 5 minutes by default |
| **2-6** Reboot the server only | `samba-ad-dc` is running again without you; `brock` can still sign in on the laptop | A domain controller that needs hand-starting is a hidden dependency |

## If policies do not apply
"Path does not exist" on `Get-ItemProperty` means the setting has not arrived.

1. Confirm you are on the **LAPTOP VM**: `hostname` shows `WIN11-01`. YOUR PC will never receive this policy.
2. On the SERVER VM, `sudo samba-tool computer show WIN11-01 | grep distinguishedName` must show `OU=Laptops`. If not, move it (step 8) and restart the LAPTOP VM.
3. Then check DNS, then clocks, then `gpresult` errors.
4. There is a reported incompatibility between Windows 11 24H2 and Samba when **Hardened UNC Paths** is configured. Relaxing it lowers security, so record it as a lab-only deviation.
5. If it cannot be fixed cleanly, use a Windows Server evaluation as the domain controller.

## Save your place
**Where:** YOUR PC. Shut both VMs down, then:
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Checkpoint-VM -Name win11-analyst,lab-server -SnapshotName "02-domain"
```
