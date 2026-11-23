"""Mine des paires « issue -> correction » depuis GitHub.

Objectif : constituer ``eval/sets/mined_pairs.jsonl`` (300 a 500 paires, au plus 5 par depot),
a partir d'issues fermees par une PR fusionnee, creees **apres le 2026-03-02**, dans des depots
Python absents de tous nos ensembles (6 ensembles figes + ``dev_easy.txt`` + inventaire complet
SWE-rebench).

Le fichier ne contient **aucun code de correction** : depot, commit de base, texte de l'issue,
chemins des fichiers ``.py`` modifies hors tests et nombre de lignes modifiees par fichier.

Garde-fous :
- jeton lu dans ``GITHUB_TOKEN`` (repli : ``gh auth token``, lecture seule) ;
- recherche paginee par curseur ``created:<...>``, sans jamais depasser la limite des 1 000
  resultats d'une requete ;
- respect des limites : quota « search » (30/min) et quotas REST/GraphQL, avec attente et
  reprise ; les 403/429 et 5xx sont reessayes avec repli exponentiel ;
- reprise apres coupure : ``data/pairs/state.json`` (curseur), ``data/pairs/checked.jsonl``
  (PR deja examinees) et ``data/pairs/accepted.jsonl`` (paires acceptees) ; les fichiers de
  travail sont ignores par Git ;
- reserve aux metadonnees : une seule requete de liste de fichiers par PR candidate, aucun
  clone, aucun patch, aucun contenu de fichier.

Usage :
    python -m eval.mine_pairs                 # mine jusqu'a TARGET paires (400)
    python -m eval.mine_pairs --target 350
    python -m eval.mine_pairs --check         # valide et resume le fichier fige
    python -m eval.mine_pairs --reset         # efface l'etat local (ne touche pas au JSONL)
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, deque
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from autodebug.config import DATA_DIR

REPO_ROOT = Path(__file__).resolve().parents[1]
SETS_DIR = REPO_ROOT / "eval" / "sets"
PAIRS_PATH = SETS_DIR / "mined_pairs.jsonl"
WORK_DIR = DATA_DIR / "pairs"
STATE_PATH = WORK_DIR / "state.json"
CHECKED_PATH = WORK_DIR / "checked.jsonl"
ACCEPTED_PATH = WORK_DIR / "accepted.jsonl"

INVENTORY_PATH = DATA_DIR / "inventory_full" / "rebench_full_metadata.parquet"
RAW_TEST_GLOB = "data/raw/nebius__SWE-rebench/data/test-*.parquet"

API = "https://api.github.com"
GRAPHQL_URL = f"{API}/graphql"
USER_AGENT = "autodebug-pairs"

TARGET = 400
MAX_PER_REPO = 5
MIN_WORDS = 30
MIN_ISSUE_DATE = datetime(2026, 3, 3, tzinfo=UTC)  # strictement apres le 2026-03-02
MAX_BODY_CHARS = 20_000
MAX_FILE_PAGES = 3
BATCH_SIZE = 15
SEARCH_PER_PAGE = 100
SEARCH_PER_MINUTE = 28  # marge sous la limite de 30

FEATURE_WORDS = {"feature", "enhancement", "rfc", "proposal", "suggestion"}
FEATURE_TITLE_RE = re.compile(
    r"^\s*(?:"
    r"\[(?:feature|feat|rfc|proposal|enhancement|suggestion)\]"
    r"|(?:feature request|feat|feature|rfc|proposal|enhancement|suggestion)"
    r"(?:\([^)]*\)|\[[^\]]*\])?\s*[:\-\u2013\u2014]"
    r"|(?:add|allow|support|implement|introduce|enable|provide|expose|offer)\b"
    r"|would be (?:nice|great|useful)"
    r"|it would be (?:nice|great|useful|good)"
    r"|please add\b"
    r")",
    re.IGNORECASE,
)
SYMPTOM_RE = re.compile(
    r"\b(?:error|errors|exception|exceptions|traceback|crash(?:es|ed)?|"
    r"fail(?:s|ed|ure|ures)?|broken|bug|incorrect|wrong|unexpected(?:ly)?|regression|"
    r"panic|segfault|hang(?:s|ing)?|freeze(?:s|ing)?|corrupt(?:ed|ion)?|invalid|silently|"
    r"does not work|doesn't work|not working|returns? (?:none|null)|typeerror|valueerror|"
    r"attributeerror|keyerror|importerror|runtimeerror|assertionerror|oserror|"
    r"zerodivisionerror|modulenotfounderror|indexerror|unable to|cannot|can't|not able|"
    r"no longer|does not|doesn't|isn't|aren't|won't|stops?|loses?|missing|omits?|"
    r"ignores?|leak(?:s|ed)?|too slow|slower)\b",
    re.IGNORECASE,
)
TASK_TITLE_RE = re.compile(
    r"^\s*(?:\[[^\]]+\]\s*)?(?:refactor(?:ing)?|chore|docs?|tests?|ci|build|deps|bump|"
    r"upgrade|task)(?:\([^)]*\))?\s*[:\-\u2013\u2014]"
    r"|^\s*(?:\[[^\]]+\]\s*)?can\b[^?]*\?$"
    r"|^\s*[A-Z]?\d+(?:[.\-]\d+)?[\s\-\u2013\u2014:]"
    r"|^\s*[A-Za-z]+[-_]\d+[\s\-\u2013\u2014.:]",
    re.IGNORECASE,
)
TEST_DIRS = {"test", "tests", "testing", "testdata", "test_data", "__tests__"}
RE_SHA = re.compile(r"^[0-9a-f]{40}$")
FROZEN_SETS = (
    "tuning.txt",
    "compare.txt",
    "ablation.txt",
    "final.txt",
    "loc200.txt",
    "synth60.txt",
)


class RateLimited(RuntimeError):
    """Quota epuise et attente impossible dans la fenetre courante."""


def now_utc() -> datetime:
    return datetime.now(UTC)


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


class Journal:
    """Journal append-only, vide sur disque a chaque ligne (reprise apres coupure)."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("a", encoding="utf-8", newline="\n")

    def append(self, payload: dict[str, Any]) -> None:
        self._handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self._handle.flush()
        os.fsync(self._handle.fileno())

    def close(self) -> None:
        self._handle.close()


class GitHub:
    """Client minimal (urllib) avec respect des quotas, reprise et reessais."""

    def __init__(self, token: str):
        self._token = token
        self._search_calls: deque[float] = deque()
        self.rest_remaining: int | None = None
        self.rest_reset: float = 0.0
        self.graphql_remaining: int | None = None
        self.graphql_reset: float = 0.0

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
        }

    def _wait_for_search(self) -> None:
        while self._search_calls and time.time() - self._search_calls[0] > 60:
            self._search_calls.popleft()
        if len(self._search_calls) >= SEARCH_PER_MINUTE:
            wait = 60 - (time.time() - self._search_calls[0]) + 1
            if wait > 0:
                print(f"  quota search : attente {wait:.0f} s", flush=True)
                time.sleep(wait)
        self._search_calls.append(time.time())

    def _note_limits(self, headers: Any, *, graphql: bool) -> None:
        try:
            remaining = int(headers.get("X-RateLimit-Remaining", ""))
            reset = float(headers.get("X-RateLimit-Reset", "") or 0)
        except (TypeError, ValueError):
            return
        if graphql:
            self.graphql_remaining, self.graphql_reset = remaining, reset
            if remaining <= 5 and reset:
                wait = reset - time.time() + 2
                if wait > 0:
                    print(f"  quota GraphQL : attente {wait:.0f} s", flush=True)
                    time.sleep(wait)
        else:
            self.rest_remaining, self.rest_reset = remaining, reset
            if remaining <= 5 and reset:
                wait = reset - time.time() + 2
                if wait > 0:
                    print(f"  quota REST : attente {wait:.0f} s", flush=True)
                    time.sleep(wait)

    def _request(self, url: str, *, data: dict[str, Any] | None = None, graphql: bool = False):
        body = json.dumps(data).encode("utf-8") if data is not None else None
        headers = self._headers()
        if body is not None:
            headers["Content-Type"] = "application/json"
        for attempt in range(6):
            request = urllib.request.Request(url, data=body, headers=headers)
            try:
                with urllib.request.urlopen(request, timeout=90) as response:
                    self._note_limits(response.headers, graphql=graphql)
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as error:
                self._note_limits(error.headers, graphql=graphql)
                payload = error.read().decode("utf-8", errors="replace")
                if error.code in (403, 429):
                    retry_after = error.headers.get("Retry-After")
                    remaining = error.headers.get("X-RateLimit-Remaining")
                    reset = error.headers.get("X-RateLimit-Reset")
                    if remaining == "0" and reset:
                        wait = max(1.0, float(reset) - time.time() + 2)
                    else:
                        wait = (
                            float(retry_after) if retry_after else min(60.0 * (attempt + 1), 300.0)
                        )
                    print(f"  limite atteinte ({error.code}) : attente {wait:.0f} s", flush=True)
                    time.sleep(wait)
                    continue
                if error.code >= 500 and attempt < 5:
                    wait = min(5.0 * (2**attempt), 120.0)
                    print(f"  erreur {error.code} : nouvel essai dans {wait:.0f} s", flush=True)
                    time.sleep(wait)
                    continue
                raise RuntimeError(f"HTTP {error.code} sur {url}: {payload[:300]}") from error
            except (
                TimeoutError,
                urllib.error.URLError,
                http.client.HTTPException,
                ConnectionError,
                OSError,
            ) as error:
                if attempt < 5:
                    wait = min(5.0 * (2**attempt), 120.0)
                    print(f"  reseau ({error}) : nouvel essai dans {wait:.0f} s", flush=True)
                    time.sleep(wait)
                    continue
                raise
        raise RateLimited(f"quota toujours epuise pour {url}")

    def search_prs(self, query: str) -> list[dict[str, Any]]:
        self._wait_for_search()
        url = f"{API}/search/issues?" + urllib.parse.urlencode(
            {"q": query, "sort": "created", "order": "desc", "per_page": SEARCH_PER_PAGE}
        )
        payload = self._request(url)
        return payload.get("items") or []

    def graphql(self, query: str) -> dict[str, Any]:
        payload = self._request(GRAPHQL_URL, data={"query": query}, graphql=True)
        if payload.get("errors"):
            incomplete = any(
                (error.get("type") or "") not in {"NOT_FOUND", "FORBIDDEN"}
                for error in payload["errors"]
            )
            if incomplete and not payload.get("data"):
                raise RuntimeError(f"GraphQL: {str(payload['errors'])[:300]}")
        return payload.get("data") or {}

    def pr_files(self, repo: str, number: int) -> tuple[list[dict[str, Any]], bool]:
        """Liste des fichiers modifies ; ``True`` si la liste a ete tronquee."""
        files: list[dict[str, Any]] = []
        for page in range(1, MAX_FILE_PAGES + 1):
            url = f"{API}/repos/{repo}/pulls/{number}/files?" + urllib.parse.urlencode(
                {"per_page": 100, "page": page}
            )
            batch = self._request(url)
            files.extend(batch)
            if len(batch) < 100:
                return files, False
        return files, True


def token_from_environment() -> tuple[str, str]:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token, "GITHUB_TOKEN"
    try:
        result = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, check=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError(
            "GITHUB_TOKEN absent et `gh auth token` indisponible : exportez un jeton en lecture."
        ) from error
    token = result.stdout.strip()
    if not token:
        raise RuntimeError("GITHUB_TOKEN absent et `gh auth token` vide.")
    return token, "gh auth token"


def repo_from_instance(instance_id: str) -> str | None:
    if "-" not in instance_id or "__" not in instance_id:
        return None
    head, _, tail = instance_id.rpartition("-")
    if not head or not tail.isdigit():
        return None
    return head.replace("__", "/")


def load_excluded_repos() -> tuple[set[str], dict[str, int]]:
    """Union des depots de tous nos ensembles ; compte par source (lecture seule)."""
    repos: set[str] = set()
    sources: dict[str, int] = {}

    def add(repo: str | None) -> None:
        if repo:
            repos.add(repo)

    for name in (*FROZEN_SETS, "dev_easy.txt"):
        path = SETS_DIR / name
        if not path.exists():
            continue
        ids = path.read_text(encoding="utf-8").split()
        set_repos = {repo_from_instance(instance_id) for instance_id in ids} - {None}
        for repo in set_repos:
            add(repo)
        sources[name] = len(set_repos)

    if INVENTORY_PATH.exists():
        import pyarrow.parquet as pq

        table = pq.read_table(INVENTORY_PATH, columns=["repo"])
        before = len(repos)
        for repo in table.column("repo").to_pylist():
            add(repo)
        sources["inventaire_complet_eligible"] = len(repos) - before
    else:
        sources["inventaire_complet_eligible"] = -1  # signale l'absence du fichier

    raw_paths = sorted(REPO_ROOT.glob(RAW_TEST_GLOB))
    if raw_paths:
        import pyarrow.parquet as pq

        before = len(repos)
        for path in raw_paths:
            table = pq.read_table(path, columns=["repo"])
            for repo in table.column("repo").to_pylist():
                add(repo)
        sources["rebench_split_test_brut"] = len(repos) - before
    else:
        sources["rebench_split_test_brut"] = -1

    return repos, sources


def is_test_path(path: str) -> bool:
    parts = path.split("/")
    if any(part.lower() in TEST_DIRS for part in parts[:-1]):
        return True
    name = parts[-1].lower()
    if name == "conftest.py":
        return True
    return (name.startswith("test_") and name.endswith(".py")) or name.endswith("_test.py")


def is_python_source(path: str) -> bool:
    return path.endswith(".py") and not is_test_path(path)


def word_count(title: str, body: str) -> int:
    return len(re.findall(r"\S+", f"{title}\n{body}"))


def issue_labels(issue: dict[str, Any]) -> list[str]:
    """Etiquettes GraphQL (``nodes``) ou REST (liste)."""
    labels = issue.get("labels") or {}
    if isinstance(labels, dict):
        return [node["name"] for node in labels.get("nodes") or [] if node and node.get("name")]
    return [label["name"] for label in labels if isinstance(label, dict) and label.get("name")]


def is_feature_label(name: str) -> bool:
    tokens = set(re.split(r"[^a-z0-9]+", name.lower()))
    return bool(tokens & FEATURE_WORDS)


def issue_problem_verdict(issue: dict[str, Any]) -> tuple[bool, str]:
    """Heuristique documentee : rejette les demandes de fonctionnalite evidentes."""
    if any(is_feature_label(name) for name in issue_labels(issue)):
        return False, "demande_de_fonctionnalite"
    title = issue.get("title") or ""
    if FEATURE_TITLE_RE.search(title):
        return False, "demande_de_fonctionnalite"
    text = f"{title}\n{issue.get('body') or ''}"
    if TASK_TITLE_RE.search(title):
        return False, "tache_ou_spec"
    if not SYMPTOM_RE.search(text):
        return False, "pas_de_symptome_de_probleme"
    return True, ""


def qualify_issue(issue: dict[str, Any]) -> tuple[bool, str]:
    created = parse_iso(issue.get("createdAt"))
    if created is None or created < MIN_ISSUE_DATE:
        return False, "issue_trop_ancienne"
    if (issue.get("state") or "").upper() != "CLOSED" or not issue.get("closedAt"):
        return False, "issue_non_fermee"
    if (issue.get("stateReason") or "").upper() != "COMPLETED":
        return False, "issue_non_completee"
    if word_count(issue.get("title") or "", issue.get("body") or "") < MIN_WORDS:
        return False, "issue_trop_courte"
    return issue_problem_verdict(issue)


def graphql_query(repos_prs: list[tuple[str, int]]) -> str:
    parts = ["rateLimit { cost remaining resetAt }"]
    for index, (repo, number) in enumerate(repos_prs):
        owner, name = repo.split("/", 1)
        parts.append(
            f"p{index}: repository(owner: {json.dumps(owner)}, name: {json.dumps(name)}) {{"
            f" pullRequest(number: {int(number)}) {{"
            " number baseRefOid merged mergedAt url"
            " closingIssuesReferences(first: 10) { nodes {"
            " number title body createdAt closedAt state stateReason url"
            " labels(first: 10) { nodes { name } }"
            " } } } }"
        )
    return "{" + " ".join(parts) + "}"


def pair_from(
    repo: str,
    pr: dict[str, Any],
    issue: dict[str, Any],
    files: list[dict[str, Any]],
    *,
    truncated: bool,
) -> dict[str, Any]:
    py_files = [item for item in files if is_python_source(item.get("filename") or "")]
    body = issue.get("body") or ""
    return {
        "pair_id": f"{repo}#issue-{issue['number']}",
        "repo": repo,
        "issue_number": int(issue["number"]),
        "issue_url": issue.get("url"),
        "issue_title": issue.get("title") or "",
        "issue_body": body[:MAX_BODY_CHARS],
        "issue_body_truncated": len(body) > MAX_BODY_CHARS,
        "issue_created_at": issue.get("createdAt"),
        "issue_closed_at": issue.get("closedAt"),
        "issue_state_reason": issue.get("stateReason"),
        "issue_labels": sorted(set(issue_labels(issue))),
        "issue_word_count": word_count(issue.get("title") or "", body),
        "pr_number": int(pr["number"]),
        "pr_url": pr.get("url"),
        "pr_merged_at": pr.get("mergedAt"),
        "base_commit": pr.get("baseRefOid"),
        "language": "Python",
        "py_files": [
            {
                "path": item["filename"],
                "additions": int(item.get("additions") or 0),
                "deletions": int(item.get("deletions") or 0),
            }
            for item in py_files
        ],
        "n_py_files": len(py_files),
        "lines_modified": sum(
            int(item.get("additions") or 0) + int(item.get("deletions") or 0) for item in py_files
        ),
        "n_files_total": len(files),
        "files_truncated": truncated,
    }


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"cursor": None, "pages": 0}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def save_state(state: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE_PATH.with_suffix(".tmp")
    temporary.write_bytes((json.dumps(state, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    temporary.replace(STATE_PATH)


def mine(target: int) -> dict[str, Any]:
    token, source = token_from_environment()
    print(f"Jeton : {source}", flush=True)
    excluded, excluded_report = load_excluded_repos()
    print(f"Depots exclus : {len(excluded)}", flush=True)
    for name, value in excluded_report.items():
        print(f"  {name}: {value}", flush=True)

    accepted_by_pair: dict[str, dict[str, Any]] = {}
    for row in read_jsonl(ACCEPTED_PATH):
        accepted_by_pair.setdefault(row["pair_id"], row)
    accepted = list(accepted_by_pair.values())
    checked = read_jsonl(CHECKED_PATH)
    checked_keys = {row["key"] for row in checked}
    checked_keys |= {f"{row['repo']}#{row['pr_number']}" for row in accepted}
    seen_issues = {row.get("issue_url") for row in accepted}
    per_repo: Counter[str] = Counter(row["repo"] for row in accepted)
    state = load_state()
    if state.get("cursor") is None:
        state["cursor"] = iso(now_utc())

    checked_journal = Journal(CHECKED_PATH)
    accepted_journal = Journal(ACCEPTED_PATH)
    checked_rows: list[dict[str, Any]] = list(checked)

    def record_checked(row: dict[str, Any]) -> None:
        checked_journal.append(row)
        checked_rows.append(row)

    client = GitHub(token)
    started = time.time()
    pages = 0
    try:
        while len(accepted) < target:
            cursor = state["cursor"]
            query = f"is:pr is:merged language:Python linked:issue created:<{cursor}"
            print(f"\nRecherche {pages + 1} : {query}", flush=True)
            items = client.search_prs(query)
            if not items:
                print("  plus de resultats ; arret.", flush=True)
                break
            pages += 1
            state["pages"] = int(state.get("pages") or 0) + 1
            candidates: list[tuple[str, int]] = []
            for item in items:
                url = item.get("repository_url") or ""
                if "/repos/" not in url:
                    continue
                repo = url.rsplit("/repos/", 1)[-1]
                number = int(item["number"])
                key = f"{repo}#{number}"
                if not repo or key in checked_keys:
                    continue
                if repo in excluded:
                    continue
                if per_repo[repo] >= MAX_PER_REPO:
                    continue
                candidates.append((repo, number))

            for start in range(0, len(candidates), BATCH_SIZE):
                batch = candidates[start : start + BATCH_SIZE]
                if not batch:
                    continue
                data = client.graphql(graphql_query(batch))
                for index, (repo, number) in enumerate(batch):
                    if len(accepted) >= target:
                        break
                    key = f"{repo}#{number}"
                    node = data.get(f"p{index}") or {}
                    pr = node.get("pullRequest")
                    reason = ""
                    if not pr:
                        reason = "pr_indisponible"
                    elif not pr.get("merged") or not pr.get("mergedAt"):
                        reason = "pr_non_fusionnee"
                    elif not RE_SHA.match(pr.get("baseRefOid") or ""):
                        reason = "commit_de_base_invalide"
                    issues = ((pr or {}).get("closingIssuesReferences") or {}).get("nodes") or []

                    chosen: dict[str, Any] | None = None
                    issue_reasons: list[str] = []
                    if not reason:
                        for issue in sorted(issues, key=lambda item: item.get("createdAt") or ""):
                            ok, why = qualify_issue(issue)
                            if ok:
                                if issue.get("url") in seen_issues:
                                    issue_reasons.append("issue_deja_utilisee")
                                    continue
                                chosen = issue
                                break
                            issue_reasons.append(why)
                        if chosen is None:
                            if not issues:
                                reason = "sans_issue_liee"
                            else:
                                counts = Counter(issue_reasons)
                                ordered = [r for r in issue_reasons if r]
                                reason = (
                                    counts.most_common(1)[0][0]
                                    if counts
                                    else (ordered[0] if ordered else "sans_issue_liee")
                                )

                    if not reason and per_repo[repo] >= MAX_PER_REPO:
                        reason = "plafond_depot"

                    files: list[dict[str, Any]] = []
                    truncated = False
                    if not reason:
                        try:
                            files, truncated = client.pr_files(repo, number)
                        except RuntimeError as error:
                            print(f"  {key}: fichiers indisponibles ({error})", flush=True)
                            reason = "fichiers_indisponibles"
                        if not reason and truncated:
                            reason = "trop_de_fichiers"
                        if not reason and not any(
                            is_python_source(item.get("filename") or "") for item in files
                        ):
                            reason = "sans_py_hors_tests"

                    if reason:
                        record_checked(
                            {
                                "key": key,
                                "repo": repo,
                                "pr": number,
                                "reason": reason,
                                "n_issues": len(issues),
                                "issue_reasons": sorted(set(issue_reasons)),
                                "checked_at": iso(now_utc()),
                            }
                        )
                        checked_keys.add(key)
                        continue

                    assert chosen is not None
                    pair = pair_from(repo, pr, chosen, files, truncated=truncated)
                    accepted_journal.append(pair)
                    accepted.append(pair)
                    record_checked(
                        {
                            "key": key,
                            "repo": repo,
                            "pr": number,
                            "reason": "accepte",
                            "n_issues": len(issues),
                            "checked_at": iso(now_utc()),
                        }
                    )
                    checked_keys.add(key)
                    seen_issues.add(pair["issue_url"])
                    per_repo[repo] += 1
                    print(
                        f"  + {pair['pair_id']} ({len(accepted)}/{target}) "
                        f"{pair['n_py_files']} fichier(s) py, {pair['lines_modified']} lignes",
                        flush=True,
                    )

            oldest = min(
                (parse_iso(item.get("created_at")) for item in items if item.get("created_at")),
                default=None,
            )
            if oldest is None:
                break
            state["cursor"] = iso(oldest - timedelta(seconds=1))
            save_state(state)
            elapsed = time.time() - started
            print(
                f"  page {pages} : {len(accepted)} paires, {len(checked_keys)} PR vues, "
                f"{elapsed / 60:.1f} min",
                flush=True,
            )
    finally:
        checked_journal.close()
        accepted_journal.close()
        save_state(state)

    print(f"\nTermine : {len(accepted)} paires acceptees en {pages} page(s).", flush=True)
    if len(accepted) >= 300 or target >= 300:
        digest = freeze(accepted)
        print(f"Fichier fige : {PAIRS_PATH} (sha256 {digest})", flush=True)
    return summarize(accepted, checked_rows)


def summarize(pairs: list[dict[str, Any]], checked: list[dict[str, Any]]) -> dict[str, Any]:
    per_repo = Counter(pair["repo"] for pair in pairs)
    reasons = Counter(
        row["reason"] for row in checked if row.get("reason") and row.get("reason") != "accepte"
    )
    labels = Counter(label for pair in pairs for label in pair.get("issue_labels") or [])
    return {
        "paires": len(pairs),
        "depots_distincts": len(per_repo),
        "max_par_depot": max(per_repo.values(), default=0),
        "repartition_par_depot": dict(sorted(per_repo.items())),
        "top_depots": per_repo.most_common(10),
        "par_mois_issue": dict(
            sorted(Counter((pair.get("issue_created_at") or "")[:7] for pair in pairs).items())
        ),
        "par_mois_fusion": dict(
            sorted(Counter((pair.get("pr_merged_at") or "")[:7] for pair in pairs).items())
        ),
        "mots_issue": {
            "min": min((pair["issue_word_count"] for pair in pairs), default=0),
            "median": sorted(pair["issue_word_count"] for pair in pairs)[len(pairs) // 2]
            if pairs
            else 0,
            "max": max((pair["issue_word_count"] for pair in pairs), default=0),
        },
        "fichiers_py_par_paire": dict(
            sorted(Counter(pair["n_py_files"] for pair in pairs).items())
        ),
        "lignes_modifiees_total": sum(pair["lines_modified"] for pair in pairs),
        "etiquettes": dict(labels.most_common(20)),
        "pr_vues": len(checked),
        "rejets_par_motif": dict(reasons.most_common()),
    }


def freeze(pairs: list[dict[str, Any]]) -> str:
    """Ecrit le fichier fige ; renvoie son SHA-256."""
    unique = {row["pair_id"]: row for row in pairs}
    ordered = sorted(unique.values(), key=lambda row: (row["repo"], row["issue_number"]))
    data = ("\n".join(json.dumps(row, ensure_ascii=False) for row in ordered) + "\n").encode(
        "utf-8"
    )
    PAIRS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PAIRS_PATH.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def check(path: Path = PAIRS_PATH) -> dict[str, Any]:
    """Valide le fichier fige (sans reseau) et renvoie le resume."""
    pairs = read_jsonl(path)
    errors: list[str] = []
    if not 300 <= len(pairs) <= 500:
        errors.append(f"taille hors cible : {len(pairs)}")
    repos = Counter(pair["repo"] for pair in pairs)
    if repos and max(repos.values()) > MAX_PER_REPO:
        errors.append(f"plus de {MAX_PER_REPO} paires pour {repos.most_common(1)[0][0]}")
    for pair in pairs:
        if (
            parse_iso(pair.get("issue_created_at")) is None
            or parse_iso(pair.get("issue_created_at")) < MIN_ISSUE_DATE
        ):
            errors.append(f"{pair.get('pair_id')} : issue creee avant la date seuil")
        if not RE_SHA.match(str(pair.get("base_commit") or "")):
            errors.append(f"{pair.get('pair_id')} : commit de base invalide")
        if int(pair.get("issue_word_count") or 0) < MIN_WORDS:
            errors.append(f"{pair.get('pair_id')} : issue trop courte")
        if not pair.get("py_files"):
            errors.append(f"{pair.get('pair_id')} : aucun fichier .py hors tests")
        for item in pair.get("py_files") or []:
            if not is_python_source(item["path"]):
                errors.append(f"{pair.get('pair_id')} : fichier de test ou non .py")
        forbidden = {"patch", "diff", "code", "solution", "test_patch"}
        if forbidden & set(pair):
            errors.append(f"{pair.get('pair_id')} : champ de code interdit")
    excluded, _ = load_excluded_repos()
    overlap = sorted({pair["repo"] for pair in pairs} & excluded)
    if overlap:
        errors.append(f"depots exclus presents : {overlap[:5]}")
    duplicates = [url for url, count in Counter(p["issue_url"] for p in pairs).items() if count > 1]
    if duplicates:
        errors.append(f"issues dupliquees : {duplicates[:5]}")
    if errors:
        raise SystemExit("Fichier invalide :\n- " + "\n- ".join(errors))
    result = summarize(pairs, read_jsonl(CHECKED_PATH))
    result["fichier"] = str(path)
    result["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=int, default=TARGET, help="nombre de paires vise")
    parser.add_argument("--check", action="store_true", help="valider le fichier fige, sans reseau")
    parser.add_argument("--freeze", action="store_true", help="ecrire le JSONL depuis l'etat local")
    parser.add_argument("--reset", action="store_true", help="effacer l'etat local de minage")
    args = parser.parse_args()
    if args.check:
        print(json.dumps(check(), indent=2, ensure_ascii=False))
        return
    if args.freeze:
        rows = read_jsonl(ACCEPTED_PATH)
        print(f"{len(rows)} paires ; sha256 {freeze(rows)}")
        return
    if args.reset:
        for path in (STATE_PATH, CHECKED_PATH, ACCEPTED_PATH):
            if path.exists():
                path.unlink()
        print("Etat local efface (le JSONL fige n'est pas touche).")
        return
    summary = mine(args.target)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("Prochain controle : python -m eval.mine_pairs --check", flush=True)


if __name__ == "__main__":
    main()
