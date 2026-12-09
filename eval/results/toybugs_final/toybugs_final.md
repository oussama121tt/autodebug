# Toybugs : agent gelé (EXPLORATOIRE)

> Analyse **exploratoire ajoutée après le final** (09/12/2026), sans aucune modification de
> l'agent (tag `gel-agent`, F3 = `secours,fenetres`, Qwen3.5-9B Q4_K_M local). Bugs contrôlés
> et synthétiques : ces chiffres ne valent pas pour de vrais bugs. Source :
> `toybugs_eval_final_gel.json` (même dossier) ; script `eval/toybugs_final.py`.

Durée totale : 512.0 s pour 27 cas. IC 95 % de Wilson.

| Ensemble | n | Reproduit (oracle) | Bonne fonction dans le top 5 | Correctif vérifié par reproduction | Correct selon l'oracle (test caché) |
|---|---:|---|---|---|---|
| Tous (27) | 27 | 23/27 [68 ; 94 %] | 27/27 [88 ; 100 %] | 23/27 [68 ; 94 %] | 20/27 [55 ; 87 %] |

**Par difficulté**

| Difficulté | n | Reproduit (oracle) | Bonne fonction dans le top 5 | Correctif vérifié par reproduction | Correct selon l'oracle (test caché) |
|---|---:|---|---|---|---|
| difficile | 12 | 9/12 [47 ; 91 %] | 12/12 [76 ; 100 %] | 9/12 [47 ; 91 %] | 7/12 [32 ; 81 %] |
| simple | 15 | 14/15 [70 ; 99 %] | 15/15 [80 ; 100 %] | 14/15 [70 ; 99 %] | 13/15 [62 ; 96 %] |

**Par famille** (effectifs de 1 à 3 : purement descriptif)

| Famille | n | Reproduit (oracle) | Bonne fonction dans le top 5 | Correctif vérifié par reproduction | Correct selon l'oracle (test caché) |
|---|---:|---|---|---|---|
| API mal utilisée | 2 | 1/2 [9 ; 91 %] | 2/2 [34 ; 100 %] | 1/2 [9 ; 91 %] | 1/2 [9 ; 91 %] |
| None ou vide | 3 | 3/3 [44 ; 100 %] | 3/3 [44 ; 100 %] | 3/3 [44 ; 100 %] | 2/3 [21 ; 94 %] |
| borne | 3 | 3/3 [44 ; 100 %] | 3/3 [44 ; 100 %] | 3/3 [44 ; 100 %] | 3/3 [44 ; 100 %] |
| condition | 2 | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] |
| constante ou calcul | 3 | 3/3 [44 ; 100 %] | 3/3 [44 ; 100 %] | 3/3 [44 ; 100 %] | 3/3 [44 ; 100 %] |
| exception inattendue | 2 | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 1/2 [9 ; 91 %] |
| flottants ou dates | 2 | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] |
| gestion d'erreur | 2 | 0/2 [0 ; 66 %] | 2/2 [34 ; 100 %] | 0/2 [0 ; 66 %] | 0/2 [0 ; 66 %] |
| mauvaise valeur de retour | 2 | 1/2 [9 ; 91 %] | 2/2 [34 ; 100 %] | 1/2 [9 ; 91 %] | 1/2 [9 ; 91 %] |
| texte/encodage/regex | 2 | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] |
| types et conversions | 2 | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 1/2 [9 ; 91 %] |
| état mutable | 2 | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] | 2/2 [34 ; 100 %] |

**Comparaison avec les versions antérieures (avant le gel, 23/11/2026)** : comptes seuls,
pour situer ; seuls les chiffres ci-dessus sont ceux de l'agent gelé.

| Version | F3 | Reproduit | Top 5 | Vérifié | Oracle |
|---|---|---:|---:|---:|---:|
| **agent gelé (09/12)** | secours,fenetres | 23 | 27 | 23 | 20 |
| `toybugs_eval_9b_27_apres.json` | True | 23 | 27 | 20 | 18 |
| `toybugs_eval_9b_27_avant.json` | False | 23 | 27 | 22 | 20 |
| `toybugs_eval_9b_27_f3_aucune.json` | aucune | 23 | 24 | 23 | 20 |
| `toybugs_eval_9b_27_f3_aucune_bis.json` | aucune | 23 | 24 | 22 | 19 |
| `toybugs_eval_9b_27_f3_fenetres.json` | fenetres | 23 | 24 | 22 | 19 |
| `toybugs_eval_9b_27_f3_repro.json` | repro | 23 | 23 | 21 | 19 |
| `toybugs_eval_9b_27_f3_secours.json` | secours | 23 | 27 | 22 | 19 |

**Détail par cas**

| Cas | Famille | Difficulté | Reproduit | Rang | Vérifié | Oracle |
|---|---|---|---|---:|---|---|
| bug_api_json | API mal utilisée | difficile | non | 2 | non | non |
| bug_api_query | API mal utilisée | simple | oui | 2 | oui | oui |
| bug_borne_preview | borne | simple | oui | 2 | oui | oui |
| bug_borne_window | borne | difficile | oui | 3 | oui | oui |
| bug_calcul_weight | constante ou calcul | difficile | oui | 2 | oui | oui |
| bug_condition_acl | condition | difficile | oui | 2 | oui | oui |
| bug_condition_shipping | condition | simple | oui | 1 | oui | oui |
| bug_constante_discount | constante ou calcul | simple | oui | 2 | oui | oui |
| bug_dates_month | flottants ou dates | difficile | oui | 1 | oui | oui |
| bug_encodage_export | texte/encodage/regex | difficile | oui | 2 | oui | oui |
| bug_erreur_json | gestion d'erreur | simple | non | 2 | non | non |
| bug_erreur_timeout | gestion d'erreur | difficile | non | 2 | non | non |
| bug_exception_config | exception inattendue | difficile | oui | 2 | oui | non |
| bug_exception_ratio | exception inattendue | simple | oui | 2 | oui | oui |
| bug_float_rounding | flottants ou dates | simple | oui | 2 | oui | oui |
| bug_mutable_defaults | état mutable | difficile | oui | 2 | oui | oui |
| bug_mutable_notes | état mutable | simple | oui | 2 | oui | oui |
| bug_none_initials | None ou vide | simple | oui | 2 | oui | oui |
| bug_none_name | None ou vide | simple | oui | 2 | oui | oui |
| bug_none_price | None ou vide | difficile | oui | 2 | oui | non |
| bug_pagination | borne | simple | oui | 1 | oui | oui |
| bug_regex_highlight | texte/encodage/regex | simple | oui | 2 | oui | oui |
| bug_retour_email | mauvaise valeur de retour | simple | oui | 2 | oui | oui |
| bug_retour_scan | mauvaise valeur de retour | difficile | non | 1 | non | non |
| bug_types_cents | types et conversions | difficile | oui | 1 | oui | oui |
| bug_types_quantity | types et conversions | simple | oui | 2 | oui | non |
| bug_units_kib | constante ou calcul | simple | oui | 1 | oui | oui |
