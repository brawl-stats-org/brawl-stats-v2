"""`reference derive`: step order, and where `run` writes each artifact. The artifacts
themselves are checked by test_golden.py."""

from reference.derive import pipeline


def test_tokens_first_texts_last_one_per_locale():
    names = [step.name for step in pipeline.steps(["fr", "en"])]
    entities = [step.name for step in pipeline.ENTITY_STEPS]
    assert names == ["tokens", *entities, "tid fr", "tid en"]


def test_only_tokens_is_an_intermediate():
    unserved = [step.name for step in pipeline.steps(["fr"]) if step.served is not True]
    assert unserved == ["tokens"]
