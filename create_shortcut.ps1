# Create desktop shortcut - double-click to launch as a desktop app window
# Run:  powershell -ExecutionPolicy Bypass -File .\create_shortcut.ps1

$ErrorActionPreference = "Stop"

# ---- Locate project ----
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Launcher = Join-Path $ProjectDir "launcher.py"
$Python = "F:\py1\pythonw.exe"

if (-not (Test-Path $Python)) {
    $sys = python -c "import sys; print(sys.executable)" 2>$null
    if ($sys) { $Python = $sys -replace "python\.exe$", "pythonw.exe" }
}
if (-not (Test-Path $Launcher)) {
    Write-Error "launcher.py not found: $Launcher"
    exit 1
}

# ---- Desktop path ----
$Desktop = [Environment]::GetFolderPath("Desktop")
$LinkPath = Join-Path $Desktop "AttentionManager.lnk"

# ---- Kill old shortcut ----
if (Test-Path $LinkPath) { Remove-Item $LinkPath -Force }

# ---- Create .lnk ----
$Wsh = New-Object -ComObject WScript.Shell
$Link = $Wsh.CreateShortcut($LinkPath)
$Link.TargetPath       = $Python
$Link.Arguments       = "`"$Launcher`""
$Link.WorkingDirectory = $ProjectDir
$Link.WindowStyle      = 1
$Link.Description      = "Attention Manager - Pomodoro & Video Search"
$Link.Save()

Write-Host "[OK] Shortcut created: $LinkPath"
Write-Host "     Target : $Python"
Write-Host "     Args   : `"$Launcher`""
Write-Host "     CWD    : $ProjectDir"
Write-Host ""
Write-Host "     Double-click the desktop icon to launch!"
