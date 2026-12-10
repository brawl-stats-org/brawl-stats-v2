"""The battle artifacts: `battles/{YYYY-MM}.json` (decision record 0003, section 4).

Three steps, each a set of pure functions on plain dicts:

- `parse`: one raw battle, as seen in one tracked player's battlelog, into a copy;
- `merge`: every copy of the same battle into one battle;
- `tables`: the battles of a month into the file's columnar tables.
"""
