"""`reference derive`: step order, and where `run` writes each artifact. The artifacts
themselves are checked by test_golden.py."""

import pytest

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
    monkeypatch: pytest.MonkeyPatch,
):
    first = Step("first", lambda dump, built: {"a": dump})
    second = Step("second", lambda dump, built: {"b": dict(built)})
    monkeypatch.setattr(pipeline, "steps", lambda locales: [first, second])
    clock = iter([10.0, 10.5, 20.0, 20.25])
    monkeypatch.setattr(pipeline.time, "perf_counter", lambda: next(clock))

    assert list(pipeline.build_all("the dump", ["fr"])) == [
        (first, {"a": "the dump"}, 0.5),
        (second, {"b": {"a": "the dump"}}, 0.25),
    ]
