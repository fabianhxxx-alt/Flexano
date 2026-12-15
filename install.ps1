# Flexano unter Windows installieren – einmal ausführen:
#   Rechtsklick auf install.ps1 → „Mit PowerShell ausführen“
#   oder in PowerShell:  powershell -ExecutionPolicy Bypass -File install.ps1
# Richtet alles ein: Python-Umgebung, Pakete, den Befehl „flexano“ und Symbole im Startmenü und auf dem Desktop.
# Deine Daten (Keys, Chats …) liegen getrennt in %USERPROFILE%\.flexano und bleiben bei Updates erhalten.
param([switch]$NoSetup)  # -NoSetup: am Ende nicht nach der Einrichtung fragen (z. B. aus dem Setup-Programm)
$ErrorActionPreference = "Stop"
$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path
# Protokoll für die Fehlersuche (z. B. wenn das Setup-Programm die Einrichtung im Hintergrund startet)
try { Start-Transcript -Path (Join-Path $env:TEMP "flexano-install.log") -Force | Out-Null } catch {}
Set-Location $Dir
function Say($t, $c = "Gray") { Write-Host "  $t" -ForegroundColor $c }

Write-Host ""; Say "Flexano wird installiert ..." "White"; Write-Host ""

# 1) Python prüfen (3.10 oder neuer)
$Py = $null
foreach ($cand in @("py -3", "python", "python3")) {
    try {
        $parts = $cand.Split(" ")
        $ok = & $parts[0] $parts[1..9] -c "import sys; print(int(sys.version_info >= (3,10)))" 2>$null
        if ($ok -eq "1") { $Py = $parts; break }
    } catch {}
}
if (-not $Py) {
    # Python fehlt → offizielles Python von python.org nur für diesen Benutzer installieren (keine Admin-Rechte nötig)
    $PyVer = "3.12.10"
    $arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "arm64" } else { "amd64" }
    $url = "https://www.python.org/ftp/python/$PyVer/python-$PyVer-$arch.exe"
    Say "Python fehlt – installiere Python $PyVer von python.org (nur für dich, ohne Admin-Rechte) ..." "Yellow"
    $exe = Join-Path $env:TEMP "flexano-python-$PyVer.exe"
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing $url -OutFile $exe
    } catch {
        Say "X Python konnte nicht geladen werden: $($_.Exception.Message)" "Red"
        Say "  Bitte selbst installieren: https://www.python.org/downloads/ (Haken bei 'Add python.exe to PATH')" "Yellow"
        exit 1
    }
    # Echtheit prüfen: muss von der Python Software Foundation digital signiert sein
    $sig = Get-AuthenticodeSignature $exe
    if ($sig.Status -ne "Valid" -or $sig.SignerCertificate.Subject -notmatch "Python Software Foundation") {
        Remove-Item $exe -ErrorAction SilentlyContinue
        Say "X Der Python-Download ist nicht echt signiert – abgebrochen." "Red"
        exit 1
    }
    # nur, was Flexano braucht (ohne Doku, Tk/IDLE, Entwickler-Dateien, Tests) – geht schneller
    $p = Start-Process $exe -PassThru -ArgumentList ("/quiet InstallAllUsers=0 InstallLauncherAllUsers=0 PrependPath=1 Include_launcher=1 " +
        "Include_test=0 Include_doc=0 Include_tcltk=0 Include_dev=0 Include_debug=0 Include_symbols=0 Shortcuts=0")
    $t0 = Get-Date
    while (-not $p.WaitForExit(30000)) {
        $min = [int]((Get-Date) - $t0).TotalMinutes
        Say "  … Python wird noch installiert ($min Min.)"
        if ($min -ge 30) { Say "X Python-Installation hängt (über 30 Minuten)." "Red"; exit 1 }
    }
    Remove-Item $exe -ErrorAction SilentlyContinue
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    $direct = Join-Path $env:LOCALAPPDATA ("Programs\Python\Python" + ($PyVer.Split(".")[0..1] -join "") + $(if ($arch -eq "arm64") { "-arm64" } else { "" }) + "\python.exe")
    foreach ($cand in @($direct, "python")) {
        try { if ((& $cand -c "import sys; print(int(sys.version_info >= (3,10)))" 2>$null) -eq "1") { $Py = @($cand); break } } catch {}
    }
    if (-not $Py) {
        Say "X Python wurde installiert, ist aber nicht zu finden. Bitte PowerShell neu öffnen und install.ps1 noch einmal starten." "Red"
        exit 1
    }
}
$ver = & $Py[0] $Py[1..9] -c "import platform; print(platform.python_version())"
Say "OK Python $ver" "Green"

# 2) Eigene Umgebung + Pakete
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $Py[0] $Py[1..9] -m venv .venv }
$VPy = Join-Path $Dir ".venv\Scripts\python.exe"
$VPyw = Join-Path $Dir ".venv\Scripts\pythonw.exe"
& $VPy -m pip install -q --upgrade pip 2>$null | Out-Null
Say "Lade Pakete (beim ersten Mal 1-3 Minuten) ..."
$Cons = @(); if (Test-Path "constraints.txt") { $Cons = @("-c", "constraints.txt") }  # feste, geprüfte Paketversionen
& $VPy -m pip install -q -r requirements.txt @Cons
if ($LASTEXITCODE -ne 0) { Say "X Pakete konnten nicht installiert werden." "Red"; exit 1 }
# Flexano selbst in der Umgebung bekannt machen (wie „pip install -e .“)
$Site = & $VPy -c "import sysconfig; print(sysconfig.get_paths()['purelib'])"
Set-Content -Path (Join-Path $Site "flexano-programm.pth") -Value $Dir -Encoding ASCII
Say "OK Pakete installiert" "Green"

# 3) Befehl „flexano“
$Bin = Join-Path $env:LOCALAPPDATA "Flexano\bin"
New-Item -ItemType Directory -Force -Path $Bin | Out-Null
Set-Content -Path (Join-Path $Bin "flexano.cmd") -Encoding ASCII -Value "@echo off`r`n`"$VPy`" -X utf8 -m flexano %*"
$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
$NewPath = $false
if (-not ($UserPath -split ";" | Where-Object { $_ -eq $Bin })) {
    [Environment]::SetEnvironmentVariable("Path", ($(if ($UserPath) { "$UserPath;" } else { "" }) + $Bin), "User")
    $env:Path += ";$Bin"; $NewPath = $true
}
Say "OK Befehl 'flexano' eingerichtet" "Green"

# 4) Symbole im Startmenü und auf dem Desktop
$Ico = Join-Path $Dir "flexano\web\brand\flexano.ico"
$Shell = New-Object -ComObject WScript.Shell
# Ordner kann fehlen (z. B. Systemkonto oder ohne Benutzerprofil) – dann dieses Symbol einfach auslassen
$Targets = @("Programs", "Desktop") | ForEach-Object { [Environment]::GetFolderPath($_) } | Where-Object { $_ -and (Test-Path $_) } |
    ForEach-Object { Join-Path $_ "Flexano.lnk" }
foreach ($t in $Targets) {
    $s = $Shell.CreateShortcut($t)
    $s.TargetPath = $VPyw
    $s.Arguments = "-X utf8 -m flexano start"
    $s.WorkingDirectory = $Dir
    $s.IconLocation = $Ico
    $s.Description = "Flexano starten und als Programm öffnen"
    $s.Save()
}
Say "OK Symbol 'Flexano' im Startmenü und auf dem Desktop" "Green"

# 5) Kurz prüfen
& $VPy -X utf8 -m flexano doctor *> $null
Write-Host ""
Say "Fertig! So geht's weiter:" "White"
Say "  * Doppelklick auf 'Flexano' (Desktop oder Startmenü) - öffnet Flexano als eigenes Programm-Fenster"
Say "  * Einrichten (KI-Anbieter, Telegram ...): flexano setup - oder einfach im Dashboard"
Say "  * Alle Befehle: flexano hilfe"
if ($NewPath) { Say "! 'flexano' geht in NEUEN Terminal-Fenstern (dieses kennt ihn schon)." "Yellow" }
Write-Host ""
if (-not (Test-Path (Join-Path $env:USERPROFILE ".flexano\settings.json")) -and [Environment]::UserInteractive -and -not $env:CI -and -not $NoSetup) {
    $a = Read-Host "  Jetzt einrichten? (J/n)"
    if ($a -notmatch "^(n|nein)$") { & $VPy -X utf8 -m flexano setup }
}
