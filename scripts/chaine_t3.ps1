# Chaîne T3' : génération (seuil disque 50 Go) -> jugement 9B -> t3_stats.
# S'arrête à la première erreur. Lancée dans sa propre fenêtre, détachée de la session Claude Code :
#   Start-Process powershell -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-NoExit','-File','scripts\chaine_t3.ps1'
# Journaux (data/e4/) : chaine_t3.log (étapes horodatées), t3_gen.log, t3_juge.log, t3_stats.log.
# Ne change ni prompt, ni réglage, ni protocole : appelle seulement eval.t3_eval et eval.t3_stats.

$ErrorActionPreference = 'Stop'
$Racine = Split-Path -Parent $PSScriptRoot
Set-Location $Racine
$Py = Join-Path $Racine '.venv\Scripts\python.exe'
$Journaux = Join-Path $Racine 'data\e4'
$Chaine = Join-Path $Journaux 'chaine_t3.log'
$Utf8 = New-Object System.Text.UTF8Encoding($false)
$env:PYTHONIOENCODING = 'utf-8'
$env:T3_DISQUE_MIN_GO = '50'

function Write-Etape([string]$Texte, [string]$Fichier = $Chaine) {
    $ligne = "{0} {1}`r`n" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Texte
    [System.IO.File]::AppendAllText($Fichier, $ligne, $Utf8)
    Write-Host $ligne.TrimEnd()
}

function Invoke-Etape([string]$Nom, [string]$Arguments, [string]$Journal) {
    $chemin = Join-Path $Journaux $Journal
    Write-Etape "DEBUT $Nom ($Arguments) -> $Journal"
    [System.IO.File]::AppendAllText($chemin, ("=== chaine_t3 {0} : {1} ===`r`n" -f (Get-Date -Format 'dd/MM HH:mm'), $Nom), $Utf8)
    # cmd.exe pour la redirection : octets UTF-8 recopiés tels quels, stdout et stderr ajoutés.
    # (chemins sans espace : pas de guillemets, que cmd /c retirerait mal)
    & cmd.exe /d /c "$Py -u $Arguments >> $chemin 2>&1"
    $rc = $LASTEXITCODE
    if ($rc -ne 0) {
        Write-Etape "ERREUR $Nom : code de sortie $rc ; chaîne arrêtée"
        exit $rc
    }
    Write-Etape "FIN $Nom (code 0)"
}

function Test-Generations {
    # Avant de juger : 39 tâches par modèle, aucune erreur d'infrastructure à examiner.
    $code = @'
import json, sys
from pathlib import Path
sys.path.insert(0, ".")
from eval.t3_eval import taches_dev_easy
taches = set(taches_dev_easy())
attendu = len(taches)
bon = True
for m in ("2b", "2b-lora", "9b"):
    lignes = [json.loads(l) for l in Path(f"data/t3_eval/{m}/generations.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    ids = [r["instance_id"] for r in lignes]
    infra = [r["instance_id"] for r in lignes if "infra" in r]
    print(f"{m}: {len(set(ids))}/{attendu} taches, {len(ids) - len(set(ids))} doublons, infra={infra}")
    bon &= set(ids) == taches and len(ids) == len(set(ids)) and not infra
sys.exit(0 if bon else 3)
'@
    $sortie = $code | & $Py - 2>&1
    $rc = $LASTEXITCODE
    foreach ($l in $sortie) { Write-Etape "  controle : $l" }
    if ($rc -ne 0) {
        Write-Etape "ARRET avant le jugement : générations incomplètes ou erreurs d'infrastructure à examiner (code $rc)"
        exit $rc
    }
}

Write-Etape "=== chaine_t3 lancée (PID $PID, T3_DISQUE_MIN_GO=$env:T3_DISQUE_MIN_GO) ==="
Invoke-Etape 'generation' '-m eval.t3_eval generer' 't3_gen.log'
Test-Generations
Invoke-Etape 'jugement 9B' '-m eval.t3_eval juger' 't3_juge.log'
Invoke-Etape 't3_stats' '-m eval.t3_stats' 't3_stats.log'
Write-Etape "=== chaine_t3 terminée sans erreur ==="
