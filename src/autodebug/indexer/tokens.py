"""Découpage des identifiants (snake_case, CamelCase, chiffres) pour la recherche lexicale."""

from __future__ import annotations

import re

_WORD = re.compile(r"[A-Za-z0-9_]+")
_CAMEL = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")


def split_identifiers(text: str, min_len: int = 2) -> list[str]:
    """Renvoie les jetons en minuscules, sans doublon, dans l'ordre d'apparition.

    ``parse_http_response`` -> parse_http_response, parse, http, response
    ``HTTPServerError``     -> httpservererror, http, server, error
    """
    tokens: list[str] = []
    for word in _WORD.findall(text or ""):
        tokens.append(word.lower())
        for piece in word.split("_"):
            if not piece:
                continue
            tokens.append(piece.lower())
            tokens.extend(part.lower() for part in _CAMEL.findall(piece))
    seen: set[str] = set()
    out: list[str] = []
    for tok in tokens:
        if len(tok) >= min_len and tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out
