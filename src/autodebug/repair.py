"""K6 : génération de correctifs (SEARCH/REPLACE) et validation dans un bac à sable.

- ``parse_search_replace`` lit le format texte SEARCH/REPLACE (blocs ``<<<<<<< SEARCH``).
- ``edits_from_proposal`` convertit la sortie JSON validée par Pydantic.
- ``generate_candidates`` : un candidat à température 0, un candidat échantillonné.
- ``validate_patch`` : applique les éditions dans une copie, exécute le test de reproduction
  (doit passer) et les tests existants (doivent passer). Une seule source de vérité : le
  bac à sable, pas le LLM.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from autodebug.llm import LLMClient
from autodebug.sandbox import Edit, EditError, LocalSandbox
from autodebug.schemas import PatchProposal

BLOCK_RE = re.compile(
    r"<<<<<<< SEARCH\n(?P<search>.*?)\n=======\n(?P<replace>.*?)\n>>>>>>> REPLACE",
    re.DOTALL,
)
FILE_RE = re.compile(r"^(?:FILE|Fichier)\s*:\s*(?P<file>\S+)\s*$", re.MULTILINE)


class PatchFormatError(ValueError):
    pass


def parse_search_replace(text: str, default_file: str | None = None) -> list[Edit]:
    """Extrait les blocs SEARCH/REPLACE. Chaque bloc prend le dernier ``FILE:`` qui le précède."""
    edits: list[Edit] = []
    for match in BLOCK_RE.finditer(text):
        before = text[: match.start()]
        headers = FILE_RE.findall(before)
        file = headers[-1] if headers else default_file
        if not file:
            raise PatchFormatError(
                "bloc SEARCH/REPLACE sans fichier (ajouter une ligne FILE: <chemin>)"
            )
        search = match.group("search")
        if not search.strip():
            raise PatchFormatError("bloc SEARCH vide")
        edits.append(Edit(file=file, search=search, replace=match.group("replace")))
    if not edits:
        raise PatchFormatError("aucun bloc SEARCH/REPLACE trouvé")
    return edits


def edits_from_proposal(proposal: PatchProposal) -> list[Edit]:
    return [Edit(file=e.file, search=e.search, replace=e.replace) for e in proposal.edits]


@dataclass(frozen=True)
class Candidate:
    name: str  # "greedy" (température 0) ou "sample" (température > 0)
    edits: tuple[Edit, ...]


def generate_candidates(
    llm: LLMClient,
    variables: dict[str, str],
    sample_temperature: float = 0.7,
) -> list[Candidate]:
    """Deux candidats : un glouton (température 0) et un échantillonné. Un échec LLM est propagé."""
    greedy = llm.generate("generate_patches", PatchProposal, variables, temperature=0.0)
    sampled = llm.generate(
        "generate_patches", PatchProposal, variables, temperature=sample_temperature
    )
    return [
        Candidate("greedy", tuple(edits_from_proposal(greedy))),
        Candidate("sample", tuple(edits_from_proposal(sampled))),
    ]


@dataclass(frozen=True)
class Validation:
    name: str
    applied: bool
    passes_repro: bool
    passes_regression: bool
    detail: str = ""
    repro_output: str = ""  # fin de la sortie pytest du test de reproduction, après le patch
    regression_output: str = ""


def validate_patch(
    source,
    candidate: Candidate,
    repro_file: str,
    repro_code: str,
    existing_tests: list[str],
    *,
    timeout_s: float = 120.0,
    sandbox_factory: Callable[..., LocalSandbox] = LocalSandbox,
) -> Validation:
    """Écrit le test de reproduction, applique le candidat, puis vérifie :
    - le test de reproduction passe (correctif efficace) ;
    - les tests existants passent (pas de régression). Le test de reproduction n'en fait pas partie.
    """
    with sandbox_factory(source, timeout_s=timeout_s) as sbx:
        sbx.write(repro_file, repro_code)
        try:
            sbx.apply(list(candidate.edits))
        except EditError as exc:
            return Validation(candidate.name, False, False, False, str(exc))
        repro = sbx.run(["-m", "pytest", "-q", repro_file])
        regress_out = ""
        if existing_tests:
            regress = sbx.run(["-m", "pytest", "-q", *existing_tests])
            regress_ok = regress.ok
            regress_out = (regress.stdout + regress.stderr)[-3000:]
            regress_txt = "ok" if regress_ok else "échec"
        else:
            # Aucun test de régression connu : sans arguments, pytest lancerait toute la suite.
            regress_ok, regress_txt = True, "non exécutée (aucun test associé)"
        return Validation(
            name=candidate.name,
            applied=True,
            passes_repro=repro.ok,
            passes_regression=regress_ok,
            detail="repro: " + ("ok" if repro.ok else "échec") + ", régression: " + regress_txt,
            repro_output=(repro.stdout + repro.stderr)[-3000:],
            regression_output=regress_out,
        )
