"""Lancement de l'interface : uvicorn sur 127.0.0.1 uniquement."""

from __future__ import annotations

ALLOWED_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


class HostRefused(ValueError):
    """L'interface ne doit jamais écouter ailleurs que sur la boucle locale IPv4."""


def check_host(host: str) -> str:
    if host != ALLOWED_HOST:
        raise HostRefused(
            f"adresse d'écoute refusée : {host!r}. L'interface n'écoute que sur {ALLOWED_HOST}."
        )
    return host


def run(host: str = ALLOWED_HOST, port: int = DEFAULT_PORT, dev: bool = False) -> None:
    check_host(host)
    import uvicorn

    from autodebug.ui.app import create_app

    mode = " (mode développement)" if dev else ""
    print(f"interface autodebug : http://{host}:{port}{mode}  (Ctrl+C pour arrêter)")
    uvicorn.run(create_app(dev=dev), host=check_host(host), port=port, log_level="warning")
