from __future__ import annotations

import pytest

from autodebug import __version__
from autodebug.cli import main


def test_package_version_is_set() -> None:
    assert __version__ == "0.1.0"


def test_cli_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == "autodebug 0.1.0"


def test_cli_without_args_returns_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "aucune sous-commande" in capsys.readouterr().out
