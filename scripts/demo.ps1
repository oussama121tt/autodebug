# demo.ps1 - rejoue la demo hors ligne : indexation d'un depot puis recherche a partir d'une issue reelle.
# Prerequis (une fois, avec reseau) : uv run python -m scripts.prepare_demo
# Usage : powershell -ExecutionPolicy Bypass -File scripts\demo.ps1
# Fichier volontairement ASCII (Windows PowerShell 5.1 lit mal l'UTF-8 sans BOM).

$ErrorActionPreference = "Stop"
# Sortie UTF-8 pour les accents affiches par Python.
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$repo = Join-Path $root "data\demo\urllib3"
$issue = Get-ChildItem (Join-Path $root "data\demo") -Filter "issue_*.txt" -ErrorAction SilentlyContinue |
    Select-Object -First 1

if (-not (Test-Path (Join-Path $repo ".git")) -or -not $issue) {
    Write-Host "Donnees de demo absentes. Lancer une fois, avec reseau :" -ForegroundColor Yellow
    Write-Host "  uv run python -m scripts.prepare_demo"
    exit 1
}

$uv = "uv"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { $uv = "$env:USERPROFILE\.local\bin\uv.exe" }

$clock = [Diagnostics.Stopwatch]::StartNew()
Write-Host "== 1. Indexation du depot (hors ligne)" -ForegroundColor Cyan
& $uv run autodebug index $repo
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "== 2. Recherche a partir de l'issue : $($issue.Name)" -ForegroundColor Cyan
& $uv run autodebug search $repo --file $issue.FullName -k 10 --exclude-tests
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host ("Duree totale : {0:N1} s (objectif : moins de 120 s)" -f $clock.Elapsed.TotalSeconds)
