from __future__ import annotations

from autodebug.graph import (
    MAX_PATCH_ROUNDS,
    MAX_REPRO_ATTEMPTS,
    FakeSteps,
    build_graph,
)


def run(steps: FakeSteps) -> dict:
    graph = build_graph(steps)
    return graph.invoke({"issue_text": "bug", "repo_path": "/tmp/x"}, {"recursion_limit": 60})


def test_success_path_runs_every_node_once() -> None:
    steps = FakeSteps()
    final = run(steps)
    assert final["status"] == "termine"
    assert final["selected"] is not None
    assert steps.calls == [
        "index",
        "reproduce",
        "localize",
        "explain",
        "generate_patches",
        "validate",
    ]
    assert final["log"][-1] == "report: termine"


def test_reproduce_retries_then_succeeds() -> None:
    steps = FakeSteps(repro_results=[False, True])
    final = run(steps)
    assert final["status"] == "termine"
    assert steps.calls.count("reproduce") == 2
    assert final["repro_attempts"] == 2


def test_reproduce_abandons_after_max_attempts() -> None:
    steps = FakeSteps(repro_results=[False] * MAX_REPRO_ATTEMPTS)
    final = run(steps)
    assert final["status"] == "abandonne"
    assert steps.calls.count("reproduce") == MAX_REPRO_ATTEMPTS
    assert "localize" not in steps.calls


def test_relocalization_happens_once_then_succeeds() -> None:
    steps = FakeSteps(explain_results=[False, True])
    final = run(steps)
    assert final["status"] == "termine"
    assert steps.calls.count("localize") == 2
    assert final["relocalizations"] == 1


def test_relocalization_is_not_repeated_and_then_abandons() -> None:
    steps = FakeSteps(explain_results=[False, False])
    final = run(steps)
    assert final["status"] == "abandonne"
    assert steps.calls.count("localize") == 2  # une seule relocalisation
    assert "generate_patches" not in steps.calls


def test_patch_round_retries_then_succeeds() -> None:
    steps = FakeSteps(validation_results=[[False], [True]])
    final = run(steps)
    assert final["status"] == "termine"
    assert steps.calls.count("generate_patches") == 2
    assert final["selected"] is not None


def test_patch_rounds_are_bounded_then_abandon() -> None:
    steps = FakeSteps(validation_results=[[False]] * MAX_PATCH_ROUNDS)
    final = run(steps)
    assert final["status"] == "abandonne"
    assert steps.calls.count("generate_patches") == MAX_PATCH_ROUNDS
    assert final["selected"] is None
