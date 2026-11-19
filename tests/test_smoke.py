from __future__ import annotations

import pytest

from autodebug import __version__
from autodebug.cli import main


def test_package_version_is_set() -> None:
    assert __version__ == "0.1.0"


def test_cli_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert "autodebug 0.1.0" in capsys.readouterr().out


def test_cli_without_args_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: autodebug" in capsys.readouterr().out
