# 6. Laptop configuration and attribution

**Status:** Run on the lab. 6-1 to 6-6 and 6-8 to 6-11 passed. 6-7 is weak (the whole lab internet was cut, so it only repeats 1-1). 6-12 is a known gap: the repository password sits in plain text in `_netrc`.

**On the map:** pieces 8 (Laptop settings) and 9 (Network control). Question: HOW. Pain 3. The story version is [Scenario 2](../scenarios/2-requesting-a-package.md).

## Where this fits
```
1 VMs -> 2 Domain -> 3 Repository -> 4 Vetting -> [5-6 Laptop] -> 7-9 Follow-up
```

```
 pip install lab-good
   |  reads pip.ini          -> which address to ask
   |  checks the certificate -> is that really our server?
   |  sends a sign-in        -> who is asking?
   v
 https://packages.lab.internal  (Caddy -> Nexus pypi-virtual)

 everything else: blocked by the network and application control
```

## What you are building
A laptop that asks your repository for packages, trusts its certificate, signs in as the user, and blocks other routes.

## Step 1: Set pip's defaults
**Where:** `win11-analyst`. `pip.ini` is pip's settings file.

`C:\ProgramData\pip\pip.ini` applies to everyone on the machine. A Group Policy startup script writes it:
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
$dir = "C:\ProgramData\pip"
New-Item -ItemType Directory -Path $dir -Force | Out-Null
@"
[global]
index-url = https://packages.lab.internal/repository/pypi-virtual/simple
only-binary = :all:
require-virtualenv = true
"@ | Set-Content -Path "$dir\pip.ini" -Encoding ascii
```
| Setting | Effect |
|---|---|
| `index-url` | Ask your repository instead of public PyPI |
| `only-binary` | Refuse source packages |
| `require-virtualenv` | Refuse to install outside a venv |

**These are defaults, not locks.** A user's own settings, environment variables and command-line options override them. The real control is that the network offers no other source.

A **startup script** runs with system rights at boot, so it restores the file if it is changed. To set it, install the management console on the LAPTOP VM while it has internet:
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
Add-WindowsCapability -Online -Name Rsat.GroupPolicy.Management.Tools~~~~0.0.1.0
```
RSAT is Microsoft's set of administration tools. Then sign in as `LAB\Administrator`, run `gpmc.msc`, edit **Lab Laptops**, and go to *Computer Configuration > Policies > Windows Settings > Scripts > Startup*. Save the script above as `set-pip.ps1` and add it on the PowerShell Scripts tab. Restart the laptop.

**You should see** `pip.ini` in `C:\ProgramData\pip`.

Check with `pip config list`.

## Step 2: One installer, pip only
| Route | Control |
|---|---|
| uv, Conda | Application control: not on the allow list, so blocked ([guide 11](11-packaged-executables.md)). Block `repo.anaconda.com` and `conda.anaconda.org` |
| Poetry, pipenv, PDM, pipx, Hatch | Never approve them in the repository, so pip cannot install them. Flag them in the inventory |
| VS Code extensions | Allow named extensions only ([guide 5](05-runtime-and-vscode.md)) |
| winget, Microsoft Store, WSL | Turn off for standard users by Group Policy (Administrative Templates, under Windows Components; confirm each setting's effect) |

**Why one installer:** one set of settings to control, and one thing to teach. Supporting uv too would be faster for users, but uv does not read pip's settings. If a backstop is ever needed, its system file is `%PROGRAMDATA%\uv\uv.toml`.

**Limits:** Poetry and similar are Python code. A hand-copied one runs under the approved Python, where application control will not stop it. A file received by email can still be installed with pip. The inventory scan is how you find both.

## Step 3: Trust the lab certificate
Caddy created its own certificate authority. Without trusting it, the laptop cannot tell your server from an impostor.
A **certificate authority** is who vouches for a server's identity. Fetch Caddy's certificate.

**Where:** `lab-server`, in `~/lab`.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
sudo docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ~/lab-root.crt
sudo chmod 644 ~/lab-root.crt
```
**Where:** `win11-analyst`.
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
scp labadmin@dc1.lab.internal:lab-root.crt $env:USERPROFILE\Downloads\
```
**Check you copied the right file (why: a root certificate is trusted for everything it signs, so make sure it is yours).** The same fingerprint must show on both machines.
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
openssl x509 -in ~/lab-root.crt -noout -fingerprint -sha1
```
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
(Get-PfxCertificate $env:USERPROFILE\Downloads\lab-root.crt).Thumbprint
```
The two strings must be the same (the server one has colons between pairs, and the laptop one has none).

**First proof by hand, as the administrator.** This trusts the certificate for every user on this laptop:
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell (as administrator).
```powershell
Import-Certificate -FilePath "$env:USERPROFILE\Downloads\lab-root.crt" -CertStoreLocation Cert:\LocalMachine\Root
```
Then test **6-1**: open `https://packages.lab.internal` in Edge. There should be no certificate warning.

**Then make it automatic for every laptop.** Import it in the policy under *Computer Configuration > Policies > Windows Settings > Security Settings > Public Key Policies > Trusted Root Certification Authorities*. pip 24.2+ on Python 3.10+ reads the Windows certificate store.

Never "fix" certificate errors with `--trusted-host`: it turns off the check instead of fixing the trust.

## Step 4: Sign in from pip
The repository needs a name for each download. Never put a password in `pip.ini`.

| Option | Verdict |
|---|---|
| [keyring](https://pip.pypa.io/en/stable/topics/authentication/) with Windows Credential Manager | Try first: the password is stored by Windows |
| netrc file | Simple, but plain text |
| Single sign-on proxy | Better for the user, more work |
| Nexus user tokens | Paid edition |

**This is an open problem in the design.** `keyring` is itself a package, and pip needs extra setup to use it from inside a venv. For a first lab run, use a netrc file in the user's folder, and replace it before calling the design finished. **Where:** `win11-analyst`, as `brock`.
> **RUN ON: LAPTOP VM** (`win11-analyst`, inside its window). PowerShell.
```powershell
$target = Join-Path $HOME "_netrc"
$target     # must show C:\Users\brock\_netrc. If it shows C:\_netrc, stop: the path is empty
$pw = Read-Host "brock's lab password" -AsSecureString
$plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($pw))
Set-Content -Path $target -Encoding ascii -Value @("machine packages.lab.internal", "login brock", ('password "' + $plain + '"'))
Remove-Variable plain, pw
Test-Path $target
(Get-Content $target).Count   # must be 3: three separate lines
```
The password is written inside quotes, so a space or `#` in it does not break the file ("bad toplevel token" means it did). If it contains a double quote or a backslash, choose a different lab password. Type the password at the prompt, so it never appears in a script or in chat. If the file lands in `C:\`, the profile path was empty and standard users cannot write there: check `$HOME` and `whoami`.

## Step 5: Know what attribution proves
Nexus records the signed-in user and source address in `request.log`. It does not record the computer name, and **a download does not prove an install**. Guide 7 covers what is installed.

**Testing with `curl.exe` on Windows:** add `--ssl-no-revoke`. The lab's certificate authority publishes no revocation list, so Windows's curl otherwise stops with `CRYPT_E_NO_REVOCATION_CHECK` (`000`). It skips only that lookup. It is a lab shortcut: do not keep the flag in anything lasting.

## Check it worked
**Why:** this guide connects the laptop to everything you built. These tests show the promise from the user's side: approved things install, everything else fails, and it is all attributed. Sign in as `LAB\brock` unless a test says otherwise. Turn the lab's internet back on first if you cut it.

| Test | Expected | Why it matters |
|---|---|---|
| **6-1** Browse to `https://packages.lab.internal` on the LAPTOP VM | No certificate warning | The trust step (step 3) worked. Without it, pip refuses or users learn to click through warnings |
| **6-2** In a venv, `pip install lab-good` | Installs, with no certificate warning | The core promise |
| **6-3** `pip install lab-young`, `lab-gpl`, `lab-suspicious`, and `lab-vuln==1.0.0` | Each fails with "no matching distribution" | **The most important test in this guide.** Packages that did not pass vetting do not exist for users |
| **6-4** `pip install lab-vuln` | Installs **2.0.0**, not 1.0.0 | Only the approved version is offered |
| **6-5** Sign in to the laptop as `LAB\rick` (not in `PyUsers`), then `pip install lab-good` | pip ends with "No matching distribution found" (it does **not** print an authorization error). Proof is a `403` for `rick`: run `pip install -v` and look for `403 Client Error`, or `tail request.log` on the server | Group membership is the control |
| **6-6** `pip install` outside a venv | Refused | The venv rule (a guardrail) is in force |
| **6-7** Point pip at public PyPI (`--index-url https://pypi.org/simple`) | Fails | Users cannot go around the repository. **With the lab's whole internet cut, this only repeats test 1-1 and cannot fail**, so it proves little. Its real meaning is in a company, where laptops keep internet and a firewall blocks only the public package sites: then it proves the control sits in the network, not in `pip.ini` (which users can override). A stronger lab version reconnects the internet and blocks only `pypi.org` and `files.pythonhosted.org`, for example by DNS |
| **6-8** Try to edit `C:\ProgramData\pip\pip.ini` as `brock` | Access denied | The managed settings can't be edited by the people they restrict |
| **6-9** `pip install lab-good` with the lab's **internet disconnected** | Still works | Proves nothing quietly depends on the public internet |
| **6-10** Download `uv.exe` or a Miniconda installer and try to run it; `pip install uv`, `pip install poetry` | Blocked, or refused by the repository (they are on the deny list) | Enforces "pip only". The run-blocking part waits for guide 11 |
| **6-11** On the server: `sudo docker compose exec nexus tail -5 /nexus-data/log/request.log` after test 6-2 | A line naming `brock` and the **laptop's address** (not Caddy's, not 127.0.0.1) | Proves attribution works and that the forwarded-headers setting from guide 3 is doing its job |

Register: [tests.md](tests.md).
