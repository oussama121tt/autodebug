from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from eval.inventory import (
    Task,
    dedupe_by_pr,
    parse_day,
    pr_url,
    rebench_pr_number,
    select,
    sha256_file,
    summarize,
    touches_python,
    write_set,
)


def make_task(
    iid: str, *, source: str = "live", repo: str = "o/r", num: int = 1, day: date = date(2025, 1, 1)
) -> Task:
    return Task(
        source=source,
        instance_id=iid,
        repo=repo,
        pr_url=f"https://github.com/{repo}/pull/{num}",
        created=day,
        docker_image="img",
        n_fail_to_pass=1,
        touches_python=True,
    )


def test_touches_python_detects_py_files() -> None:
    patch = "diff --git a/src/x.py b/src/x.py\n+a\ndiff --git a/README.md b/README.md\n"
    assert touches_python(patch)


def test_touches_python_false_for_docs_only() -> None:
    assert not touches_python("diff --git a/docs/a.md b/docs/a.md\n")
    assert not touches_python(None)
    assert not touches_python("")


def test_pr_url_requires_digits() -> None:
    assert pr_url("o/r", "42") == "https://github.com/o/r/pull/42"
    assert pr_url("o/r", "abc") is None
    assert pr_url("o/r", None) is None


def test_rebench_pr_number_from_instance_id() -> None:
    assert rebench_pr_number("0b01001001__spectree-64") == "64"
    assert rebench_pr_number("pas-de-numero") is None


def test_parse_day_accepts_string_and_datetime() -> None:
    assert parse_day("2020-10-12 13:21:50") == date(2020, 10, 12)
    assert parse_day(datetime(2024, 8, 18, 10, 59)) == date(2024, 8, 18)
    assert parse_day(None) is None
    assert parse_day("n'importe quoi") is None


def test_dedupe_keeps_first_in_deterministic_order() -> None:
    a = make_task("b__x-1", source="rebench", num=1)
    b = make_task("a__y-1", source="live", num=1)  # même PR que a
    c = make_task("c__z-2", source="live", num=2)
    kept = dedupe_by_pr([a, b, c])
    assert [t.instance_id for t in kept] == ["a__y-1", "c__z-2"]


def test_select_is_deterministic_and_respects_size() -> None:
    pool = [make_task(f"r__t-{i}", num=i) for i in range(50)]
    first = select(pool, 10, seed=7)
    second = select(list(reversed(pool)), 10, seed=7)
    assert [t.instance_id for t in first] == [t.instance_id for t in second]
    assert len(first) == 10
    assert len({t.instance_id for t in first}) == 10


def test_write_set_lf_and_hash_matches(tmp_path: Path) -> None:
    tasks = [make_task("a__b-1", num=1), make_task("c__d-2", num=2)]
    digest = write_set(tmp_path / "x.txt", tasks)
    raw = (tmp_path / "x.txt").read_bytes()
    assert raw == b"a__b-1\nc__d-2\n"
    assert digest == sha256_file(tmp_path / "x.txt")


def test_summarize_counts_sources_months_and_repos() -> None:
    tasks = [
        make_task("a__b-1", source="live", repo="o/r", num=1, day=date(2025, 3, 2)),
        make_task("c__d-2", source="rebench", repo="o/s", num=2, day=date(2025, 3, 9)),
        make_task("e__f-3", source="live", repo="o/r", num=3, day=date(2025, 4, 1)),
    ]
    stats = summarize(tasks)
    assert stats["total"] == 3
    assert stats["par_source"] == {"live": 2, "rebench": 1}
    assert stats["par_mois"] == {"2025-03": 2, "2025-04": 1}
    assert stats["depots_distincts"] == 2
