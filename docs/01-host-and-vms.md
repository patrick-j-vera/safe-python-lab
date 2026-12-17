# 1. Host and VMs

**Status:** Run on the lab. Tests 1-1 to 1-4 passed (internet cut-off proven, VMs restart, SSH works). Checkpoint `01-installed` taken.

**On the map:** the machines every piece runs on, plus piece 9 (the private network with no internet route). Question: HOW. See [the map](00-start-here.md#5-build-order-and-why-this-order).

## Where this fits
```
[1 VMs + network] -> 2 Domain -> 3 Repository -> 4 Vetting -> 5-6 Laptop -> 7-9 Follow-up
 ^ you are here
```

## The goal in plain words
Build a small pretend office inside your PC: one employee laptop, one server, and a private network between them that you can cut off from the internet.

In software terms, a **virtual machine (VM)** is like a container that brings its whole operating system. **Hyper-V** is the program that runs them. Your real PC is the **host**.

**Why bother:** your claim will be "laptops can only get packages from us". To show that, you need to control the network, and you cannot safely experiment on your real PC's network.

| Option | Verdict |
|---|---|
| **Hyper-V** | Built into Windows 11 Pro, scriptable with PowerShell |
| VirtualBox | Free and cross-platform, but can be slow beside Hyper-V |
| VMware Workstation | Capable, but another product to install |
| A spare physical laptop | More realistic, but no checkpoints, and installing replaces its system |

## Step 1: Download the installation images
An **ISO** is one file holding a complete installation disc.

| File | Get it from | Save as |
|---|---|---|
| Windows 11 Enterprise evaluation, 64-bit (not LTSC) | [Microsoft Evaluation Center](https://www.microsoft.com/en-us/evalcenter/evaluate-windows-11-enterprise) | `C:\ISO\win11-eval.iso` |
| Ubuntu **Server** 26.04 LTS | ubuntu.com/download/server | `C:\ISO\ubuntu-server.iso` |

- **Enterprise, not LTSC:** it matches an office laptop. LTSC leaves out apps you need to test against.
- **Server, not Desktop:** no graphics, so less memory and less to attack.
- **Do not** run the Windows ISO's `setup.exe` on your PC. That would install over your real Windows.
- Keep about 250 GB of disk free.

## Step 2: Turn on Hyper-V
**Where:** YOUR PC. Right-click PowerShell, **Run as administrator**. All host commands use that window.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Enable-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V -All
```
This switches on a Windows feature that is already on your disk. `-All` includes the parts it depends on. Restart if asked.

**You should see** `Enabled` from:
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V-All | Select-Object State
```
**If it fails:** "requires elevation" means the window is not an administrator window. "Virtualization is disabled in firmware" means turning it on in the BIOS.

## Step 3: Create the private network
**Where:** YOUR PC.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
mkdir C:\HyperV -Force
New-VMSwitch -Name "lab-private" -SwitchType Private
```
The first line makes a folder for virtual disks. The second makes a **virtual switch**: a network box that exists only in software, like a Docker network.

| Switch type | VMs reach each other | Your PC | Internet |
|---|---|---|---|
| **Private** (chosen) | Yes | No | No |
| Internal | Yes | Yes | Not by itself |
| External | Yes | Yes | Yes |
| Default Switch (built in) | Yes | Yes | Yes, shared through your PC |

## Step 4: Create the Windows laptop
**Where:** YOUR PC. Run the whole block in one window, because `$vm` is a variable that only that window remembers.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
$vm = "win11-analyst"
New-VM -Name $vm -Generation 2 -MemoryStartupBytes 6GB -NewVHDPath "C:\HyperV\$vm.vhdx" -NewVHDSizeBytes 80GB -SwitchName "Default Switch"
Set-VMMemory -VMName $vm -DynamicMemoryEnabled $false
Set-VMProcessor -VMName $vm -Count 4
Set-VMKeyProtector -VMName $vm -NewLocalKeyProtector
Enable-VMTPM -VMName $vm
Add-VMDvdDrive -VMName $vm -Path "C:\ISO\win11-eval.iso"
Set-VMFirmware -VMName $vm -FirstBootDevice (Get-VMDvdDrive -VMName $vm)
```
Think of it as ordering a computer, part by part.

| Part | Like buying | Why |
|---|---|---|
| `New-VM` | The computer | |
| `-Generation 2` | Modern firmware | Windows 11 requires it |
| `6GB` | Memory | Enough for Windows and VS Code |
| `-NewVHDPath`, `80GB` | A hard drive (a file that grows as used) | |
| `DynamicMemoryEnabled $false` | Fixed memory | Fewer surprises while troubleshooting |
| `Count 4` | Four processor cores | Keeps the desktop responsive |
| Key protector, TPM | A security chip, simulated | Windows 11 requires one |
| DVD drive, boot device | Insert the disc and boot from it | So setup starts |

## Step 5: Create the server
**Where:** YOUR PC.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
$vm = "lab-server"
New-VM -Name $vm -Generation 2 -MemoryStartupBytes 10GB -NewVHDPath "C:\HyperV\$vm.vhdx" -NewVHDSizeBytes 120GB -SwitchName "Default Switch"
Set-VMMemory -VMName $vm -DynamicMemoryEnabled $false
Set-VMProcessor -VMName $vm -Count 4
Set-VMFirmware -VMName $vm -SecureBootTemplate MicrosoftUEFICertificateAuthority
Add-VMDvdDrive -VMName $vm -Path "C:\ISO\ubuntu-server.iso"
Set-VMFirmware -VMName $vm -FirstBootDevice (Get-VMDvdDrive -VMName $vm)
```
- **More memory and disk:** this machine runs the domain and the repository.
- **Secure Boot template:** Secure Boot starts only trusted software. This tells it to trust Linux's signer. Turning it off would also work but removes a protection for no gain.

## Step 6: Add the second network card
**Where:** YOUR PC.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
"win11-analyst","lab-server" | ForEach-Object { Add-VMNetworkAdapter -VMName $_ -SwitchName "lab-private" -Name lab }
```
For each of the two VMs, plug in a second card on the private switch. One card is for building (internet), one is the lab. You can unplug the first without touching the second.

## Step 7: Install Windows
**Where:** YOUR PC.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Start-VM win11-analyst
vmconnect localhost win11-analyst
```
The second command opens a window that acts as the VM's monitor. Press a key when asked to boot from DVD. A mouse click does not count.

- Choose **Set up for work or school**, **Sign-in options**, **Domain join instead**. This creates a **local account**, known only to this laptop. The domain comes in guide 2.
- If the enhanced session window freezes, close its popup and use the basic session.

After reaching the desktop, **on the LAPTOP VM**: `slmgr /xpr` shows when the evaluation expires. It lasts 90 days and needs the internet to activate.

## Step 8: Install Ubuntu
**Where:** YOUR PC to start it, then the VM window.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Start-VM lab-server
vmconnect localhost lab-server
```
Use the keyboard: arrows, Tab, Space, Enter.

| Screen | Choose | Why |
|---|---|---|
| Type | Ubuntu Server (not minimized) | Minimized lacks everyday tools |
| Network | Leave as is; `lab` shows no address | Guide 2 sets it |
| Proxy, mirror | Blank, default | |
| Storage | Untick **Set up this disk as an LVM group** | The LVM default can leave much of the disk unused |
| Storage confirm | Continue | "Destructive" refers to the empty virtual disk only |
| SSH | Tick **Install OpenSSH server** | Lets you paste commands from your PC |
| Snaps | Select none | |
| Profile | Username and strong password | Save it in a password manager |

When finished, reboot. If it asks you to remove the disc, on YOUR PC: `Set-VMDvdDrive -VMName lab-server -Path $null`.

## Step 9: Cut the internet and test
**Where:** YOUR PC, then the LAPTOP VM.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Get-VMNetworkAdapter -VMName win11-analyst,lab-server | Where-Object SwitchName -eq "Default Switch" | Disconnect-VMNetworkAdapter
```
In words: list the VMs' network cards, keep the internet ones, unplug them.

**You should see:** a public website fails to load on the LAPTOP VM. A control you have not tested is only an assumption.

**Plug back in** to continue building:
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Get-VMNetworkAdapter -VMName win11-analyst,lab-server | Where-Object Name -ne "lab" | Connect-VMNetworkAdapter -SwitchName "Default Switch"
```
**Limit:** a real company network keeps the internet and blocks chosen sites at a firewall. Cutting everything is simpler but does not test firewall rules.

## Check it worked
**Why:** this is the base of everything. Fixing a mistake here later means rebuilding what you put on top.

| Test | Expected | Why it matters |
|---|---|---|
| **1-1** Step 9: unplug the internet, then browse a public site on the LAPTOP VM | The site fails to load | A control you have not tested is an assumption. Everything later relies on "users cannot reach public PyPI" |
| **1-2** `Stop-VM win11-analyst,lab-server -Force`, then start the server, then the laptop | Both reach their login screens | You will restart these many times, and a lab that only starts once cannot be rebuilt |
| **1-3** `Get-VMCheckpoint -VMName lab-server,win11-analyst` | Both list `01-installed` (after step 10) | Your way back if a later guide goes wrong |
| **1-4** From YOUR PC, `ssh <username>@<server address>` | You get a prompt | Copy, paste and scrolling all depend on this |

Register: [tests.md](tests.md).

## Step 10: Save your place
**Where:** YOUR PC, with both VMs shut down.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Checkpoint-VM -Name win11-analyst,lab-server -SnapshotName "01-installed"
```
A **checkpoint** is a save point, like a git commit for a whole machine. It sits on the same drive, so it is not a backup.

## Connect to the server with SSH (copy, paste, scroll)
SSH is a remote terminal.

1. **Server:** `ls /usr/sbin/sshd`. "No such file" means run `sudo apt update && sudo apt install openssh-server` (needs internet names to resolve).
2. **Server:** `sudo systemctl enable --now ssh`
3. **Server:** `ip -4 a`. Note the address on the internet card, not `10.10.10.10`.
4. **YOUR PC:** `ssh <your-username>@<that address>`. `whoami` on the server shows your username; `labadmin` in these guides is only an example. Type `yes` the first time.

The address can change after a restart.

## Every time you come back
**Where:** YOUR PC.
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Start-VM lab-server        # first: the laptop depends on it
Start-VM win11-analyst     # a minute or so later
vmconnect localhost win11-analyst
```
When finished: `Stop-VM win11-analyst,lab-server -Force` shuts both down cleanly and frees the memory. Closing the window alone does not.

## Forgot the Ubuntu password
The installer disc works as a rescue disc. **YOUR PC:**
> **RUN ON: YOUR PC** (the physical computer, outside both VMs). PowerShell.
```powershell
Stop-VM lab-server -TurnOff
Set-VMDvdDrive -VMName lab-server -Path "C:\ISO\ubuntu-server.iso"
Set-VMFirmware -VMName lab-server -FirstBootDevice (Get-VMDvdDrive -VMName lab-server)
Start-VM lab-server
vmconnect localhost lab-server
```
If there is no DVD drive, use `Add-VMDvdDrive` with the same arguments. Choose **Try or Install Ubuntu Server**, then **Help**, then **Enter shell**. Do not continue through the installer.

**In that shell:**
> **RUN ON: SERVER VM** (`lab-server`, its window or SSH). Linux terminal.
```bash
lsblk                          # find the large partition, normally sda2
mount /dev/sda2 /mnt           # make its files readable
ls /mnt/home                   # shows your username
chroot /mnt passwd labadmin    # change the password on the installed system
reboot
```
Then on YOUR PC: `Set-VMDvdDrive -VMName lab-server -Path $null`. Anyone with this access can do the same, which is why access to Hyper-V must be restricted.

## Common problems
| Symptom | Likely cause |
|---|---|
| "requires elevation" | PowerShell not run as administrator |
| VM goes to a network boot screen | Missed the key press, or wrong ISO path |
| Ubuntu will not boot | Secure Boot template not set |
| A `$vm` command fails | New window, so the variable is empty. Run the whole block |
| Mouse does nothing in Ubuntu | Normal: Ubuntu Server is keyboard only |
