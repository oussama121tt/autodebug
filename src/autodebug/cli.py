"""Point d'entrée en ligne de commande. Les sous-commandes arrivent avec J3."""

from __future__ import annotations

import sys

from autodebug import __version__


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args[0] in {"-V", "--version"}:
        print(f"autodebug {__version__}")
        return 0
    print("autodebug : aucune sous-commande disponible pour l'instant (voir docs/avancement.md).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
