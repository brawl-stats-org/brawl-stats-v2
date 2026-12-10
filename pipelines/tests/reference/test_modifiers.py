"""Modifiers one by one, on a walker that answers from a dict (docs/reference/tokens/modifiers.md).
The golden tests cover them on the real dump; these pin the edges the dump does not reach."""

from collections.abc import Mapping

import pytest

from reference.tokens import modifiers
from reference.tokens.primitives import Unresolved
from reference.tokens.walker import Context, Walker


class FakeWalker(Walker):
    def __init__(self, values: Mapping[str, float]):
        super().__init__({})
        self.values = values

    def resolve(self, path, roots):
        return self.values.get(path)


def ctx(values: Mapping[str, float] | None = None, row=None, card=None) -> Context:
    roots = {} if card is None else {"card": card}
    return Context(roots=roots, walker=FakeWalker(values or {}), row=row)


def test_percent_of_reads_the_first_non_zero_base():
    percent = modifiers.percent_of("a", "b")
    assert percent(50, ctx({"a": 0, "b": 30})) == 15
    assert percent(-50, ctx({"a": 30})) == -15


def test_percent_of_without_a_base_is_unresolved():
    with pytest.raises(Unresolved):
        modifiers.percent_of("a")(50, ctx())


def test_percent_of_truncates_and_takes_the_magnitude_only_when_asked():
    assert modifiers.percent_of("a")(33, ctx({"a": 10})) == 3.3
    assert modifiers.percent_of("a", truncated=True)(33, ctx({"a": 10})) == 3
    assert modifiers.percent_of("a", magnitude=True)(-33, ctx({"a": 10})) == 3.3


def test_scale_damage_type_0_is_absolute():
    assert modifiers.scale_damage(-500, ctx(row={"DamageScaleType": 0})) == 500


def test_scale_damage_reads_its_base_through_the_scale_type():
    base = modifiers.schema.DAMAGE_SCALE[1]
    assert modifiers.scale_damage(-50, ctx({base: 2000}, row={"DamageScaleType": 1})) == 1000


@pytest.mark.parametrize(
    "context",
    [
        ctx(),  # no row
        ctx(row={"DamageScaleType": 3}),  # not decoded
        ctx(row={"DamageScaleType": 1}),  # base missing
    ],
)
def test_scale_damage_is_unresolved_without_row_scale_or_base(context):
    with pytest.raises(Unresolved):
        modifiers.scale_damage(-500, context)


def test_escalate_to_last_ring_adds_one_step_per_ring_after_the_first():
    card = {"AreaEffect": "Ring1;Ring2;Ring3"}
    assert modifiers.escalate_to_last_ring(1000, ctx(row={"DamageModifier": 20}, card=card)) == 1400


@pytest.mark.parametrize(
    "context",
    [
        ctx(card={"AreaEffect": "Ring1"}),  # no row
        ctx(row={"DamageModifier": 0}, card={"AreaEffect": "Ring1"}),  # no step
        ctx(row={"DamageModifier": 20}),  # no card
        ctx(row={"DamageModifier": 20}, card={"AreaEffect": ""}),  # no rings
    ],
)
def test_escalate_to_last_ring_is_unresolved_without_step_or_rings(context):
    with pytest.raises(Unresolved):
        modifiers.escalate_to_last_ring(1000, context)


def test_active_time_percentage_is_in_whole_seconds():
    active = {"card.character.ultiskill.activetime": 2000}
    assert modifiers.add_active_time_ulti_percentage(100, ctx(active)) == 2


def test_range_increase_is_a_percentage_of_the_casting_range():
    casting = {"card.character.weaponskill.castingrange": 300}
    assert modifiers.range_increase_percent(300, ctx(casting)) == 100
