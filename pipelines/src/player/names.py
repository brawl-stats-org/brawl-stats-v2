"""The names table (`names.json`, decision record 0003 section 5).

Every id the API has shown (brawlers, maps, modes, items, ...) with its official names and
when it was first seen. The site takes names from the reference data first and falls back
to this table, so a brawler new to the API has a name from its first day.
"""

import json
from dataclasses import dataclass, field


@dataclass
class NameRegistry:
    """Collects ids and names while the battle and snapshot stages read the raw data.

    `kinds` maps a kind ("brawler", "map", "mode", ...) to its ids, and each id to every
    name it had with the time that name was first seen. A rename keeps the id and adds a
    name: GLOWBERT and GLOWY are one brawler.

    Each name keeps its own first-seen time, so the result does not depend on the order of
    the `add` calls: the stages can read the raw files in any order.
    """

    kinds: dict[str, dict[int, dict[str, int]]] = field(default_factory=dict)

    def add(self, kind: str, id: int, name: str | None, time: int) -> None:
        """Records that `id` was called `name` at `time` (Unix seconds). A `None` name is
        ignored: the API sometimes sends no name (`event.map`, for example)."""
        if name is None:
            return
        names = self.kinds.setdefault(kind, {}).setdefault(id, {})
        if name not in names or time < names[name]:
            names[name] = time

    def to_dict(self) -> dict:
        """`{kind: {id: {"names": [...], "first_seen": time}}}`, kinds and ids sorted,
        names in the order they first appeared."""
        return {
            kind: {
                str(id): {
                    "names": sorted(names, key=lambda name: (names[name], name)),
                    "first_seen": min(names.values()),
                }
                for id, names in sorted(ids.items())
            }
            for kind, ids in sorted(self.kinds.items())
        }

    def to_json(self) -> str:
        """Compact JSON of `to_dict`, non-ASCII names kept as is."""
        return json.dumps(self.to_dict(), separators=(",", ":"), ensure_ascii=False)
