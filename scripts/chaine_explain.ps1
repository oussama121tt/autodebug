# Chaîne explications : référence (9B) -> kit A/B -> juge gpt-oss-20b -> score.
# S'arrête à la première erreur. Lancée dans sa propre fenêtre, détachée de la session Claude Code :
#   Start-Process powershell -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-NoExit','-File','scripts\chaine_explain.ps1'
# Journaux (data/e4/) : chaine_explain.log (étapes horodatées), baseline_explain.log, build_kit.log,
# juge_explain.log, score_explain.log, llama_9b_explain.log, llama_gptoss.log.
# Ne change ni prompt, ni réglage du juge (température 0, graine 42, coupes), ni protocole.
# Chaque étape reprend où elle s'était arrêtée (fichiers faits sautés).

$ErrorActionPreference = 'Stop'
$Racine = Split-Path -Parent $PSScriptRoot
Set-Location $Racine
$Py = Join-Path $Racine '.venv\Scripts\python.exe'
$Serveur = Join-Path $Racine 'data\tools\llama-cpp\llama-server.exe'
$Journaux = Join-Path $Racine 'data\e4'
$Chaine = Join-Path $Journaux 'chaine_explain.log'
$Kit = 'eval\results\explain'
$Utf8 = New-Object System.Text.UTF8Encoding($false)
$env:PYTHONIOENCODING = 'utf-8'
$script:ProcServeur = $null

# Options communes de llama-server (celles de l'évaluation) ; gpt-oss-20b (12 Go) ne tient pas
# entier en VRAM (8 Go) : experts MoE de 10 couches sur le CPU, contexte 20 480, un seul slot
# (essai du 09/12 : 7,6 Go de VRAM, invite de 6 263 tokens traitée en 23 s).
$Commun = @('-ngl', '99', '--flash-attn', 'on', '-ctk', 'q8_0', '-ctv', 'q8_0', '--port', '8080', '--host', '127.0.0.1')
$Args9b = @('-m', 'data\llm\Qwen3.5-9B-Q4_K_M.gguf', '-c', '32768') + $Commun
$ArgsJuge = @('-m', 'data\llm\gpt-oss-20b-MXFP4.gguf', '-c', '20480', '-np', '1', '-ncmoe', '10') + $Commun

function Write-Etape([string]$Texte) {
    $ligne = "{0} {1}`r`n" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Texte
    [System.IO.File]::AppendAllText($Chaine, $ligne, $Utf8)
    Write-Host $ligne.TrimEnd()
}

function Stop-Serveur {
    if ($script:ProcServeur -and -not $script:ProcServeur.HasExited) {
        Stop-Process -Id $script:ProcServeur.Id -Force
        $script:ProcServeur.WaitForExit()
        Write-Etape "llama-server arrêté (PID $($script:ProcServeur.Id))"
    }
    $script:ProcServeur = $null
}

function Stop-Chaine([string]$Raison, [int]$Code) {
    Write-Etape "ERREUR : $Raison ; chaîne arrêtée (code $Code)"
    Stop-Serveur
    exit $Code
}

function Start-Serveur([string]$Nom, [string[]]$Arguments, [string]$Journal) {
    if (Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue) {
        Stop-Chaine "port 8080 déjà occupé avant le démarrage de $Nom" 10
    }
    $err = Join-Path $Journaux $Journal
    $script:ProcServeur = Start-Process $Serveur -ArgumentList $Arguments -RedirectStandardError $err `
        -RedirectStandardOutput "$err.out" -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 150; $i++) {
        Start-Sleep -Seconds 2
        if ($script:ProcServeur.HasExited) { Stop-Chaine "llama-server ($Nom) s'est arrêté au chargement (voir $Journal)" 11 }
        try {
            if ((Invoke-RestMethod 'http://127.0.0.1:8080/health' -TimeoutSec 3).status -eq 'ok') {
                Write-Etape "llama-server $Nom prêt (PID $($script:ProcServeur.Id), $($i * 2 + 2) s)"
                return
            }
        } catch {}
    }
    Stop-Chaine "llama-server ($Nom) pas prêt après 300 s" 12
}

function Invoke-Etape([string]$Nom, [string]$Arguments, [string]$Journal) {
    $chemin = Join-Path $Journaux $Journal
    Write-Etape "DEBUT $Nom ($Arguments) -> $Journal"
    [System.IO.File]::AppendAllText($chemin, ("=== chaine_explain {0} : {1} ===`r`n" -f (Get-Date -Format 'dd/MM HH:mm'), $Nom), $Utf8)
    # cmd.exe pour la redirection (octets UTF-8 tels quels) ; chemins sans espace, pas de guillemets.
    & cmd.exe /d /c "$Py -u $Arguments >> $chemin 2>&1"
    $rc = $LASTEXITCODE
    if ($rc -ne 0) { Stop-Chaine "$Nom : code de sortie $rc" $rc }
    Write-Etape "FIN $Nom (code 0)"
}

function Test-Python([string]$Nom, [string]$Code) {
    $sortie = $Code | & $Py - 2>&1
    $rc = $LASTEXITCODE
    foreach ($l in $sortie) { Write-Etape "  controle $Nom : $l" }
    if ($rc -ne 0) { Stop-Chaine "contrôle $Nom non satisfait" $rc }
}

try {
    Write-Etape "=== chaine_explain lancée (PID $PID) ==="

    # 1. Explications de référence (9B, un appel par tâche du final).
    Start-Serveur '9B' $Args9b 'llama_9b_explain.log'
    Invoke-Etape 'explications de référence' '-m eval.explain_eval.baseline_explain' 'baseline_explain.log'
    Stop-Serveur
    Test-Python 'référence' @'
from pathlib import Path
import collections, sys
lignes = [l.split("\t", 1) for l in Path("eval/results/baseline_explain/etat.log").read_text(encoding="utf-8").splitlines() if l.strip()]
c = collections.Counter("faite" if e == "faite" else ("ignoree" if e.startswith("ignor") else "erreur") for _, e in lignes)
print(dict(c), "sur", len(lignes))
for i, e in lignes:
    if e != "faite" and not e.startswith("ignor"):
        print("  ", i, e[:150])
sys.exit(0 if c["erreur"] == 0 and c["faite"] > 0 else 4)
'@

    # 2. Kit A/B anonymisé (graine 42).
    Invoke-Etape 'kit A/B' "eval\explain_eval\build_kit.py --set final --baseline-dir eval\results\baseline_explain --out-dir $Kit" 'build_kit.log'
    Test-Python 'kit' @'
import json, sys
from pathlib import Path
p = [json.loads(l) for l in Path("eval/results/explain/paires.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
tailles = sorted(len(json.dumps(x, ensure_ascii=False)) for x in p)
print(f"{len(p)} paires ; taille max d'une paire : {tailles[-1] if tailles else 0} caractères")
sys.exit(0 if p else 5)
'@

    # 3. Juge gpt-oss-20b (lit paires.jsonl, jamais mapping.json).
    Start-Serveur 'gpt-oss-20b' $ArgsJuge 'llama_gptoss.log'
    Invoke-Etape 'juge gpt-oss-20b' "eval\explain_eval\juge.py --paires $Kit\paires.jsonl --sortie $Kit" 'juge_explain.log'
    Stop-Serveur
    Test-Python 'juge' @'
import json, sys
from pathlib import Path
d = Path("eval/results/explain")
p = {json.loads(l)["instance_id"] for l in (d / "paires.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
n = {json.loads(l)["instance_id"] for l in (d / "notes_juge.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
print(f"paires notées : {len(n & p)}/{len(p)} ; non notées : {sorted(p - n)}")
sys.exit(0 if p <= n else 6)
'@

    # 4. Score (notes du juge passées en --csv, sans annotations humaines : docs/REPRISE.md).
    Invoke-Etape 'score' "eval\explain_eval\score.py --paires $Kit\paires.jsonl --csv $Kit\notes_juge.csv --sortie $Kit\score" 'score_explain.log'
    Write-Etape "=== chaine_explain terminée sans erreur ==="
}
finally {
    Stop-Serveur
}
