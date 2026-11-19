"""Interface de recherche dense (embeddings). Implémentation reportée au GPU (Legion).

Sur la machine temporaire, seule la recherche lexicale (BM25) est disponible.
"""

from __future__ import annotations

from typing import Protocol

from autodebug.indexer.symbols import Symbol


class DenseRetriever(Protocol):
    """Contrat attendu d'un retriever dense : indexer des symboles, puis chercher."""

    def index(self, symbols: list[Symbol]) -> None: ...

    def search(self, query: str, k: int = 10) -> list[tuple[Symbol, float]]: ...


class DenseUnavailable:
    """Remplaçant explicite : toute tentative d'usage échoue clairement."""

    def index(self, symbols: list[Symbol]) -> None:
        raise NotImplementedError(
            "Recherche dense non implémentée : embeddings reportés au Legion."
        )

    def search(self, query: str, k: int = 10) -> list[tuple[Symbol, float]]:
        raise NotImplementedError(
            "Recherche dense non implémentée : embeddings reportés au Legion."
        )
