# Kit d'évaluation des explications (mission E)

Comparer en aveugle la fiche RootCause produite par A1 avec celle de la version de référence
(même modèle, **un seul appel**, entrée = issue + top 5 des fonctions, **sans preuves
d'exécution**). Les sorties de référence sont produites plus tard par l'autre agent dans
`eval/results/baseline_explain/` ; ce dossier ne contient aucune sortie de référence réelle.

## Chaîne

1. `build_kit.py` lit les rapports A1 (`a1.cause`, `a1.candidats`) et les explications de
   référence, joint l'issue et le patch via `eval.swe_harness.load_task`, tire l'ordre A/B avec
   la graine 42, et écrit dans un dossier de sortie :
   - `paires.jsonl` : fiches anonymisées + issue + patch + cinq candidats ;
   - `mapping.json` : **séparé**, seul lien A/B → A1/référence, jamais joint aux fiches ;
   - `taches/<instance_id>.html` : une feuille par tâche, autonome et hors ligne ;
   - `grille.md`, `index.html`, `manifeste.json` (empreintes, effectifs, ignorés).
2. L'annotateur ouvre les pages HTML, note les quatre critères de 1 à 5, choisit une préférence
   A / B / égalité et exporte un CSV par fiche. Le patch de référence est visible pour lui,
   jamais pour l'agent.
3. `score.py` désanonymise via `mapping.json`, calcule moyennes + IC 95 %, Wilcoxon apparié sur
   `A1 − référence`, kappa de Cohen pondéré entre annotateurs, kappa annotateur / juge quand le
   juge existe, et préférence globale.

## Commandes

```powershell
# Construction (exemple sur dev_easy pour un test ; ne pas lancer sur final avant la fin des 80 tâches)
.venv/Scripts/python.exe eval/explain_eval/build_kit.py --set dev_easy `
  --baseline-dir eval/results/baseline_explain --out-dir data/explain_eval_test/output

# Scoring (mapping lu au côté de paires.jsonl)
.venv/Scripts/python.exe eval/explain_eval/score.py `
  --paires data/explain_eval_test/output/paires.jsonl `
  --csv data/explain_eval_test/annotations/*.csv `
  --sortie data/explain_eval_test/scoring

# Ajouter les notes du juge quand elles existeront
.venv/Scripts/python.exe eval/explain_eval/score.py ... --juge chemin/notes_juge.jsonl

# Test fonctionnel hors ligne (fixtures factices, non publiable)
.venv/Scripts/python.exe eval/explain_eval/selftest.py
```

Le juge LLM accepte soit un CSV au même format que `annoter.html`, soit un JSONL
`{"instance_id", "notes": {"A_cause", "B_cause", ...}, "preference"}`. Tant qu'il est absent,
l'accord humain / juge est **non mesuré**.

## Garanties

- Ordre A/B tiré au hasard (graine 42) ; même mise en forme pour les deux fiches ; aucun
  marqueur de provenance toléré dans une fiche (le build échoue s'il en détecte un).
- `mapping.json` n'est jamais copié dans les pages HTML ni dans les CSV d'annotation.
- Les seules entrées de l'agent évalué sont l'issue et le top 5 des fonctions : ni
  `test_patch`, ni `FAIL_TO_PASS` / `PASS_TO_PASS`, ni résultat de run.
- Le patch de référence n'est ouvert qu'à l'annotateur, au scoring local et, depuis le
  25/11/2026, au juge LLM qui note après coup (écart : `docs/analyse_prevue.md` § 6 ; prompt
  figé `juge_prompt.md`).
- Statistiques en Python pur : ni scipy ni GPU ne sont nécessaires.

## État

Test fonctionnel effectué sur `dev_easy` uniquement, avec explications de référence et
annotations **factices** générées par `selftest.py`. Aucune mesure de qualité publiée. Le kit
sera lancé sur `final` une fois les 80 tâches terminées et les explications de référence réelles
déposées dans `eval/results/baseline_explain/`.
