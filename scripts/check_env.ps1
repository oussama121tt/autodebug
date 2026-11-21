# check_env.ps1 - verifie la machine pour autodebug (Windows natif).
# Usage :  powershell -ExecutionPolicy Bypass -File scripts\check_env.ps1 [-NoGpuExpected]
#   -NoGpuExpected : absence de GPU NVIDIA attendue (machine temporaire) -> AVERTISSEMENT au lieu d'ECHEC.
# Code de sortie : 0 si aucun ECHEC, 1 sinon.

param(
    [switch]$NoGpuExpected
)

$ErrorActionPreference = "Continue"
$script:Fails = 0
$script:Warns = 0
# Pilote minimal deduit du binaire llama.cpp epingle dans assets.lock (nom : llama-cpp-cuda<M>.<m>-bin).
# CUDA 13.x exige un pilote >= 580 ; CUDA 12.8 exige >= 570. Autre version ou lock illisible : 0 = inconnu (AVERT).
$RepoRoot = Split-Path -Parent $PSScriptRoot
$RequiredDriverMajor = 0
$RequiredCuda = "inconnu"
$lockPath = Join-Path $RepoRoot "assets.lock"
try {
    $lock = Get-Content -Raw -Encoding UTF8 -Path $lockPath | ConvertFrom-Json
    $bin = $lock.actifs | Where-Object { $_.nom -like "llama-cpp-cuda*" } | Select-Object -First 1
    if ($bin -and $bin.nom -match 'cuda(\d+)\.(\d+)') {
        $cudaMajor = [int]$Matches[1]
        $cudaMinor = [int]$Matches[2]
        $RequiredCuda = "$cudaMajor.$cudaMinor"
        if ($cudaMajor -ge 13) { $RequiredDriverMajor = 580 }
        elseif ($cudaMajor -eq 12 -and $cudaMinor -ge 8) { $RequiredDriverMajor = 570 }
    }
} catch {
    $RequiredCuda = "assets.lock illisible"
}
$MinFreeGbFail = 5
$MinFreeGbWarn = 30

function Write-Check {
    param([string]$Status, [string]$Name, [string]$Detail)
    $line = "[{0}] {1} - {2}" -f $Status, $Name, $Detail
    Write-Host $line
    if ($Status -eq "ECHEC") { $script:Fails++ }
    if ($Status -eq "AVERT") { $script:Warns++ }
}

function Write-Fix {
    param([string]$Text)
    Write-Host ("        -> " + $Text) -ForegroundColor Yellow
}

# ---------- 1. Materiel et systeme (informatif) ----------
Write-Host "== Materiel et systeme ==" -ForegroundColor Cyan
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
Write-Host ("OS      : {0} (build {1})" -f $os.Caption, $os.BuildNumber)
Write-Host ("CPU     : {0} ({1} coeurs logiques)" -f $cpu.Name.Trim(), $cpu.NumberOfLogicalProcessors)
Write-Host ("RAM     : {0} Go" -f $ramGb)
$gpus = Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name }
Write-Host ("GPU     : {0}" -f ($gpus -join " ; "))

# ---------- 2. Pilote NVIDIA ----------
Write-Host "== GPU NVIDIA ==" -ForegroundColor Cyan
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if (-not $smi) {
    if ($NoGpuExpected) {
        Write-Check "AVERT" "nvidia-smi" "absent : attendu sur la machine temporaire (pas de GPU NVIDIA)"
    } else {
        Write-Check "ECHEC" "nvidia-smi" "absent : pilote NVIDIA non installe ou GPU absent"
        Write-Fix "Installer le pilote NVIDIA >= $RequiredDriverMajor pour CUDA $RequiredCuda (Game Ready ou Studio) depuis nvidia.com/Download, redemarrer, relancer ce script."
    }
} else {
    $line = (& nvidia-smi --query-gpu=driver_version,name,memory.total --format=csv,noheader 2>$null | Select-Object -First 1)
    if (-not $line) {
        Write-Check "ECHEC" "nvidia-smi" "present mais ne repond pas"
        Write-Fix "Verifier le pilote dans le Gestionnaire de peripheriques, puis relancer nvidia-smi a la main."
    } else {
        $parts = $line.Split(",") | ForEach-Object { $_.Trim() }
        $driver = $parts[0]
        $major = [int]($driver.Split(".")[0])
        if ($RequiredDriverMajor -eq 0) {
            Write-Check "AVERT" "pilote NVIDIA" ("version {0} ; pilote requis inconnu ({1})" -f $driver, $RequiredCuda)
        } elseif ($major -ge $RequiredDriverMajor) {
            Write-Check "OK" "pilote NVIDIA" ("version {0} ({1}, {2}) ; CUDA {3} exige >= {4}" -f $driver, $parts[1], $parts[2], $RequiredCuda, $RequiredDriverMajor)
        } else {
            Write-Check "ECHEC" "pilote NVIDIA" ("version {0} < {1} requis pour CUDA {2} (binaire epingle dans assets.lock)" -f $driver, $RequiredDriverMajor, $RequiredCuda)
            Write-Fix "Mettre a jour le pilote NVIDIA (ADMINISTRATEUR requis) : nvidia.com/Download ou GeForce Experience."
        }
    }
}

# ---------- 3. Python 3.12 ----------
Write-Host "== Python ==" -ForegroundColor Cyan
$py312 = $null
& py -3.12 --version *> $null
if ($LASTEXITCODE -eq 0) { $py312 = (& py -3.12 --version 2>&1 | Out-String).Trim() }
if (-not $py312 -and (Get-Command uv -ErrorAction SilentlyContinue)) {
    # Repli : Python gere par uv (uv python install 3.12) n'est pas vu par le lanceur py.
    $uvPy = (& uv python find 3.12 2>$null | Select-Object -First 1)
    if ($uvPy -and (Test-Path $uvPy)) { $py312 = ("{0} (via uv : {1})" -f (& $uvPy --version 2>&1 | Out-String).Trim(), $uvPy) }
}
if ($py312) {
    Write-Check "OK" "Python 3.12" $py312
} else {
    Write-Check "ECHEC" "Python 3.12" "introuvable (ni 'py -3.12', ni 'uv python find 3.12')"
    Write-Fix "Installer : uv python install 3.12   (ou : winget install -e --id Python.Python.3.12)"
}

# ---------- 4. Git ----------
Write-Host "== Git ==" -ForegroundColor Cyan
$gitVer = (& git --version 2>$null)
if (-not $gitVer) {
    Write-Check "ECHEC" "git" "introuvable"
    Write-Fix "Installer Git : winget install -e --id Git.Git"
} else {
    Write-Check "OK" "git" $gitVer
    $autocrlf = (& git config --get core.autocrlf 2>$null)
    if ($autocrlf -eq "false") {
        Write-Check "OK" "core.autocrlf" "false"
    } else {
        Write-Check "ECHEC" "core.autocrlf" ("valeur '{0}' (attendu : false)" -f $autocrlf)
        Write-Fix "Executer : git config core.autocrlf false   (dans le depot autodebug)"
    }
    $longpaths = (& git config --get core.longpaths 2>$null)
    if ($longpaths -eq "true") {
        Write-Check "OK" "core.longpaths" "true"
    } else {
        Write-Check "ECHEC" "core.longpaths" ("valeur '{0}' (attendu : true)" -f $longpaths)
        Write-Fix "Executer : git config core.longpaths true"
    }
}

# ---------- 5. Chemins longs Windows (cle systeme) ----------
Write-Host "== Systeme ==" -ForegroundColor Cyan
$lp = (Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -ErrorAction SilentlyContinue).LongPathsEnabled
if ($lp -eq 1) {
    Write-Check "OK" "chemins longs Windows" "active"
} else {
    Write-Check "AVERT" "chemins longs Windows" "inactive (le depot Git reste fonctionnel grace a core.longpaths)"
    Write-Fix "ADMINISTRATEUR requis : reg add HKLM\SYSTEM\CurrentControlSet\Control\FileSystem /v LongPathsEnabled /t REG_DWORD /d 1 /f   (puis redemarrer)"
}

# ---------- 6. Podman ----------
Write-Host "== Podman ==" -ForegroundColor Cyan
$podman = Get-Command podman -ErrorAction SilentlyContinue
# Podman n'est requis qu'a partir de T4 (bac a sable) : en mode machine temporaire, son absence est un avertissement.
$podmanMissing = if ($NoGpuExpected) { "AVERT" } else { "ECHEC" }
if (-not $podman) {
    Write-Check $podmanMissing "podman" "introuvable (requis a partir de T4, pas avant)"
    Write-Fix "ADMINISTRATEUR probablement requis : winget install -e --id RedHat.Podman-Desktop   (verifier l'identifiant avec : winget search podman)"
} else {
    $pv = (& podman --version 2>$null)
    Write-Check "OK" "podman" $pv
    $info = (& podman info --format "{{.Host.Arch}}" 2>$null)
    if ($LASTEXITCODE -eq 0 -and $info) {
        Write-Check "OK" "machine Podman" ("demarree (architecture {0})" -f $info)
    } else {
        Write-Check $podmanMissing "machine Podman" "ne repond pas"
        Write-Fix "Ouvrir Podman Desktop et demarrer la machine, ou : podman machine start"
    }
}

# ---------- 7. Espace disque ----------
Write-Host "== Disque ==" -ForegroundColor Cyan
$root = Split-Path -Qualifier (Resolve-Path ".").Path
$drive = Get-PSDrive -Name $root.TrimEnd(":") -ErrorAction SilentlyContinue
if ($drive) {
    $freeGb = [math]::Round($drive.Free / 1GB, 1)
    if ($freeGb -lt $MinFreeGbFail) {
        Write-Check "ECHEC" "espace libre sur $root" ("{0} Go (minimum {1} Go)" -f $freeGb, $MinFreeGbFail)
        Write-Fix "Liberer de l'espace : les modeles GGUF et les images de test en demandent plusieurs Go."
    } elseif ($freeGb -lt $MinFreeGbWarn) {
        Write-Check "AVERT" "espace libre sur $root" ("{0} Go (recommande : {1} Go ou plus)" -f $freeGb, $MinFreeGbWarn)
        Write-Fix "Les modeles (plusieurs Go) et les images Podman risquent de ne pas tenir."
    } else {
        Write-Check "OK" "espace libre sur $root" ("{0} Go" -f $freeGb)
    }
} else {
    Write-Check "AVERT" "espace libre" "lecteur non detecte"
}

# ---------- 8. Stockage hors OneDrive ----------
Write-Host "== Stockage ==" -ForegroundColor Cyan
$dataDir = [Environment]::GetEnvironmentVariable("AUTODEBUG_DATA_DIR", "Process")
if (-not $dataDir) {
    $envLocal = Join-Path $RepoRoot ".env.local"
    if (Test-Path $envLocal) {
        $m = Select-String -Path $envLocal -Pattern '^\s*AUTODEBUG_DATA_DIR\s*=\s*(.+?)\s*$' | Select-Object -First 1
        if ($m) { $dataDir = $m.Matches[0].Groups[1].Value.Trim('"', "'") }
    }
}
if (-not $dataDir) { $dataDir = Join-Path $RepoRoot "data" }
$venvDir = [Environment]::GetEnvironmentVariable("UV_PROJECT_ENVIRONMENT", "Process")
if (-not $venvDir) { $venvDir = [Environment]::GetEnvironmentVariable("UV_PROJECT_ENVIRONMENT", "User") }
if (-not $venvDir) { $venvDir = Join-Path $RepoRoot ".venv" }
Write-Host ("Donnees : {0}" -f $dataDir)
Write-Host ("Venv    : {0}" -f $venvDir)
# Avertissement seulement si le depot est dans OneDrive ET que le processus OneDrive tourne vraiment
# (un dossier OneDrive sans synchronisation active ne synchronise rien).
if ($RepoRoot -match '(?i)onedrive') {
    $odRunning = [bool](Get-Process -Name OneDrive -ErrorAction SilentlyContinue)
    if (-not $odRunning) {
        Write-Check "OK" "stockage" "depot dans OneDrive, mais le processus OneDrive ne tourne pas (pas de synchronisation)"
    } elseif (($dataDir -match '(?i)onedrive') -or ($venvDir -match '(?i)onedrive')) {
        Write-Check "AVERT" "stockage" "OneDrive tourne et synchronise le depot ; donnees ou venv aussi (modeles et venv synchronises)"
        Write-Fix "Desactiver la synchronisation du dossier, ou regler AUTODEBUG_DATA_DIR et UV_PROJECT_ENVIRONMENT hors de OneDrive."
    } else {
        Write-Check "AVERT" "stockage" "OneDrive tourne et synchronise le depot (donnees et venv hors de OneDrive)"
        Write-Fix "Desactiver la synchronisation du dossier pour eviter les conflits sur les fichiers Git."
    }
}

# ---------- Resume ----------
Write-Host ""
if ($NoGpuExpected) { Write-Host "Mode : machine temporaire (absence de GPU tolree)." -ForegroundColor Cyan }
Write-Host ("Resultat : {0} echec(s), {1} avertissement(s)." -f $script:Fails, $script:Warns)
if ($script:Fails -gt 0) { exit 1 }
exit 0
