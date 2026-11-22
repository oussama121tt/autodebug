# llama-server.ps1 - lance llama-server sur le GPU avec le réglage retenu par modèle (N2).
# Usage :  powershell -ExecutionPolicy Bypass -File scripts\llama-server.ps1 -Model 9b [-Port 8080]
#   -Model 2b | 9b | 35b
# Réglages mesurés (llama-bench, RTX 5050 8 Go, 16 Go RAM) : voir docs/avancement.md, section N2.
#   2b  : -ngl 99 (tout sur le GPU), contexte 8192.
#   9b  : -ngl 99 (tout sur le GPU), contexte 32768.
#   35b : -ngl 99 -ncmoe 24 (experts MoE de 24 couches sur le CPU), contexte 32768. RAM saturée :
#         les mesures montrent du swap (RAM libre < 600 Mo) ; ncmoe 16 descend à 5,7 t/s en génération.
# Flash attention on, cache KV q8_0 (K et V) pour tous les modèles.
# ASCII uniquement (Windows PowerShell 5.1).

param(
    [Parameter(Mandatory = $true)][ValidateSet("2b", "9b", "35b")][string]$Model,
    [int]$Port = 8080,
    [int]$Ctx = 0,
    [switch]$Metrics,  # expose /metrics (vitesse reelle, lue par l'interface graphique)
    [string]$DataDir = ""  # dossier de donnees ; vide = resolu par autodebug.config (via uv)
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if ($DataDir) {
    $dataDir = $DataDir
} else {
    $uv = "uv"
    $uvPre = @()
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { $uv = "python"; $uvPre = @("-m", "uv") }
    $dataDir = (& $uv @uvPre run python -c "from autodebug.config import DATA_DIR; print(DATA_DIR)" | Select-Object -Last 1).Trim()
}

$bin = Join-Path $dataDir "tools\llama-cpp\llama-server.exe"
$files = @{
    "2b"  = "llm\Qwen3.5-2B-Q4_K_M.gguf"
    "9b"  = "llm\Qwen3.5-9B-Q4_K_M.gguf"
    "35b" = "llm\Qwen3.6-35B-A3B-UD-IQ3_XXS.gguf"
}
# Nom distinct de $Ctx : PowerShell ignore la casse, $ctx ecraserait le parametre [int]$Ctx.
$ctxByModel = @{ "2b" = 8192; "9b" = 32768; "35b" = 32768 }
if ($Ctx -gt 0) { $ctxByModel[$Model] = $Ctx }
$gguf = Join-Path $dataDir $files[$Model]
if (-not (Test-Path $bin)) { Write-Host "llama-server absent : $bin (lancer fetch_assets)" -ForegroundColor Red; exit 2 }
if (-not (Test-Path $gguf)) { Write-Host "Modele absent : $gguf (lancer fetch_assets --groupe n2)" -ForegroundColor Red; exit 2 }

$args_ = @("-m", $gguf,"-c", $ctxByModel[$Model], "-ngl", "99", "--flash-attn", "on",
           "-ctk", "q8_0", "-ctv", "q8_0", "--port", $Port, "--host", "127.0.0.1")
if ($Model -eq "35b") { $args_ += @("-ncmoe", "24") }
if ($Metrics) { $args_ += @("--metrics") }

Write-Host ("== llama-server {0} sur 127.0.0.1:{1} (contexte {2})" -f $Model, $Port, $ctxByModel[$Model]) -ForegroundColor Cyan
& $bin @args_
