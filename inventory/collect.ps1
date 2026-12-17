<#
Lab inventory sender. Runs as SYSTEM from a scheduled task (guide 7). It:
  1. finds every Python "site-packages" folder under C:\Users and the approved Python,
  2. asks osquery what is installed in each, and attributes it to the user whose folder it is in,
  3. records which Python interpreter (and version) each virtual environment uses, and finds every python.exe,
     reading versions from files only. It never RUNS a python.exe: those files can sit in folders a user can edit,
     and this script runs as SYSTEM, so running one would hand that user SYSTEM rights,
  4. looks for installers we do not support (uv, conda, poetry, pipenv, pdm, hatch, pipx),
  5. posts the result, with this computer's own token, to the collector.
A scan that did not fully work says so (scan_complete = false) so the server never treats it as
"everything was uninstalled". The token never appears in the log.
#>
$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Dir       = "C:\ProgramData\LabInventory"
$TokenFile = Join-Path $Dir "token.txt"
$LogFile   = Join-Path $Dir "last-run.log"
$Url       = "https://packages.lab.internal/collect/report"
$Osquery   = "C:\Program Files\osquery\osqueryi.exe"
$Computer  = $env:COMPUTERNAME.ToUpper()
$Banned    = @("uv.exe","uvx.exe","conda.exe","poetry.exe","pipenv.exe","pdm.exe","hatch.exe","pipx.exe")

$script:stage = "start"
$script:venvSeen = @{}

function Get-PyVersion($exePath) {
    # Version text from the file's own properties (python.org builds put "3.13.1" in ProductVersion).
    # If only the older file-version form is present, its third number is not reliable, so keep "major.minor" only.
    try { $vi = (Get-Item -LiteralPath $exePath -ErrorAction Stop).VersionInfo } catch { return $null }
    if ($vi.ProductVersion -match '^(\d+)\.(\d+)\.(\d+)') { return "$($Matches[1]).$($Matches[2]).$($Matches[3])" }
    if ($vi.FileVersion    -match '^(\d+)\.(\d+)')          { return "$($Matches[1]).$($Matches[2])" }
    return $null
}
function Log($msg) { "$((Get-Date).ToUniversalTime().ToString('s'))Z  $msg" | Add-Content -Path $LogFile -Encoding ascii }

function Invoke-Osquery($query) {
    # Output and error text go to separate files. osquery prints harmless notes on the error stream, and
    # PowerShell would treat those as fatal errors if they were mixed into the results.
    $out = Join-Path $env:TEMP "lab-osq-out.json"; $err = Join-Path $env:TEMP "lab-osq-err.txt"
    Remove-Item $out, $err -ErrorAction SilentlyContinue
    $p = Start-Process -FilePath $Osquery -ArgumentList @("--json", ('"' + $query + '"')) -NoNewWindow -Wait -PassThru `
         -RedirectStandardOutput $out -RedirectStandardError $err
    $text = ""; if (Test-Path $out) { $text = [string](Get-Content $out -Raw -ErrorAction SilentlyContinue) }
    Remove-Item $out, $err -ErrorAction SilentlyContinue
    return @{ ExitCode = $p.ExitCode; Output = $text }
}

function ConvertFrom-JsonList($text) {
    # Windows PowerShell 5.1 can return a whole JSON list as ONE object. This always yields the items one by one.
    if (-not $text -or -not $text.Trim()) { return }
    $parsed = ConvertFrom-Json -InputObject $text
    foreach ($i in $parsed) {
        if ($i -is [System.Array]) { foreach ($j in $i) { $j } } else { $i }
    }
}

try {
    $complete = $true
    $notes    = @()
    $items    = New-Object System.Collections.Generic.List[object]

    if (-not (Test-Path $Osquery)) { throw "osquery is not installed at $Osquery" }
    if (-not (Test-Path $TokenFile)) { throw "no token file at $TokenFile" }
    $token = (Get-Content $TokenFile -Raw).Trim()
    $script:stage = "finding folders"

    # 1. Where could packages be? Every site-packages under users, plus the approved Python.
    $dirs = @()
    $dirs += Get-ChildItem C:\Users -Directory -Recurse -Force -Filter site-packages -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName
    foreach ($fixed in @("C:\Program Files\LabPython\3.13\Lib\site-packages")) { if (Test-Path $fixed) { $dirs += $fixed } }
    $dirs += Get-ChildItem "C:\" -Directory -Filter "Python*" -ErrorAction SilentlyContinue | ForEach-Object { Join-Path $_.FullName "Lib\site-packages" } | Where-Object { Test-Path $_ }
    $dirs = $dirs | Sort-Object -Unique

    Log "found $($dirs.Count) site-packages folders"
    $script:stage = "asking osquery"
    # 2. Ask osquery about each folder.
    foreach ($d in $dirs) {
        $user = "(system)"
        if ($d -match '^C:\\Users\\([^\\]+)\\') { $user = $Matches[1] }

        # Where does this folder live? Policy says packages belong in a virtual environment (a folder with
        # pyvenv.cfg two levels above "Lib\site-packages"). Everything else is reported so the server can flag it.
        $venvRoot = Split-Path (Split-Path $d -Parent) -Parent
        if     ($d -like "*\AppData\Roaming\Python\*")                                  { $location = "user-site" }
        elseif ($venvRoot -and (Test-Path -LiteralPath (Join-Path $venvRoot "pyvenv.cfg"))) { $location = "venv" }
        elseif ($d -like "C:\Program Files\LabPython\*" -or $d -like "C:\Python*")       { $location = "global" }
        else                                                                                 { $location = "other" }

        # Which Python does this virtual environment use? pyvenv.cfg says ("version" or "version_info"). One record per venv.
        if ($location -eq "venv" -and -not $script:venvSeen.ContainsKey($venvRoot)) {
            $script:venvSeen[$venvRoot] = $true
            $pyv = $null
            try {
                foreach ($line in (Get-Content -LiteralPath (Join-Path $venvRoot "pyvenv.cfg") -ErrorAction Stop)) {
                    if ($line -match '^\s*version(_info)?\s*=\s*(\d+\.\d+(\.\d+)?)') { $pyv = $Matches[2]; break }
                }
            } catch { }
            if ($pyv) { $items.Add(@{ kind = "interpreter"; user = $user; name = "python"; version = [string]$pyv; path = $venvRoot; location = "venv" }) }
            else      { $complete = $false; $notes += "cannot read the Python version of the venv $venvRoot" }
        }

        # Primary source: the install records Python writes (name-version.dist-info folders).
        $found = @{}
        try {
            $entries = @(Get-ChildItem -LiteralPath $d -Directory -Force -ErrorAction Stop |
                         Where-Object { $_.Name -like "*.dist-info" -or $_.Name -like "*.egg-info" })
        } catch {
            $complete = $false; $notes += "cannot read $d"; continue
        }
        foreach ($e in $entries) {
            $n = $null; $v = $null
            if     ($e.Name -match '^(?<n>.+?)-(?<v>[^-]+)\.dist-info$')                    { $n = $Matches['n']; $v = $Matches['v'] }
            elseif ($e.Name -match '^(?<n>.+?)-(?<v>\d[^-]*)(-py[\d.]+)?\.egg-info$')      { $n = $Matches['n']; $v = $Matches['v'] }
            if (-not $n) { $complete = $false; $notes += "cannot read the name of $($e.Name) in $d"; continue }
            $key = (($n.ToLower() -replace '[-_.]+', '-') + "|" + $v)
            if (-not $found.ContainsKey($key)) {
                $found[$key] = $true
                $items.Add(@{ kind = "package"; user = $user; name = [string]$n; version = [string]$v; path = $d; location = $location })
            }
        }

        # Cross-check: ask osquery too. Fewer results than the folder is only noted (osquery under-reports
        # on this machine). A package osquery sees that the folder scan did not is a red flag: incomplete.
        $q = Invoke-Osquery ("SELECT name, version FROM python_packages WHERE directory = '" + $d.Replace("'", "''") + "';")
        if ($q.ExitCode -ne 0) { $notes += "osquery cross-check failed for $d (exit $($q.ExitCode))"; continue }
        $osq = @(ConvertFrom-JsonList $q.Output)
        foreach ($o in $osq) {
            $okey = (([string]$o.name).ToLower() -replace '[-_.]+', '-') + "|" + [string]$o.version
            if (-not $found.ContainsKey($okey)) { $complete = $false; $notes += "osquery saw $($o.name) $($o.version) in $d that the folder scan did not" }
        }
        if ($osq.Count -lt $found.Count) { $notes += "osquery reported $($osq.Count) of $($found.Count) in $d" }
    }

    Log "osquery done: $($items.Count) packages, complete=$complete"
    foreach ($n in $notes) { Log "  note: $n" }
    $script:stage = "searching for installers"
    # 3. Installers we do not support, as files.
    $roots = @("C:\Users", "C:\Program Files", "C:\Program Files (x86)") | Where-Object { Test-Path $_ }
    $roots += @(Get-ChildItem "C:\" -Directory -Filter "Python*" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    $script:stage = "searching for installers and interpreters"
    Get-ChildItem -Path $roots -Recurse -Force -File -ErrorAction SilentlyContinue |
        Where-Object { $Banned -contains $_.Name.ToLower() -or $_.Name -ieq "python.exe" -or $_.Name -ieq "pymanager.exe" } | ForEach-Object {
            $user = "(system)"
            if ($_.FullName -match '^C:\\Users\\([^\\]+)\\') { $user = $Matches[1] }
            if ($_.Name -ieq "python.exe" -or $_.Name -ieq "pymanager.exe") {
                # A venv's own python.exe launcher is already covered through its pyvenv.cfg. The Microsoft Store stub is not a Python.
                $parent = $_.Directory.Parent
                if ($parent -and (Test-Path -LiteralPath (Join-Path $parent.FullName "pyvenv.cfg"))) { return }
                if ($_.FullName -like "*\Microsoft\WindowsApps\*") { return }
                $ver = Get-PyVersion $_.FullName
                if (-not $ver) { $complete = $false; $notes += "cannot read the version of $($_.FullName)"; return }
                # The Python install manager has its own python.exe whose version is the MANAGER's (25.x), not a Python version.
                # Real CPython is 3.x. Anything else, or a file that calls itself a manager, is recorded as a manager.
                $vi = (Get-Item -LiteralPath $_.FullName).VersionInfo
                $isManager = ($_.Name -ieq "pymanager.exe") -or (-not $ver.StartsWith("3.")) -or ("$($vi.ProductName) $($vi.FileDescription)" -match 'install manager|pymanager')
                if ($isManager) {
                    $items.Add(@{ kind = "pymanager"; user = $user; name = "pymanager"; version = [string]$ver; path = $_.FullName; location = "other" })
                    return
                }
                $loc = "other"
                if ($_.FullName -like "C:\Program Files\LabPython\*" -or $_.FullName -like "C:\Python*") { $loc = "global" }
                $items.Add(@{ kind = "interpreter"; user = $user; name = "python"; version = [string]$ver; path = $_.FullName; location = $loc })
            } else {
                $items.Add(@{ kind = "installer"; user = $user; name = $_.Name; version = ""; path = $_.FullName })
            }
        }

    Log "installer and interpreter search done: $($items.Count) items in total"
    $script:stage = "sending"
    # 4. Send.
    $payload = @{}
    $payload["computer"]      = [string]$Computer
    $payload["sent_at"]       = [string](Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    $payload["scan_complete"] = [bool]$complete
    $payload["note"]          = [string]($notes -join "; ")
    $payload["items"]         = $items.ToArray()
    $script:stage = "converting to JSON"
    $notesText = [string]$payload["note"]
    $bytes = [System.Text.Encoding]::UTF8.GetBytes(($payload | ConvertTo-Json -Depth 5 -Compress))
    $reply = Invoke-RestMethod -Uri $Url -Method Post -Headers @{ Authorization = "Bearer $token" } `
             -ContentType "application/json" -Body $bytes -UseBasicParsing
    Log "sent ok: items=$($reply.items) added=$($reply.added) removed=$($reply.removed) scan_complete=$($reply.scan_complete) $notesText"
    exit 0
}
catch {
    Log "FAILED at stage '$script:stage': $($_.Exception.Message)"
    Log "  line $($_.InvocationInfo.ScriptLineNumber): $($_.InvocationInfo.Line.Trim())"
    Log "  type: $($_.Exception.GetType().FullName)"
    exit 1
}
