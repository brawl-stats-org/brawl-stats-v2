"""`reference derive`: step order, and where `run` writes each artifact. The artifacts
themselves are checked by test_golden.py."""

import pytest

from reference.core.dump import Dump
from reference.core.store import dumps
from reference.derive import pipeline
from reference.derive.pipeline import Step


def test_tokens_first_texts_last_one_per_locale():
    names = [step.name for step in pipeline.steps(["fr", "en"])]
    entities = [step.name for step in pipeline.ENTITY_STEPS]
    assert names == ["tokens", *entities, "tid fr", "tid en"]


def test_only_tokens_is_an_intermediate():
    unserved = [step.name for step in pipeline.steps(["fr"]) if step.served is not True]
    assert unserved == ["tokens"]


def test_each_step_sees_what_the_previous_ones_built_and_is_timed(
    monkeypatch: pytest.MonkeyPatch, tmp_path
):
    dump = Dump(tmp_path)
    first = Step("first", lambda dump, built: {"a": dump})
    second = Step("second", lambda dump, built: {"b": dict(built)})
    monkeypatch.setattr(pipeline, "steps", lambda locales: [first, second])
    clock = iter([10.0, 10.5, 20.0, 20.25])
    monkeypatch.setattr(pipeline.time, "perf_counter", lambda: next(clock))

    assert list(pipeline.build_all(dump, ["fr"])) == [
        (first, {"a": dump}, 0.5),
        (second, {"b": {"a": dump}}, 0.25),
    ]


def never_built(dump: Dump, built: dict) -> dict:
    raise AssertionError("run() only writes what build_all yields")


def test_run_writes_served_artifacts_to_derived_and_intermediates_to_build(
    monkeypatch: pytest.MonkeyPatch, tmp_path
):
    served = {"brawler_stats": [1, 2], "gears": {"x": "é"}}
    intermediate = {"tokens": {"t": 1}}
    built_from = []

    def fake_build_all(dump, locales):
        built_from.append((dump, locales))
        yield Step("tokens", never_built, served=False), intermediate, 0.25
        yield Step("entities", never_built), served, 0.5

    monkeypatch.setattr(pipeline, "Dump", lambda: "the dump")
    monkeypatch.setattr(pipeline, "build_all", fake_build_all)
    derived, build = tmp_path / "derived", tmp_path / "build"

    stats = pipeline.run(["fr", "en"], derived=derived, build=build)

    assert built_from == [("the dump", ["fr", "en"])]
    assert sorted(p.name for p in derived.iterdir()) == ["brawler_stats.json", "gears.json"]
    assert [p.name for p in build.iterdir()] == ["tokens.json"]
    assert (derived / "gears.json").read_bytes() == dumps({"x": "é"})
    size = sum(len(dumps(payload)) for payload in [*served.values(), *intermediate.values()])
    assert stats == {"Locales": "fr en", "Steps": 2, "Size": f"{size} B", "Duration": "0.75s"}
