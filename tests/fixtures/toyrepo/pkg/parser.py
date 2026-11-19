"""Analyse de réponses HTTP."""

from pkg.utils import tokenize_identifier


class HttpParser:
    """Parse une réponse HTTP brute."""

    def parse_status_line(self, raw):
        """Lit la ligne de statut."""
        return tokenize_identifier(raw)

    def parse_headers(self, raw):
        return [line for line in raw.splitlines()]


def parse_http_response(raw):
    """Point d'entrée : renvoie le statut de la réponse."""
    parser = HttpParser()
    return parser.parse_status_line(raw)
