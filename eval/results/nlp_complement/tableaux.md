
**Niveau fichier** (199 tâches)

| Méthode | Acc@1 | Acc@5 | MRR | McNemar Acc@5 (réf. seule / var. seule, p) |
|---|---|---|---|---|
| BM25 v4 (référence) | 0,412 [0,347 ; 0,482] | 0,744 [0,683 ; 0,804] | 0,563 [0,510 ; 0,617] | — |
| (a) + mots vides retirés | 0,457 [0,392 ; 0,528] | 0,794 [0,734 ; 0,849] | 0,604 [0,552 ; 0,656] | 5 / 15, p = 0,041 |
| (b) + stemming Porter | 0,407 [0,342 ; 0,472] | 0,759 [0,699 ; 0,814] | 0,562 [0,509 ; 0,615] | 5 / 8, p = 0,581 |
| (c) + lemmatisation WordNet | 0,422 [0,352 ; 0,492] | 0,754 [0,694 ; 0,814] | 0,566 [0,512 ; 0,622] | 7 / 9, p = 0,804 |
| (d) mots vides + lemmes + Porter | 0,452 [0,382 ; 0,523] | 0,799 [0,744 ; 0,854] | 0,607 [0,555 ; 0,659] | 5 / 16, p = 0,027 |
| Word2Vec skip-gram (code) | 0,251 [0,191 ; 0,312] | 0,513 [0,442 ; 0,583] | 0,379 [0,326 ; 0,434] | 56 / 10, p = 0,000 |
| FastText (code) | 0,246 [0,186 ; 0,306] | 0,523 [0,452 ; 0,593] | 0,378 [0,325 ; 0,431] | 56 / 12, p = 0,000 |
| GloVe 6B 100d (pré-entraîné) | 0,201 [0,146 ; 0,256] | 0,513 [0,442 ; 0,583] | 0,337 [0,287 ; 0,388] | 58 / 12, p = 0,000 |
| RRF BM25 + Word2Vec skip-gram (code) | 0,286 [0,226 ; 0,352] | 0,603 [0,538 ; 0,673] | 0,433 [0,380 ; 0,487] | 36 / 8, p = 0,000 |

**Niveau fonction** (198 tâches)

| Méthode | Acc@1 | Acc@5 | MRR | McNemar Acc@5 (réf. seule / var. seule, p) |
|---|---|---|---|---|
| BM25 v4 (référence) | 0,242 [0,182 ; 0,303] | 0,490 [0,424 ; 0,561] | 0,350 [0,297 ; 0,405] | — |
| (a) + mots vides retirés | 0,258 [0,197 ; 0,318] | 0,515 [0,444 ; 0,581] | 0,372 [0,319 ; 0,428] | 6 / 11, p = 0,332 |
| (b) + stemming Porter | 0,253 [0,192 ; 0,313] | 0,495 [0,424 ; 0,561] | 0,359 [0,305 ; 0,415] | 7 / 8, p = 1,000 |
| (c) + lemmatisation WordNet | 0,242 [0,182 ; 0,303] | 0,490 [0,419 ; 0,561] | 0,347 [0,294 ; 0,402] | 9 / 9, p = 1,000 |
| (d) mots vides + lemmes + Porter | 0,258 [0,197 ; 0,318] | 0,515 [0,444 ; 0,586] | 0,381 [0,327 ; 0,435] | 10 / 15, p = 0,424 |
| Word2Vec skip-gram (code) | 0,111 [0,071 ; 0,157] | 0,237 [0,177 ; 0,298] | 0,185 [0,143 ; 0,230] | 61 / 11, p = 0,000 |
| FastText (code) | 0,091 [0,056 ; 0,131] | 0,227 [0,172 ; 0,288] | 0,164 [0,126 ; 0,207] | 62 / 10, p = 0,000 |
| GloVe 6B 100d (pré-entraîné) | 0,066 [0,035 ; 0,101] | 0,172 [0,121 ; 0,227] | 0,133 [0,099 ; 0,171] | 69 / 6, p = 0,000 |
| RRF BM25 + Word2Vec skip-gram (code) | 0,131 [0,086 ; 0,182] | 0,353 [0,288 ; 0,424] | 0,237 [0,192 ; 0,284] | 40 / 13, p = 0,000 |

**Tokens avant / après**

| Entrée | BM25 v4 (référence) | (a) + mots vides retirés | (b) + stemming Porter | (c) + lemmatisation WordNet | (d) mots vides + lemmes + Porter |
|---|---|---|---|---|---|
| `getUserNames` | `getusernames get user names` | `getusernames get user names` | `getusernam get user name` | `getusernames get user name` | `getusernam get user name` |
| `parse_http_response` | `parse_http_response parse http response` | `parse_http_response parse http response` | `parse_http_respons pars http respons` | `parse_http_response parse http response` | `parse_http_respons pars http respons` |
| `HTTPServerError timed out while connecting` | `httpservererror http server error timed out while connecting` | `httpservererror http server error timed connecting` | `httpservererror http server error time out while connect` | `httpservererror http server error time out while connect` | `httpservererror http server error time connect` |

**Cinq plus proches voisins**

| Mot | Word2Vec (code) | FastText (code) | GloVe |
|---|---|---|---|
| parse | return, from, exprstr, match, 773803 | parsestr, parseutc, arse, parses, parseopt | parsing, parsed, decipher, enumerate, summarize |
| timeout | touchtime, settimeout, recvtimeout, gettimeout, retries | wtimeout, ctimeout, recvtimeout, idletimeout, timeouts | timeouts, intermission, buzzer, halftime, time-out |
| encode | decode, utf, encoded, urlsafe, altchars | aencode, decode, encoded, encodebytes, bencode | encoded, encodes, encoding, decode, synthesize |
| request | response, getresponse, requests, connectionstate, reshdr | vrequest, xmlhttprequest, badrequest, reques, putrequest | requested, requests, refused, requesting, permission |
| thread | threading, iothread, wpool, heartbeater, daemon | threadnum, threadport, threadid, threading, threadpool | threads, strands, weave, yarn, needle |
