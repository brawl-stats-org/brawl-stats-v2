import pytest

from reference.tokens.combinators import Percent, Ratio, value_of
from reference.tokens.walker import Walker

TABLES = {
    "accessories": {"Dash": {"Name": "Dash", "Skill": "DashSkill", "CustomValue1": 40}},
    "skills": {
        "DashSkill": {"Name": "DashSkill", "Damage": 500},
        "Weapon": {"Name": "Weapon", "Damage": 1000},
    },
    "characters": {"Hero": {"Name": "Hero", "Hitpoints": 3000, "WeaponSkill": "Weapon"}},
    "traits": {
        "Packed": {"Name": "Packed", "Value": "60;1000"},
        "Plain": {"Name": "Plain", "Value": 40},
        "Gaps": {"Name": "Gaps", "Value": ";1000;;5"},
    },
}
CARD = {"Name": "Card", "Skill": "Dash", "Target": "Hero", "Value": 10, "Traits": "Packed;"}
ROOTS = {"card": CARD}
walker = Walker({**{name: {} for name in ("area_effects_logic", "projectiles_logic")}, **TABLES})


def resolve(path):
    return walker.resolve(path, ROOTS)


def test_hops_then_reads():
    assert resolve("card.accessory.skill.damage") == 500


def test_alias_reads_custom_value():
    assert resolve("card.accessory.value1") == 40


def test_modifier_applies_to_a_number():
    assert resolve("card.accessory.value1.ticksAsSeconds") == 2


def test_level_scaling_doubles_at_power_eleven():
    assert resolve("card.character.maxhealth.scaleToLevel") == 6000


def test_packed_cell_slots():
    assert resolve("card.trait.value") == 60
    assert resolve("card.trait.value2") == 1000


def test_unknown_column_is_unresolved_not_an_error():
    assert resolve("card.accessory.nothinghere") is None


def test_named_root():
    assert walker.resolve("skill[Weapon].damage", {}) == 1000


def traits(names: str) -> dict:
    return {"card": {"Name": "Card", "Traits": names}}


def test_one_hop_target_is_a_row_several_are_a_list():
    assert walker.resolve("card.trait", traits("Packed")) == TABLES["traits"]["Packed"]
    assert walker.resolve("card.trait", traits("Plain;Packed")) == [
        TABLES["traits"]["Plain"],
        TABLES["traits"]["Packed"],
    ]


def test_index_past_the_last_target_is_unresolved():
    assert walker.resolve("card.trait[1]", traits("Plain;Packed")) == TABLES["traits"]["Packed"]
    assert walker.resolve("card.trait[2]", traits("Plain;Packed")) is None


def test_several_rows_the_first_that_can_walk_answers():
    assert walker.resolve("card.trait.value2", traits("Plain;Packed")) == 1000


@pytest.mark.parametrize(
    ("segment", "value"),
    [
        ("value", None),  # the leading slot is empty
        ("value2", 1000),
        ("value3", None),  # an empty slot
        ("value4", 5),
        ("value5", None),  # past the last slot
        ("value0", None),
        ("nothinghere", None),
    ],
)
def test_packed_cell_slots_edges(segment, value):
    assert walker.resolve(f"card.trait.{segment}", traits("Gaps")) == value


def test_a_slot_of_an_unpacked_value_is_unresolved():
    assert walker.resolve("card.trait.value2", traits("Plain")) is None


def test_named_root_of_an_unknown_kind_is_unresolved():
    assert walker.resolve("trait[Packed].value", {}) is None


def test_combinators():
    assert value_of(Percent("card.value", "card.character.maxhealth"), ROOTS, walker) == 300
    assert (
        value_of(Ratio("card.accessory.skill.damage", "skill[Weapon].damage"), ROOTS, walker) == -50
    )
