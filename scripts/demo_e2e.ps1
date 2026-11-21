# demo_e2e.ps1 - rejoue le pipeline complet sur un bug jouet.
# Usage :
#   powershell -ExecutionPolicy Bypass -File scripts\demo_e2e.ps1 [-Case bug_units_kib]
#   powershell -ExecutionPolicy Bypass -File scripts\demo_e2e.ps1 -Case bug_units_kib -Replay
# -Replay : rejoue les réponses du journal JSONL (<AUTODEBUG_DATA_DIR>\logs\e2e_<cas>.jsonl) sans LLM.
# Fichier volontairement ASCII (Windows PowerShell 5.1 lit mal l'UTF-8 sans BOM).

param(
    [string]$Case = "bug_units_kib",
    [switch]$Replay
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# uv : binaire 'uv' si présent, sinon 'python -m uv' (ce poste n'a pas de binaire uv dans le PATH).
$uv = "uv"
$uvPre = @()
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { $uv = "python"; $uvPre = @("-m", "uv") }
# Dossier des données (AUTODEBUG_DATA_DIR via .env.local, lu par autodebug.config).
$dataDir = (& $uv @uvPre run python -c "from autodebug.config import DATA_DIR; print(DATA_DIR)" | Select-Object -Last 1).Trim()
$caseDir = Join-Path $root "tests\fixtures\toybugs\$Case"
if (-not (Test-Path $caseDir)) {
    Write-Host "Cas inconnu : $Case" -ForegroundColor Red
    exit 2
}

$clock = [Diagnostics.Stopwatch]::StartNew()
if ($Replay) {
    $journal = Join-Path $dataDir "logs\e2e_$Case.jsonl"
    if (-not (Test-Path $journal)) {
        Write-Host "Journal absent : $journal (lancer une fois la démo en direct)." -ForegroundColor Yellow
        exit 1
    }
    Write-Host "== Rejeu depuis le journal (aucun appel LLM) : $journal" -ForegroundColor Cyan
    & $uv @uvPre run autodebug e2e $caseDir --replay $journal
} else {
    $health = $null
    try { $health = Invoke-RestMethod "http://127.0.0.1:8080/health" -TimeoutSec 3 } catch { }
    if (-not $health) {
        Write-Host "Serveur LLM absent sur 127.0.0.1:8080. Le lancer dans une autre fenêtre :" -ForegroundColor Yellow
        Write-Host "  $dataDir\tools\llama-cpp\llama-server.exe -m $dataDir\llm\Qwen3.5-2B-Q4_K_M.gguf -c 8192 -t 4 --port 8080"
        Write-Host "Ou rejouer sans LLM : scripts\demo_e2e.ps1 -Case $Case -Replay"
        exit 1
    }
    Write-Host "== Pipeline en direct sur $Case" -ForegroundColor Cyan
    & $uv @uvPre run autodebug e2e $caseDir --journal (Join-Path $dataDir "logs\e2e_$Case.jsonl")
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Host ""
Write-Host ("Duree totale : {0:N1} s" -f $clock.Elapsed.TotalSeconds)
