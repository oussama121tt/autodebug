"""Schémas Pydantic des sorties structurées du LLM (contrainte JSON schema côté llama.cpp)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ReproTest(BaseModel):
    """Test de reproduction écrit par le LLM : un fichier pytest complet."""

    file: str = Field(description="chemin relatif du fichier de test, ex. tests/test_repro.py")
    code: str = Field(description="contenu complet du fichier pytest")


class ReproJudge(BaseModel):
    """Juge : l'échec du test de reproduction est-il cohérent avec l'issue ?"""

    coherent: bool = Field(description="true si le message d'échec correspond au bogue décrit")
    raison: str = Field(description="justification courte")


class Evidence(BaseModel):
    file: str
    line: int = Field(ge=1)
    note: str


class RootCause(BaseModel):
    """Explication de la cause racine, avec emplacement et preuves."""

    cause: str = Field(description="cause racine en une ou deux phrases")
    file: str
    symbol: str = Field(description="fonction ou méthode fautive (nom qualifié)")
    line: int = Field(ge=1)
    evidence: list[Evidence] = Field(default_factory=list, max_length=5)


class Edit(BaseModel):
    """Édition SEARCH/REPLACE : le texte SEARCH doit apparaître une seule fois dans le fichier."""

    file: str
    search: str
    replace: str


class PatchProposal(BaseModel):
    edits: list[Edit] = Field(min_length=1, max_length=5)
