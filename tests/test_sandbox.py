from __future__ import annotations

from pathlib import Path

import pytest

from autodebug.sandbox import Edit, EditError, LocalSandbox, SandboxError


@pytest.fixture()
def source(tmp_path: Path) -> Path:
    src = tmp_path / "src_repo"
    (src / "pkg").mkdir(parents=True)
    (src / "pkg" / "mod.py").write_text("def f(x):\n    return x + 1\n", encoding="utf-8")
    (src / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (src / ".git").mkdir()  # ignoré à la copie
    (src / ".git" / "HEAD").write_text("ref", encoding="utf-8")
    return src


@pytest.fixture()
def sbx(source: Path, tmp_path: Path):
    box = LocalSandbox(source, parent_dir=tmp_path / "boxes", timeout_s=30)
    yield box
    box.close()


def test_copy_ignores_git_and_is_isolated_from_source(sbx: LocalSandbox, source: Path) -> None:
    assert not (sbx.root / ".git").exists()
    sbx.write("pkg/mod.py", "CHANGED\n")
    assert (source / "pkg" / "mod.py").read_text(encoding="utf-8").startswith("def f")


def test_write_and_read_roundtrip(sbx: LocalSandbox) -> None:
    sbx.write("tests/test_new.py", "assert True\n")
    assert sbx.read("tests/test_new.py") == "assert True\n"


def test_paths_outside_sandbox_are_refused(sbx: LocalSandbox) -> None:
    with pytest.raises(SandboxError):
        sbx.write("../evil.py", "x")


def test_apply_single_unique_search(sbx: LocalSandbox) -> None:
    sbx.apply([Edit("pkg/mod.py", "x + 1", "x + 2")])
    assert "x + 2" in sbx.read("pkg/mod.py")


def test_apply_is_all_or_nothing(sbx: LocalSandbox) -> None:
    before = sbx.read("pkg/mod.py")
    with pytest.raises(EditError):
        sbx.apply([Edit("pkg/mod.py", "return", "yield"), Edit("pkg/mod.py", "absent", "x")])
    assert sbx.read("pkg/mod.py") == before


def test_apply_rejects_ambiguous_search(sbx: LocalSandbox) -> None:
    sbx.write("pkg/dup.py", "a = 1\na = 1\n")
    with pytest.raises(EditError, match="2 fois"):
        sbx.apply([Edit("pkg/dup.py", "a = 1", "a = 2")])


def test_reset_restores_modified_and_removes_added(sbx: LocalSandbox, source: Path) -> None:
    sbx.write("pkg/mod.py", "CHANGED\n")
    sbx.write("tests/test_tmp.py", "x\n")
    sbx.reset()
    assert (sbx.root / "pkg" / "mod.py").read_text(encoding="utf-8") == (
        source / "pkg" / "mod.py"
    ).read_text(encoding="utf-8")
    assert not (sbx.root / "tests" / "test_tmp.py").exists()


def test_reset_keeps_listed_files(sbx: LocalSandbox) -> None:
    sbx.write("tests/test_repro.py", "def test_repro():\n    assert False\n")
    sbx.write("pkg/mod.py", "CHANGED\n")
    sbx.reset(keep=["tests/test_repro.py"])
    assert sbx.read("tests/test_repro.py") == "def test_repro():\n    assert False\n"
    assert sbx.read("pkg/mod.py").startswith("def f")


def test_run_returns_output_and_exit_code(sbx: LocalSandbox) -> None:
    res = sbx.run(["-c", "print(2 + 2)"])
    assert res.ok and res.stdout.strip() == "4"


def test_run_reports_failure(sbx: LocalSandbox) -> None:
    res = sbx.run(["-c", "raise SystemExit(3)"])
    assert not res.ok and res.returncode == 3


def test_run_timeout_is_reported(sbx: LocalSandbox) -> None:
    res = sbx.run(["-c", "import time; time.sleep(10)"], timeout_s=1)
    assert res.timed_out and not res.ok


def test_close_removes_working_copy(source: Path, tmp_path: Path) -> None:
    box = LocalSandbox(source, parent_dir=tmp_path / "boxes")
    root = box.root
    box.close()
    assert not root.exists()
    with pytest.raises(SandboxError):
        box.run(["-c", "pass"])
