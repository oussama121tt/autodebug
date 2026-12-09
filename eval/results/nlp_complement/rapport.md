# Pré-traitement et embeddings de mots pour la localisation (EXPLORATOIRE)

> **Exploratoire, sans règle de succès** : c'est une étude comparative, ajoutée le 09/12/2026 pour
> couvrir les semaines 2 (pré-traitement) et 3 (embeddings de mots) du cours. Elle ne touche ni à
> l'agent gelé (`gel-agent`) ni à aucun résultat existant ; elle ne change pas la configuration de
> l'agent. CPU seulement.
> Chiffres : `eval/results/nlp_complement/resultats.json` ; tableaux :
> `eval/results/nlp_complement/tableaux.md` ; scripts : `eval/nlp_complement/`.

## Données et protocole

- **Ensemble** : `loc200` (figé ; 199 tâches mesurées, 1 exclue pour taille comme dans la mesure
  d'origine). Vérité : fichiers `.py` non-test modifiés par le patch de référence (niveau fichier,
  199 tâches) et, pour le niveau fonction, le symbole le plus interne (fonction, méthode, classe)
  qui contient chaque ligne modifiée (198 tâches ; une seule ne touche que du code de niveau module).
- **Extraction** (`extraire.py`, environnement principal) : clone au commit de base, index
  `RepoIndex(exclude_tests=True)` de l'agent gelé, appelé sans modification (réglage v4). Le rang
  v4 recalculé est **identique au rang publié pour 199/199 tâches**, et la référence recalculée dans
  l'environnement séparé l'est aussi (**199/199**). Le patch et les tests ne sont jamais écrits dans
  l'extrait.
- **Référence** : BM25 v4 (`bm25s`, documents = nom du symbole compté deux fois + signature,
  docstring et code ; identifiants découpés en snake_case et CamelCase par la fonction de l'agent).
- **Pré-traitement**, appliqué à l'issue **et** aux symboles : (a) mots vides anglais retirés
  (liste NLTK, 198 mots) ; (b) stemming Porter ; (c) lemmatisation WordNet (nom puis verbe) ;
  (d) mots vides + lemmatisation + Porter.
- **Embeddings** : Word2Vec skip-gram et FastText (n-grammes de 3 à 6) entraînés ici, dimension 100,
  fenêtre 5, 5 époques, `min_count` 2. Corpus : une phrase par symbole distinct des dépôts de loc200
  (nom, signature, docstring, commentaires et identifiants du code, découpés), soit **235 407
  phrases, 34,4 millions de mots, 85 501 mots de vocabulaire**. Ni issue, ni patch, ni tests.
  GloVe 6B 100d pré-entraîné (Wikipedia 2014 + Gigaword 5, 400 000 mots). Vecteur d'un symbole et de
  l'issue : moyenne des vecteurs de mots pondérée TF-IDF (IDF sur les symboles de la tâche) ;
  classement par cosinus. Fusion **RRF** (k = 60) de BM25 v4 et du meilleur embedding (Word2Vec,
  choisi sur le MRR fichier).
- **Métriques** : Acc@1, Acc@5, MRR ; IC 95 % bootstrap (10 000 tirages, graine 42) ; McNemar exact
  bilatéral sur Acc@5 contre la référence, sans correction pour comparaisons multiples (8 tests par
  niveau).

## Résultats

**Niveau fichier (199 tâches)**

| Méthode | Acc@1 | Acc@5 | MRR | McNemar Acc@5 (réf. seule / var. seule, p) |
|---|---|---|---|---|
| BM25 v4 (référence) | 0,412 [0,347 ; 0,482] | 0,744 [0,683 ; 0,804] | 0,563 [0,510 ; 0,617] | — |
| (a) + mots vides retirés | 0,457 [0,392 ; 0,528] | 0,794 [0,734 ; 0,849] | 0,604 [0,552 ; 0,656] | 5 / 15, p = 0,041 |
| (b) + stemming Porter | 0,407 [0,342 ; 0,472] | 0,759 [0,699 ; 0,814] | 0,562 [0,509 ; 0,615] | 5 / 8, p = 0,581 |
| (c) + lemmatisation WordNet | 0,422 [0,352 ; 0,492] | 0,754 [0,694 ; 0,814] | 0,566 [0,512 ; 0,622] | 7 / 9, p = 0,804 |
| (d) mots vides + lemmes + Porter | 0,452 [0,382 ; 0,523] | 0,799 [0,744 ; 0,854] | 0,607 [0,555 ; 0,659] | 5 / 16, p = 0,027 |
| Word2Vec skip-gram (code) | 0,251 [0,191 ; 0,312] | 0,513 [0,442 ; 0,583] | 0,379 [0,326 ; 0,434] | 56 / 10, p < 0,001 |
| FastText (code) | 0,246 [0,186 ; 0,306] | 0,523 [0,452 ; 0,593] | 0,378 [0,325 ; 0,431] | 56 / 12, p < 0,001 |
| GloVe 6B 100d (pré-entraîné) | 0,201 [0,146 ; 0,256] | 0,513 [0,442 ; 0,583] | 0,337 [0,287 ; 0,388] | 58 / 12, p < 0,001 |
| RRF BM25 + Word2Vec | 0,286 [0,226 ; 0,352] | 0,603 [0,538 ; 0,673] | 0,433 [0,380 ; 0,487] | 36 / 8, p < 0,001 |

**Niveau fonction (198 tâches)**

| Méthode | Acc@1 | Acc@5 | MRR | McNemar Acc@5 (réf. seule / var. seule, p) |
|---|---|---|---|---|
| BM25 v4 (référence) | 0,242 [0,182 ; 0,303] | 0,490 [0,424 ; 0,561] | 0,350 [0,297 ; 0,405] | — |
| (a) + mots vides retirés | 0,258 [0,197 ; 0,318] | 0,515 [0,444 ; 0,581] | 0,372 [0,319 ; 0,428] | 6 / 11, p = 0,332 |
| (b) + stemming Porter | 0,253 [0,192 ; 0,313] | 0,495 [0,424 ; 0,561] | 0,359 [0,305 ; 0,415] | 7 / 8, p = 1,000 |
| (c) + lemmatisation WordNet | 0,242 [0,182 ; 0,303] | 0,490 [0,419 ; 0,561] | 0,347 [0,294 ; 0,402] | 9 / 9, p = 1,000 |
| (d) mots vides + lemmes + Porter | 0,258 [0,197 ; 0,318] | 0,515 [0,444 ; 0,586] | 0,381 [0,327 ; 0,435] | 10 / 15, p = 0,424 |
| Word2Vec skip-gram (code) | 0,111 [0,071 ; 0,157] | 0,237 [0,177 ; 0,298] | 0,185 [0,143 ; 0,230] | 61 / 11, p < 0,001 |
| FastText (code) | 0,091 [0,056 ; 0,131] | 0,227 [0,172 ; 0,288] | 0,164 [0,126 ; 0,207] | 62 / 10, p < 0,001 |
| GloVe 6B 100d (pré-entraîné) | 0,066 [0,035 ; 0,101] | 0,172 [0,121 ; 0,227] | 0,133 [0,099 ; 0,171] | 69 / 6, p < 0,001 |
| RRF BM25 + Word2Vec | 0,131 [0,086 ; 0,182] | 0,353 [0,288 ; 0,424] | 0,237 [0,192 ; 0,284] | 40 / 13, p < 0,001 |

**Tokens avant / après** (découpage de l'agent, puis variante)

| Entrée | Référence | (a) mots vides | (b) Porter | (c) lemmes | (d) les trois |
|---|---|---|---|---|---|
| `getUserNames` | getusernames get user names | getusernames get user names | getusernam get user name | getusernames get user name | getusernam get user name |
| `parse_http_response` | parse_http_response parse http response | (inchangé) | parse_http_respons pars http respons | (inchangé) | parse_http_respons pars http respons |
| `HTTPServerError timed out while connecting` | httpservererror http server error timed out while connecting | … error timed connecting | … error time out while connect | … error time out while connect | … error time connect |

**Cinq plus proches voisins**

| Mot | Word2Vec (code) | FastText (code) | GloVe |
|---|---|---|---|
| parse | return, from, exprstr, match, 773803 | parsestr, parseutc, arse, parses, parseopt | parsing, parsed, decipher, enumerate, summarize |
| timeout | touchtime, settimeout, recvtimeout, gettimeout, retries | wtimeout, ctimeout, recvtimeout, idletimeout, timeouts | timeouts, intermission, buzzer, halftime, time-out |
| encode | decode, utf, encoded, urlsafe, altchars | aencode, decode, encoded, encodebytes, bencode | encoded, encodes, encoding, decode, synthesize |
| request | response, getresponse, requests, connectionstate, reshdr | vrequest, xmlhttprequest, badrequest, reques, putrequest | requested, requests, refused, requesting, permission |
| thread | threading, iothread, wpool, heartbeater, daemon | threadnum, threadport, threadid, threading, threadpool | threads, strands, weave, yarn, needle |

**Hors vocabulaire** (sous-mots des 199 issues, 51 152 occurrences) : **9,3 %** absents de GloVe,
**4,4 %** absents de Word2Vec. FastText leur donne quand même un vecteur, à partir de leurs
n-grammes. Côté code, **67 % des 110 682 mots** du vocabulaire du corpus sont absents de GloVe
(exemples : `abspath`, `argparse`, `argv`, `asarray`, `astype`, `asyncio`, `attrs`).

## Interprétation

- **Le pré-traitement aide un peu, surtout les mots vides.** Retirer les mots vides anglais gagne
  5 points d'Acc@5 au niveau fichier (0,744 → 0,794 ; 15 tâches gagnées contre 5 perdues,
  p = 0,041) ; avec lemmes et Porter en plus, 0,799 (p = 0,027). Ces p ne sont pas corrigés pour les
  8 comparaisons ; avec une correction de Bonferroni (seuil 0,05 / 8 ≈ 0,006), aucun ne serait
  retenu. Au niveau fonction, les écarts sont plus petits et non significatifs. Stemming et
  lemmatisation seuls ne changent presque rien : le découpage des identifiants donne déjà des mots
  courts, et une issue décrit souvent le symptôme avec les mots mêmes du code.
- **Les embeddings statiques moyens font nettement moins bien que BM25.** Word2Vec, FastText et
  GloVe perdent 22 à 24 points d'Acc@5 au niveau fichier et 25 à 32 au niveau fonction ; la fusion
  RRF avec BM25 dégrade aussi la référence. La moyenne de vecteurs efface les mots rares et
  discriminants (noms de fonctions, de modules, messages d'erreur) que BM25 exploite précisément.
- **Les voisins montrent ce que capture chaque modèle.** GloVe, entraîné sur du texte général,
  confond les sens (`timeout` → *halftime*, `thread` → *yarn*) et ignore deux tiers du vocabulaire du
  code. Word2Vec sur le code apprend des associations d'usage (`encode` → *decode*, *utf* ;
  `request` → *response*), mais aussi du bruit syntaxique (`parse` → *return*, *from*). FastText
  regroupe par forme (`timeout` → *wtimeout*, *recvtimeout*) et n'a jamais de mot hors vocabulaire.
- **Lien avec le projet** : cela soutient le choix d'une localisation lexicale (BM25) pour l'agent ;
  une recherche dense utile demanderait des embeddings contextuels de code, pas une moyenne de
  vecteurs statiques. L'agent gelé n'est pas modifié : retirer les mots vides serait un changement
  à évaluer sur un nouvel ensemble, pas sur loc200 déjà lu.

## Limites

- Exploratoire et a posteriori ; pas de règle de succès ; McNemar non corrigé.
- Corpus d'entraînement petit pour Word2Vec et FastText (34 millions de mots, 157 dépôts), 5 époques
  seulement, aucun réglage des hyperparamètres.
- Représentation naïve : moyenne pondérée de vecteurs statiques, sans ordre ni contexte ; ce n'est
  pas la meilleure façon d'utiliser des embeddings pour la recherche.
- GloVe est en anglais général et sans casse ; les identifiants sont découpés avant la recherche.
- Les embeddings sont entraînés sur le code des dépôts évalués (sans issue, ni patch, ni tests) :
  c'est un cadre transductif, favorable aux embeddings, et pourtant ils restent en dessous.
- Niveau fonction : vérité approchée par le symbole le plus interne contenant chaque ligne modifiée.

## Environnement, versions et licences

Environnement séparé `data/nlp_complement/venv` (hors Git), Python 3.12.10 :

| Composant | Version | Licence |
|---|---|---|
| nltk (Porter, WordNetLemmatizer, liste de mots vides) | 3.10.4 | Apache 2.0 |
| données NLTK `stopwords`, `wordnet`, `omw-1.4` | nltk_data (09/12/2026) | WordNet 3.0 : licence Princeton (permissive) ; autres : voir nltk_data |
| gensim (Word2Vec, FastText, téléchargeur) | 4.4.0 | LGPL 2.1 |
| bm25s | 0.3.16 (même version que l'agent) | MIT |
| numpy / scipy | 2.5.5 / 1.18.1 | BSD 3 clauses |
| GloVe 6B 100d (`glove-wiki-gigaword-100`, 128 Mo) | Stanford NLP | ODC-PDDL 1.0 (domaine public) |

Commandes (depuis la racine) :

```
.venv/Scripts/python -u -m eval.nlp_complement.extraire >> data/nlp_complement/extraction.log
data/nlp_complement/venv/Scripts/python -m eval.nlp_complement.experience
data/nlp_complement/venv/Scripts/python -m eval.nlp_complement.tableaux > eval/results/nlp_complement/tableaux.md
```

Durées : extraction environ 25 min (199 tâches, 157 clones), expérience 8 min (CPU).
