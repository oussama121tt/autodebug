"""Utilitaires : découpage d'identifiants et fusion RRF."""

import re


def tokenize_identifier(text):
    """Découpe un identifiant CamelCase ou snake_case en mots."""
    return re.findall(r"[A-Za-z]+", text)


def rrf_fuse(rankings, k=60):
    """Fusion par rang réciproque de plusieurs classements."""
    scores = {}
    for ranking in rankings:
        for pos, item in enumerate(ranking):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + pos + 1)
    return sorted(scores, key=scores.get, reverse=True)
