"""Mise en évidence dans les extraits."""

import re

OPEN = "<mark>"
CLOSE = "</mark>"


def emphasize(text, term):
    """Entoure chaque occurrence de ``term``."""
    return re.sub(term, lambda match: f"{OPEN}{match.group(0)}{CLOSE}", text)
