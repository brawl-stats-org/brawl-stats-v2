"""Columnar tables, the encoding of the player artifacts (decision record 0003, section 6).

A file holds `lists` (values that repeat a lot, stored once) and tables. A table is
`{"n": rows, column: [values], ...}`: row `i` is the `i`-th value of every column.
"""


class Lookup:
    """A list of distinct values, each given the index of its first appearance."""

    def __init__(self):
        self.values: list = []
        self.indexes: dict = {}

    def index(self, value) -> int:
        if value not in self.indexes:
            self.indexes[value] = len(self.values)
            self.values.append(value)
        return self.indexes[value]


def table(*columns: str) -> dict:
    return {"n": 0} | {column: [] for column in columns}


def append(rows: dict, **values) -> int:
    """Appends one row to a table, returns its index."""
    for column, value in values.items():
        rows[column].append(value)
    rows["n"] += 1
    return rows["n"] - 1


def lengths_match(tables: dict) -> bool:
    """Whether every column of every table of a file has `n` values (`lists` aside)."""
    return all(
        len(column) == rows["n"]
        for name, rows in tables.items()
        if name != "lists"
        for key, column in rows.items()
        if key != "n"
    )
