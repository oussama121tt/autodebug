"""Protection des ensembles figés (N1) : pas d'écrasement d'un hash différent sans --force."""

from __future__ import annotations

import datetime as dt

import pytest
from eval import inventory
from eval.inventory import FrozenSetError, Task, guard_frozen, write_ids
from eval.synth import build_synth60


def _task(i: str) -> Task:
    return Task(
        source="rebench",
        instance_id=i,
        repo="o/r",
        pr_url=f"https://github.com/o/r/pull/{i}",
        created=dt.date(2026, 3, 5),
        docker_image="img",
        n_fail_to_pass=1,
        touches_python=True,
    )


def test_guard_creates_when_absent(tmp_path):
    path = tmp_path / "x.txt"
    digest = guard_frozen(path, b"a\n")
    assert digest == inventory.sha256_bytes(b"a\n")
    assert not path.exists()  # la garde ne fait qu'un contrôle, elle n'écrit rien


def test_guard_accepts_identical_content(tmp_path):
    path = tmp_path / "x.txt"
    path.write_bytes(b"a\n")
    assert guard_frozen(path, b"a\n") == inventory.sha256_bytes(b"a\n")


def test_guard_refuses_different_content_and_keeps_file(tmp_path):
    path = tmp_path / "x.txt"
    path.write_bytes(b"ancien\n")
    with pytest.raises(FrozenSetError, match="--force"):
        guard_frozen(path, b"nouveau\n")
    assert path.read_bytes() == b"ancien\n"


def test_guard_force_allows_overwrite_check(tmp_path):
    path = tmp_path / "x.txt"
    path.write_bytes(b"ancien\n")
    assert guard_frozen(path, b"nouveau\n", force=True) == inventory.sha256_bytes(b"nouveau\n")


def test_write_ids_refuses_overwrite(tmp_path):
    path = tmp_path / "final.txt"
    write_ids(path, [_task("a"), _task("b")])
    before = path.read_bytes()
    with pytest.raises(FrozenSetError):
        write_ids(path, [_task("c")])
    assert path.read_bytes() == before


def test_write_all_is_all_or_nothing(tmp_path):
    # final.txt identique au plan, compare.txt déjà différent : rien ne doit être écrit
    plan = {"final.txt": [_task("a")], "compare.txt": [_task("b")], "ablation.txt": [_task("c")]}
    (tmp_path / "final.txt").write_bytes(b"a\n")
    (tmp_path / "compare.txt").write_bytes(b"autre\n")
    described = {n: {} for n in plan}
    with pytest.raises(FrozenSetError):
        inventory._write_all(tmp_path, plan, described)
    assert not (tmp_path / "ablation.txt").exists()
    assert (tmp_path / "compare.txt").read_bytes() == b"autre\n"


def test_write_all_force_overwrites(tmp_path):
    plan = {"final.txt": [_task("a")], "compare.txt": [_task("b")], "ablation.txt": [_task("c")]}
    (tmp_path / "compare.txt").write_bytes(b"autre\n")
    described = {n: {} for n in plan}
    inventory._write_all(tmp_path, plan, described, force=True)
    assert (tmp_path / "compare.txt").read_bytes() == b"b\n"
    assert described["ablation.txt"]["sha256"] == inventory.sha256_bytes(b"c\n")


def test_synth60_freeze_refuses_then_forces(tmp_path, monkeypatch):
    target = tmp_path / "synth60.txt"
    monkeypatch.setattr(build_synth60, "SET_FILE", target)
    accepted = [{"accepted": True, "case": "boltons-001"}]
    build_synth60._freeze(accepted)
    old = target.read_bytes()

    other = [{"accepted": True, "case": "boltons-002"}]
    with pytest.raises(FrozenSetError):
        build_synth60._freeze(other)
    assert target.read_bytes() == old

    build_synth60._freeze(other, force=True)
    assert target.read_bytes() == b"boltons-002\n"


def test_synth60_freeze_same_content_is_idempotent(tmp_path, monkeypatch):
    target = tmp_path / "synth60.txt"
    monkeypatch.setattr(build_synth60, "SET_FILE", target)
    accepted = [{"accepted": True, "case": "boltons-001"}]
    build_synth60._freeze(accepted)
    build_synth60._freeze(accepted)  # même hash : pas d'erreur
    assert target.read_bytes() == b"boltons-001\n"


def test_deadline_is_a_parameter_not_hardcoded():
    assert not hasattr(build_synth60, "DEADLINE")
    args = build_synth60._parse_args([])
    assert args.deadline is None and args.force is False
    args = build_synth60._parse_args(["--deadline", "2026-11-22 02:00", "--force"])
    assert args.deadline == dt.datetime(2026, 11, 22, 2, 0)
    assert args.force is True


def test_deadline_rejects_bad_format():
    with pytest.raises(SystemExit):
        build_synth60._parse_args(["--deadline", "22/11/2026 02h"])
