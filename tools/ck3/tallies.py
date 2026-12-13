"""What a sighted player reads off the faith and the culture map: how many counties a faith, a rite
or a culture holds, where its nearest lies, how far it reaches, and for a culture its prosperity.

A line names one by a link, `TOOLTIP:FAITH,<number>`, `RITE,<number>` or `CULTURE,<number>`, whose
number is the one the counties carry (`counties.py`; a county carries a rite, and a rite its faith).
The counties are read from the game when the key is pressed; which object is which county is read
once a run.

Product side: nothing here loads a measuring tool.
"""
import statistics

from tools.ck3 import counties, places

GROUPS = ('FAITH', 'RITE', 'CULTURE')
HOLDS = ('{}, {} county, the nearest {}', '{}, {} counties, the nearest {}')
NONE_HELD = '{}: holds no county'
REACH = 'reaches from {} in the north to {} in the south, and from {} in the west to {} in the east'
PROSPERITY = 'average prosperity {:.1f}'


class Tallies:
    """The counties of the game by faith, rite and culture, asked per press."""

    def __init__(self, atlas: places.Places) -> None:
        self.atlas = atlas
        self.keys = counties.keyed(atlas.pid)

    def told(self, raw: str) -> list[str]:
        """What the key says of every faith, rite and culture the line links to, a sentence a press."""
        named = [(kind, number, shown) for kind, number, shown in places.links(raw) if kind in GROUPS]
        if not named:
            return []
        held = counties.read(self.keys)
        faith_of = counties.faiths_of_rites(self.atlas.pid)
        out: list[str] = []
        for kind, number, shown in named:
            members = sorted(key for key, county in held.items()
                             if {'FAITH': faith_of.get(county.rite), 'RITE': county.rite, 'CULTURE': county.culture}[kind] == number)
            out += self.spread(shown, members, [held[key].prosperity for key in members] if kind == 'CULTURE' else [])
        return out

    def spread(self, shown: str, members: list[str], prosperity: list[int]) -> list[str]:
        """How many counties, the nearest from the capital, the four that lie furthest out, and the
        average prosperity when given."""
        world = self.atlas.world
        placed = {key: province for key in members if (province := world.capital(key)) is not None}
        if not placed:
            return [NONE_HELD.format(shown)]
        home = self.atlas.home()
        start = world.capital(home) if home else None
        nearest = min(placed, key=lambda key: world.apart(start, placed[key])[0]) if start is not None else members[0]
        out = [self.atlas.lies(places.form(HOLDS, len(members)).format(shown, len(members), world.name(nearest)), start,
                               placed[nearest], nearest == home)]
        x = {key: float(world.centres[province][0]) for key, province in placed.items()}
        y = {key: float(world.centres[province][1]) for key, province in placed.items()}
        ends = (min(y, key=y.__getitem__), max(y, key=y.__getitem__), min(x, key=x.__getitem__), max(x, key=x.__getitem__))
        out.append(REACH.format(*(world.name(key) for key in ends)))
        if prosperity:
            out.append(PROSPERITY.format(statistics.mean(prosperity)))
        return out
