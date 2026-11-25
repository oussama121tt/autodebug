# Localisation BM25 v1/v4 sur les 400 paires minées

Date : 2026-11-25T10:36:02+00:00. Source des paires : `eval/sets/mined_pairs.jsonl` (SHA-256 `acfaa08f187fbb5f5280394421c42fea09a5726b68a4b2e6088d4d24145f23b9`).

Requête = titre + corps de l'issue ; cible = fichiers `.py` hors tests de la PR ; clones légers supprimés après usage. v1 laisse les tests dans le corpus BM25, v4 les exclut.

Paires au checkpoint : 400 / 400 — mesurées : **399**, exclues : 1, restantes : 0.

## Agrégat

| Variante | n | Acc@1 | IC 95 % | Acc@5 | IC 95 % | MRR | IC 95 % |
|---|---:|---:|---|---:|---|---:|---|
| v1 — tests dans le corpus | 399 | 0.5915 | [0.5439 ; 0.6391] | 0.8221 | [0.7845 ; 0.8571] | 0.6914 | [0.6542 ; 0.7289] |
| v4 — tests exclus | 399 | 0.5890 | [0.5439 ; 0.6341] | 0.8221 | [0.7845 ; 0.8596] | 0.6892 | [0.6527 ; 0.7257] |

## Comparaison v1 / v4 (paires appariées)

| Métrique | v1 seul | v4 seul | Test |
|---|---:|---:|---|
| Acc@1 | 9 | 8 | McNemar exact, p = 1.0000 |
| Acc@5 | 3 | 3 | McNemar exact, p = 1.0000 |
| MRR | n/d | n/d | Δ (v4 - v1) = -0.0022, IC 95 % apparié [-0.0136 ; 0.0095] |

## Ventilation par nombre de fichiers `.py` de la PR

| Fichiers | n | v1 Acc@1 | v1 Acc@5 | v1 MRR | v4 Acc@1 | v4 Acc@5 | v4 MRR |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 147 | 0.5646 | 0.7891 | 0.6656 | 0.5714 | 0.7891 | 0.6676 |
| 2-5 | 177 | 0.6215 | 0.8249 | 0.7087 | 0.5932 | 0.8249 | 0.6936 |
| ≥ 6 | 75 | 0.5733 | 0.8800 | 0.7010 | 0.6133 | 0.8800 | 0.7209 |

## Temps et exclusions

Durée cumulée des paires mesurées : 6668.0 s ; médiane 5.3 s par paire (indexation v1 + v4 comprise).

| Paire | Dépôt | Raison |
|---|---|---|
| `mjarlund/agentd#issue-48` | mjarlund/agentd | dépôt introuvable sur GitHub (« Repository not found ») |

## Limites

- Localisation au niveau **fichier** seulement ; un fichier correct mais un symbole faux compte comme réussi.
- BM25 lexical : une issue qui ne reprend pas les identifiants du code peut échouer sans que le dépôt soit en cause.
- Les paires sont récentes (392 issues sur 400 datent de novembre 2026) : biais temporel connu, aucune inférence sur l'évolution des dépôts.
- Les trois paires dont le dépôt est introuvable ou trop gros sont exclues, jamais comptées comme échecs.
