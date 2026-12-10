from player.columnar import Lookup, append, lengths_match, table


def test_lookup_indexes_by_first_appearance():
    lookup = Lookup()
    assert [lookup.index(v) for v in ["b", "a", "b", "c"]] == [0, 1, 0, 2]
    assert lookup.values == ["b", "a", "c"]


def test_append_returns_the_row_index():
    rows = table("a", "b")
    assert append(rows, a=1, b=2) == 0
    assert append(rows, a=3, b=4) == 1
    assert rows == {"n": 2, "a": [1, 3], "b": [2, 4]}


def test_lengths_match_ignores_lists():
    rows = table("a")
    append(rows, a=1)
    assert lengths_match({"lists": {"player": ["#A", "#B"]}, "rows": rows})

    rows["a"].append(2)
    assert not lengths_match({"lists": {}, "rows": rows})
