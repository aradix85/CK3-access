"""Where a place a line names lies on the map, said from the player's capital: direction, distance
and days, the realm that holds it, its de jure titles, its regions, its neighbours and its water.

Product side: nothing here loads a measuring tool.
"""
import json
import pathlib

from product.disk import mapfiles, mapscripts
from product.map import placenames
from product.model import counties, records
from product.voice import wording

# What is said stands in the language file, `place_`, in the order a press of the key goes
# through it. What else than a county a county can border is said as `mapfiles.province_kinds`
# names it, `edge_` and the kind, where the game gives that province no name: how many provinces
# of a river it touches is nothing to a player, that it lies on one is. Impassable mountains are
# deserts and wastes too, the Eastern Sahara and the Siberian Wastes, and the game's own tooltip on
# one says "Impassable terrain" (`IMPASSIBLE_PROVINCE_TOOLTIP`). What a crossing in
# `adjacencies.csv` goes over is `crossing_` and its type there.
TUNING = json.loads(pathlib.Path(__file__).with_name('places.json').read_text(encoding='utf-8'))


def position(shown: str, bearing: str, kilometres: float, days: float | None) -> str:
    """Where a place lies from the capital: the direction (`mapdata.Map.bearing`), the straight
    line in kilometres, and the days of the median traveller along the fastest route
    (`mapdata.Map.apart`)."""
    direction = wording.say(f'direction_{bearing}')
    distance = wording.say('kilometres', count=int(round(kilometres, -1)))
    if days is None:
        return wording.say('place_no_route', place=shown, direction=direction, distance=distance)
    return wording.say('place_position', place=shown, direction=direction, distance=distance,
                       days=wording.say('days', count=round(days)))


def tier(key: str, words: dict[str, str]) -> str:
    """The word the game shows for the tier of a title, in its language: `kingdom` is Kingdom,
    Reino in Spanish."""
    return words[mapscripts.TIERS[key[0]]]


def titled(key: str, title: mapscripts.Title, words: dict[str, str]) -> str:
    """A title as the game names it, with its tier by the game's own template
    `TITLE_DEFINITIVE_NAME`, "the Kingdom of England", or by its name alone where its file sets
    `definite_form`, "Holy Roman Empire".

    The template keeps the word order of each of the nine languages, "$NAME$$TIER|U$" in Japanese
    (13 December 2026, 1.21.1.1)."""
    if title.get('definite'):
        return title['name']
    return wording.fill(words['TITLE_DEFINITIVE_NAME'], {'TIER': tier(key, words), 'NAME': title['name']})


def de_jure(above: list[str]) -> str | None:
    """The de jure titles above a title, nearest first, each as `titled` names it: "de jure in
    the duchy of Essex, the kingdom of England, the empire of Britannia"."""
    return wording.say('place_de_jure', titles=', '.join(above)) if above else None


def realm(realms: dict[str, str] | None, county: str) -> str:
    """The realm that holds a county, "realm: the kingdom of England", or that it is not known
    where the counties of this build are not derived (`Places.realms`)."""
    return wording.say('place_no_realm') if realms is None else wording.say('place_realm', realm=realms[county])


def neighbours(names: list[str]) -> str:
    """The land neighbours of a county by name, or that it has none."""
    if not names:
        return wording.say('place_no_neighbours')
    return wording.say('place_neighbours', count=len(names), names=', '.join(sorted(names)))


class Places(placenames.PlaceNames):
    """Where the places a line names lie, said from the player's capital, one sentence a press."""

    def __init__(self, pid: int) -> None:
        super().__init__(pid)
        self.realm_of: counties.Realms | None = None    # read at the first realm asked

    def water(self, number: int) -> str:
        """The name of a province that is no county - a sea, a river, a lake, impassable land - where
        the game gives one: none of a title, but a key the localisation names, `river_thames` is
        "River Thames"; else what it is, "the sea", or '' for ordinary land."""
        key, kind = self.world.keys.get(number, ''), self.world.kinds.get(number)
        if key in self.words:
            return self.words[key]
        return wording.say(f'edge_{kind}') if kind in mapfiles.KINDS else ''

    def edge(self, county: str) -> str | None:
        """What a county borders besides counties, each by its name where the game gives one,
        "borders River Thames"."""
        said: list[str] = []
        for number in sorted(self.world.shores.get(county, set())):
            word = self.water(number)
            if self.world.kinds.get(number) in mapfiles.KINDS and word not in said:
                said.append(word)
        return wording.say('place_edge', water=', '.join(said)) if said else None

    def across(self, county: str) -> str | None:
        """The counties a crossing joins this one to over water, each with what it crosses."""
        found = self.world.across.get(county, {})
        crossings = sorted(wording.say('place_crossing', place=self.world.name(other), water=wording.say(f'crossing_{how}'))
                           for other, how in found.items())
        return wording.say('place_across', crossings=', '.join(crossings)) if found else None

    def in_regions(self, county: str, keys: list[str]) -> str | None:
        """The regions of the game among these that hold the county, by their names in the game,
        narrowest first: "in Southern England, England, the British Isles"."""
        holding = sorted((key for key in keys if county in self.world.held(key)), key=lambda key: len(self.world.held(key)))
        names = list(dict.fromkeys(self.words[key] for key in holding))
        return wording.say('place_regions', regions=', '.join(names)) if names else None

    def rings(self, county: str) -> list[str]:
        """The rings of counties around this one beyond its neighbours, one sentence each."""
        out = []
        for steps in range(2, TUNING['rings'] + 1):
            ring = self.world.ring(county, steps)
            if ring:
                out.append(wording.say('place_ring', count=len(ring), ring=steps,
                                       names=', '.join(sorted(self.world.name(one) for one in ring))))
        return out

    def realms(self, keys: list[str]) -> dict[str, str] | None:
        """County -> the realm that holds it now as the realm map of the game shows it, the title at
        the top of its de facto chain or the county itself for an independent count
        (`counties.Realms`), or None where the counties of this build are not derived."""
        if not keys:
            return {}
        if counties.layout() is None:
            return None
        if self.realm_of is None:
            self.realm_of = counties.Realms(self.pid)
        out: dict[str, str] = {}
        for county, top in self.realm_of.tops(keys).items():
            row = self.world.titles.get(top)
            # A title the game made in play has no file, and its name only the game knows.
            out[county] = titled(top, row, self.words) if row else top
        return out

    def home(self) -> str | None:
        """The county of the player's capital, as the game holds it now."""
        handle, _ = records.player(self.pid)
        return self.seat(handle)

    def lies(self, head: str, start: int | None, goal: int | None, at_home: bool) -> str:
        """Where a province lies from the province of the capital: in the county of the capital, or
        its direction, distance and days."""
        if start is None:
            return wording.say('place_no_home', place=head)
        if goal is None:
            return wording.say('place_no_land', place=head)
        if at_home:
            return wording.say('place_at_home', place=head)
        _, kilometres, days = self.world.apart(start, goal)
        return position(head, self.world.bearing(start, goal), kilometres, days)

    def told(self, raw: str, source: str | None, words: dict[str, str]) -> list[str]:
        """What the key says of the places a line names (`named`, `said`)."""
        return self.said(self.named(raw, source, words))

    def said(self, found: list[placenames.Named]) -> list[str]:
        """What the key says of these places, one sentence a press: per place where it lies from the
        capital, a character by its capital, the realm that holds it now, its de jure titles, its
        regions, its land neighbours and the water it borders."""
        if not found:
            return []
        home = self.home()
        start = self.world.capital(home) if home else None
        realms = self.realms(sorted({county for named in found for county in named.counties if county}))
        out: list[str] = []
        for shown, standing, person, province in found:
            on_map = province in self.world.centres
            if not standing and on_map:         # a province in no county: the sea, impassable land
                out.append(self.lies(shown, start, province, False))
                continue
            if not standing:
                out.append(wording.say('place_no_seat' if person else 'place_no_land', place=shown))
                continue
            if '' in standing:
                out.append(wording.say('place_no_name', place=shown))
                continue
            for county, key in standing.items():
                head = shown
                if len(standing) > 1:
                    head = f'{head}, {tier(key, self.words)}'
                if person or (key and key != county and not key.startswith('b_')):
                    head = wording.say('place_capital', place=head, capital=self.world.name(county))
                out.append(self.lies(head, start, province if on_map else self.world.capital(county), county == home))
                if realms is None or county in realms:
                    out.append(realm(realms, county))
                row = self.world.titles[key or county]
                above = [titled(title, self.world.titles[title], self.words) for title in reversed(row.get('chain', []))]
                out += [said for said in (de_jure(above),
                                          self.in_regions(county, TUNING['player_regions']),
                                          self.in_regions(county, TUNING['game_regions'])) if said]
                out.append(neighbours([self.world.name(one) for one in self.world.neighbours.get(county, set())]))
                out += [said for said in (self.across(county), self.edge(county)) if said]
                out += self.rings(county)
        return out
