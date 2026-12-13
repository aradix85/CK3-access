"""What a sighted player reads off the faith and the culture map: how many counties a faith, a rite
or a culture holds, where its nearest lies, how far it reaches, how many of its counties others
hold, how many councils are converting to it and away from it, the holy sites of a faith and who
holds them, the holy wars its rulers wage and those waged against them, and for a culture its
prosperity.

A line names one by a link, `TOOLTIP:FAITH,<number>`, `RITE,<number>` or `CULTURE,<number>`, whose
number is the one the counties carry (`counties.py`; a county carries a rite, and a rite its faith).
**Held by another** means the holder of the county is of another faith, rite or culture than the
county; the game calls a holy site a county "held by a Character of the correct Faith" (its
concept of a holy site), and a holy war one whose casus belli the game flags so (`wars.py`); its
side is the faith of its main attacker or main defender. The counties are read from the game when the key is pressed; which object
is which county, and which holy site lies in which county, once a run.

Product side: nothing here loads a measuring tool.
"""
import math
import re
import statistics
from collections.abc import Callable

from tools.ck3 import (
    conversion,
    counties,
    datatypes,
    guimap,
    mapdata,
    numbering,
    places,
    records,
    wars,
    widgettree,
)

GROUPS = ('FAITH', 'RITE', 'CULTURE')
# The type a gui file fills a name from, as the data types call it, and the kind of link it is.
KINDS = {'Faith': 'FAITH', 'Rite': 'RITE', 'Culture': 'CULTURE'}
DATABASES = {'FAITH': 'faith', 'RITE': 'rite', 'CULTURE': 'culture'}
WORDS = {'FAITH': 'faith', 'RITE': 'rite', 'CULTURE': 'culture'}
HOLDS = ('{}, {} county, the nearest {}', '{}, {} counties, the nearest {}')
NONE_HELD = '{}: holds no county'
REACH = 'reaches from {} in the north to {} in the south, and from {} in the west to {} in the east'
FOREIGN = ('{} of them held by a ruler of another {}', '{} of them held by rulers of another {}')
OWN = 'all held by rulers of its own {}'
CONVERTING = 'counties being converted: {} away from it, {} to it'
NOT_CONVERTING = 'no counties being converted to or from it'
HOLY = ('{} holy site', '{} holy sites')
HOLY_OWN = 'held by its own faith: {}'
HOLY_OTHER = 'held by others: {}'
HOLY_WARS = 'holy wars: {} waged by rulers of its faith, {} against them'
NO_HOLY_WARS = 'no holy wars waged by or against rulers of its faith'
HOLY_WARS_BY = 'waged by rulers of its faith: {}'
HOLY_WARS_AGAINST = 'against rulers of its faith: {}'
GREAT_BY = ('great holy war of its faith: {}', 'great holy wars of its faith: {}')
GREAT_AGAINST = ('great holy war against its faith: {}', 'great holy wars against its faith: {}')
PROSPERITY = 'average prosperity {:.1f}'


def mentions(raw: str, source: str | None, words: dict[str, str]) -> bool:
    """Does this line name a faith, a rite or a culture: by a link, or by the gui file filling it
    with the name of one? Asked of the files alone, before anything is read from the game."""
    return (any(kind in GROUPS for kind, _, _ in places.links(raw))
            or any(datatypes.kind_of(chain) in KINDS for chain in datatypes.chains(source, words)))


class Tallies:
    """The counties of the game by faith, rite and culture, asked per press."""

    def __init__(self, atlas: places.Places) -> None:
        self.atlas = atlas
        self.keys = counties.keyed(atlas.pid)
        holy_keys = numbering.keys(atlas.pid, 'holy_site')
        in_county = mapdata.holy_site_counties()
        self.holy_county = {number: in_county[key] for number, key in holy_keys.items() if key in in_county}
        words = guimap.localization()
        self.names = {kind: {words[key]: number for number, key in numbering.keys(atlas.pid, database).items() if key in words}
                      for kind, database in DATABASES.items()}

    def named(self, raw: str, source: str | None, words: dict[str, str]) -> list[tuple[str, int, str]]:
        """(kind, number, as shown) for every faith, rite and culture the line names: by its links,
        else by the name the gui file fills in, looked up by its name in the localisation, the
        longest that stands in the text as whole words. The faith window heads itself "Roman
        Rite" so, from the name of a rite; a faith shown by another name than its key's, Catholic
        for Catholicism, has a link in its line."""
        found = [(kind, number, shown) for kind, number, shown in places.links(raw) if kind in GROUPS]
        if found:
            return found
        plain = ' '.join(widgettree.strip_markup(raw).split())
        for chain in datatypes.chains(source, words):
            kind = KINDS.get(datatypes.kind_of(chain) or '')
            hits = [name for name in self.names.get(kind or '', {}) if re.search(rf'(?<!\S){re.escape(name)}(?!\S)', plain)]
            if kind and hits:
                name = max(hits, key=len)
                return [(kind, self.names[kind][name], name)]
        return []

    def told(self, raw: str, source: str | None, words: dict[str, str]) -> list[str]:
        """What the key says of every faith, rite and culture the line names, a sentence a press."""
        named = self.named(raw, source, words)
        if not named:
            return []
        pid = self.atlas.pid
        held = counties.read(self.keys)
        faith_of = counties.faiths_of_rites(pid)
        tasks = conversion.active(pid)
        fought = wars.holy(pid)
        rulers = records.fields_of(pid, sorted({county.holder for county in held.values()} | {task.court for task in tasks}
                                               | {side for war in fought for side in (war.attacker, war.defender)}))

        def value(kind: str, rite: int, culture: int) -> int | None:
            return {'FAITH': faith_of.get(rite), 'RITE': rite, 'CULTURE': culture}[kind]

        def faith_of_ruler(handle: int) -> int | None:
            fields = rulers.get(handle)
            return faith_of.get(fields['rite']) if fields else None

        def ruler(kind: str, key: str) -> int | None:
            fields = rulers.get(held[key].holder)
            return value(kind, fields['rite'], fields['culture']) if fields else None
        out: list[str] = []
        for kind, number, shown in named:
            members = sorted(key for key, county in held.items() if value(kind, county.rite, county.culture) == number)
            told = self.spread(shown, members)
            out += told
            if told[0] == NONE_HELD.format(shown):
                continue
            foreign = sum(1 for key in members if ruler(kind, key) != number)
            out.append(places.form(FOREIGN, foreign).format(foreign, WORDS[kind]) if foreign else OWN.format(WORDS[kind]))
            # A conversion turns a county to the faith or culture of the ruler whose council works it.
            away = toward = 0
            for task in tasks:
                county = self.atlas.world.county_of.get(task.province)
                court = rulers.get(task.court)
                if task.converts != ('culture' if kind == 'CULTURE' else 'faith') or county not in held or not court:
                    continue
                theirs, ours = value(kind, court['rite'], court['culture']), value(kind, held[county].rite, held[county].culture)
                away += ours == number and theirs != number
                toward += theirs == number and ours != number
            out.append(CONVERTING.format(away, toward) if away or toward else NOT_CONVERTING)
            faith = faith_of.get(number) if kind == 'RITE' else number if kind == 'FAITH' else None
            if faith is not None:
                out += self.holy(faith, {key for key in held if ruler('FAITH', key) == faith})
                out += holy_wars(faith, fought, faith_of_ruler)
            if kind == 'CULTURE':
                out.append(PROSPERITY.format(statistics.mean(held[key].prosperity for key in members)))
        return out

    def spread(self, shown: str, members: list[str]) -> list[str]:
        """How many counties, the nearest from the capital, and the four that lie furthest out."""
        world = self.atlas.world
        placed = {key: province for key in members if (province := world.capital(key)) is not None}
        if not placed:
            return [NONE_HELD.format(shown)]
        home = self.atlas.home()
        start = world.capital(home) if home else None
        # The nearest by the straight line: the days of the fastest route are a search each, 22
        # seconds over the 673 Catholic counties (13 December 2026), and only the nearest needs them.
        nearest = (min(placed, key=lambda key: math.dist(world.centres[start], world.centres[placed[key]]))
                   if start is not None else members[0])
        out = [self.atlas.lies(places.form(HOLDS, len(members)).format(shown, len(members), world.name(nearest)), start,
                               placed[nearest], nearest == home)]
        x = {key: float(world.centres[province][0]) for key, province in placed.items()}
        y = {key: float(world.centres[province][1]) for key, province in placed.items()}
        ends = (min(y, key=y.__getitem__), max(y, key=y.__getitem__), min(x, key=x.__getitem__), max(x, key=x.__getitem__))
        out.append(REACH.format(*(world.name(key) for key in ends)))
        return out

    def holy(self, faith: int, own: set[str]) -> list[str]:
        """The holy sites of a faith, those its own rulers hold (`own`) and those others hold."""
        sites = sorted({self.holy_county[n] for n, faiths in counties.holy_faiths(self.atlas.pid).items()
                        if faith in faiths and n in self.holy_county})
        if not sites:
            return []
        name = self.atlas.world.name
        mine, theirs = [key for key in sites if key in own], [key for key in sites if key not in own]
        return [places.form(HOLY, len(sites)).format(len(sites))] + [
            said.format(', '.join(name(key) for key in group))
            for said, group in ((HOLY_OWN, mine), (HOLY_OTHER, theirs)) if group]


def holy_wars(faith: int, fought: list[wars.War], faith_of: Callable[[int], int | None]) -> list[str]:
    """The holy wars rulers of this faith wage, which the ledger counts, and those waged against
    them, by the game's names; then the great holy wars of the faith and against it."""
    def named(great: bool, side: Callable[[wars.War], int]) -> list[str]:
        return sorted(war.name for war in fought if war.great == great and faith_of(side(war)) == faith)
    by, against = named(False, lambda war: war.attacker), named(False, lambda war: war.defender)
    great_by, great_against = named(True, lambda war: war.attacker), named(True, lambda war: war.defender)
    out = [HOLY_WARS.format(len(by), len(against)) if by or against else NO_HOLY_WARS]
    out += [said.format('; '.join(names)) for said, names in ((HOLY_WARS_BY, by), (HOLY_WARS_AGAINST, against)) if names]
    return out + [places.form(forms, len(names)).format('; '.join(names))
                  for forms, names in ((GREAT_BY, great_by), (GREAT_AGAINST, great_against)) if names]
