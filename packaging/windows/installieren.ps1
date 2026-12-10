# Richtet LocalSteno fuer den angemeldeten Benutzer ein (ohne Administratorrechte).
# Nur ASCII: Windows PowerShell 5.1 liest Dateien ohne BOM als ANSI.
param(
    [ValidateSet('fragen', 'ja', 'nein')][string]$Cuda = 'fragen',
    [string]$VenvPfad = (Join-Path $env:LOCALAPPDATA 'LocalSteno\venv'),
    [switch]$OhneVerknuepfungen,
    [switch]$OhneRueckfragen
)
$ErrorActionPreference = 'Stop'
$wurzel = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$daten = Join-Path $env:LOCALAPPDATA 'LocalSteno'

$sprache = "$env:LOCALSTENO_SPRACHE"
if ($sprache -notin @('de', 'en')) {
    $datei = Join-Path $daten 'sprache.txt'
    if (Test-Path $datei) { $sprache = (Get-Content $datei -TotalCount 1).Trim() }
}
if ($sprache -notin @('de', 'en')) { $sprache = if ((Get-UICulture).TwoLetterISOLanguageName -eq 'de') { 'de' } else { 'en' } }
function T([string]$de, [string]$en) { if ($sprache -eq 'de') { $de } else { $en } }
function Ende([string]$text) { Write-Host "$(T 'Abbruch:' 'Aborted:') $text" -ForegroundColor Red; exit 1 }
function Aufruf([string]$programm, [string[]]$werte, [string]$wozu) {
    & $programm @werte
    if ($LASTEXITCODE -ne 0) { Ende "$wozu $(T 'ist gescheitert' 'failed') (Code $LASTEXITCODE)." }
}

Write-Host (T '1/4 Python-Umgebung' '1/4 Python environment')
$python = $null
foreach ($v in '3.12', '3.13', '3.11', '3.14') {
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        $alt = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        $pfad = & py.exe "-$v-64" -c 'import sys; print(sys.executable)' 2>$null
        $rc = $LASTEXITCODE; $ErrorActionPreference = $alt
        if ($rc -eq 0 -and $pfad) { $python = "$pfad".Trim(); break }
    }
}
if (-not $python) {
    Ende (T 'Python 3.11 bis 3.14 (64 Bit) fehlt. Bitte von https://www.python.org/downloads/windows/ installieren und dieses Skript erneut starten.' 'Python 3.11 to 3.14 (64-bit) is missing. Please install it from https://www.python.org/downloads/windows/ and run this script again.')
}
$venvPython = Join-Path $VenvPfad 'Scripts\python.exe'
Aufruf $python @('-m', 'venv', $VenvPfad) (T 'Das Anlegen der Python-Umgebung' 'Creating the Python environment')
Aufruf $venvPython @('-m', 'pip', 'install', '--upgrade', 'pip') (T 'Das Aktualisieren von pip' 'Updating pip')
Aufruf $venvPython @('-m', 'pip', 'install', '--only-binary=:all:', '-r', (Join-Path $wurzel 'requirements-windows.txt')) (T 'Das Laden der Pakete' 'Downloading the packages')

Write-Host (T '2/4 Grafikkarte' '2/4 Graphics card')
if ($Cuda -eq 'fragen') {
    $Cuda = 'nein'
    if ((Get-Command nvidia-smi.exe -ErrorAction SilentlyContinue) -and -not $OhneRueckfragen) {
        $a = Read-Host (T 'NVIDIA-Karte gefunden. Beschleunigung laden (ueber 1 GB, NVIDIA-Lizenz)? [j/N]' 'NVIDIA card found. Download acceleration (over 1 GB, NVIDIA license)? [y/N]')
        if ($a -match '^[jJyY]') { $Cuda = 'ja' }
    }
}
if ($Cuda -eq 'ja') {
    Aufruf $venvPython @('-m', 'pip', 'install', '--only-binary=:all:', '-r', (Join-Path $wurzel 'requirements-cuda.txt')) (T 'Das Laden der NVIDIA-Pakete' 'Downloading the NVIDIA packages')
} else { Write-Host (T 'Ohne NVIDIA-Pakete, gerechnet wird auf dem Prozessor.' 'Without NVIDIA packages, computing on the processor.') }

Write-Host (T '3/4 Selbstpruefung' '3/4 Self-check')
$env:TRANSKRIPT_STARTWEICHE = '1'
$env:PYTHONIOENCODING = 'utf-8'
Aufruf $venvPython @((Join-Path $wurzel 'pruefen.py')) (T 'Die Selbstpruefung' 'The self-check')

Write-Host (T '4/4 Startmenue' '4/4 Start menu')
if (-not $OhneVerknuepfungen) {
    $symbole = Join-Path $daten 'symbole'
    Aufruf $venvPython @((Join-Path $wurzel 'packaging\symbole.py'), $symbole) (T 'Das Zeichnen der Symbole' 'Drawing the icons')
    $menue = Join-Path ([Environment]::GetFolderPath('Programs')) 'LocalSteno'
    New-Item -ItemType Directory -Force -Path $menue | Out-Null
    $shell = New-Object -ComObject WScript.Shell
    foreach ($e in @(@('Live-Transkription', 'transkript_gui.py', 'Transkription.ico'), @('Diktat', 'diktat\diktat.py', 'Diktat.ico'))) {
        $lnk = $shell.CreateShortcut((Join-Path $menue ($e[0] + '.lnk')))
        $lnk.TargetPath = Join-Path $VenvPfad 'Scripts\pythonw.exe'
        $lnk.Arguments = '"' + (Join-Path $wurzel $e[1]) + '"'
        $lnk.WorkingDirectory = $wurzel
        $lnk.IconLocation = (Join-Path $symbole $e[2]) + ',0'
        $lnk.Save()
    }
    Write-Host "$(T 'Verknuepfungen:' 'Shortcuts:') $menue"
}
Write-Host (T 'Fertig. Der Programmordner darf nicht verschoben werden; sonst dieses Skript erneut starten.' 'Done. Do not move the program folder; otherwise run this script again.') -ForegroundColor Green
exit 0
