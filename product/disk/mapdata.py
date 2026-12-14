"""The static map layer: where a county is, what it borders, and how far and how many days away
things are, from the game's files alone.

The days follow the game's rule, at the median traveller a median 11.8 percent from the game's
own estimate (13 December 2026).
"""
import collections
import heapq
import itertools
import json
import math
import pathlib
import statistics

from product.disk import mapfiles, mapscripts

ANCHORS = pathlib.Path(__file__).with_name('map_anchors.json')
EARTH_RADIUS_KM = 6371.0
# How much faster than the base speeds of the game the traveller goes, whom the days are counted
# for: the median of the travellers in the saves, since the reader does not know the player's own
# speed (`travel.json`, with its measurement).
TRAVEL = pathlib.Path(__file__).with_name('travel.json')
# Eight equal sectors: a bearing counts as an axis while the other axis is less than tan 22.5 degrees
# of it, so every word covers the bearings nearest to it. Measured against the true angle on the map
# over 20,000 pairs of land provinces (9 November 2026): a mean error of 11.2 degrees and at most
# 22.5, where a fifth - Agami's rule - gave 14.6 and up to 33.7, and named the wrong one of the eight
# words for 29 percent of the pairs.
DIAGONAL_MARGIN = math.tan(math.radians(22.5))
# The eight directions by the signs of east and north, each said by `direction_` and its name in
# the language file (`wording`).
COMPASS = {(0, 1): 'north', (0, -1): 'south', (1, 0): 'east', (-1, 0): 'west',
           (1, 1): 'northeast', (-1, 1): 'northwest', (1, -1): 'southeast',
           (-1, -1): 'southwest'}


def great_circle(one: tuple[float, float], two: tuple[float, float]) -> float:
    """Kilometres between two (latitude, longitude) places on the globe."""
    lat1, lon1, lat2, lon2 = (math.radians(v) for v in (*one, *two))
    half = (math.sin((lat2 - lat1) / 2) ** 2
            + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(half))


def map_scale(points: dict[str, tuple[float, float]], places: dict[str, tuple[float, float]]) -> float:
    """Kilometres per pixel for the whole map: the median over every pair of anchors of their real
    distance over their distance on the map."""
    return statistics.median(great_circle(places[one], places[two]) / math.dist(points[one], points[two])
                             for one, two in itertools.combinations(points, 2))


class Map:
    """Everything the static layer knows, built once and asked many times, in a few seconds."""

    def __init__(self) -> None:
        numbers = mapfiles.province_image()
        self.centres = mapfiles.centres(numbers)
        self.kinds = mapfiles.province_kinds()
        self.titles = mapscripts.titles()
        self.counties = {key: row for key, row in self.titles.items()
                         if row['tier'] == 'county'}
        self.county_of: dict[int, str] = {}
        for key, row in self.counties.items():
            for province in row.get('provinces') or []:
                self.county_of[province] = key
        # An anchor the map no longer carries drops out; the claim on their number says so.
        places = {key: (place[0], place[1])
                  for key, place in json.loads(ANCHORS.read_text(encoding='utf-8')).items()}
        self.anchor_points = {key: point for key in places if (point := self.where(key))}
        self.km_per_pixel = map_scale(self.anchor_points, places)
        # A county's land neighbours share a border on the image; a strait or a crossing of a great
        # river in `adjacencies.csv` joins two counties across water, which is said apart.
        self.neighbours: collections.defaultdict[str, set[str]] = collections.defaultdict(set)
        self.across: collections.defaultdict[str, dict[str, str]] = collections.defaultdict(dict)
        self.water: collections.defaultdict[str, collections.Counter[str]] = (
            collections.defaultdict(collections.Counter))
        self.shores: collections.defaultdict[str, set[int]] = collections.defaultdict(set)
        borders, links = mapfiles.touching(numbers), mapfiles.special_links()
        for one, two in borders:
            for own, other, number in ((self.county_of.get(one), self.county_of.get(two), two),
                                       (self.county_of.get(two), self.county_of.get(one), one)):
                if own is None:
                    continue
                if other is not None and other != own:
                    self.neighbours[own].add(other)
                elif other is None:
                    self.water[own][self.kinds.get(number, 'unnamed')] += 1
                    self.shores[own].add(number)
        for one, two, how in links:
            first, second = self.county_of.get(one), self.county_of.get(two)
            if first and second and first != second:
                for own, other in ((first, second), (second, first)):
                    if other not in self.neighbours.get(own, set()):
                        self.across[own][other] = how
        pairs = borders | {(a, b) for a, b, _ in links}
        self.keys = mapfiles.province_keys()
        self.regions = mapscripts.regions()
        # Title -> the counties under it, to place a region that names duchies or kingdoms.
        self.under: collections.defaultdict[str, set[str]] = collections.defaultdict(set)
        for county in self.counties:
            for title in (county, *self.titles[county].get('chain', [])):
                self.under[title].add(county)
        self._held: dict[str, set[str]] = {}
        # The provinces a traveller steps between, and how fast one leaves each.
        self.adjacent: collections.defaultdict[int, set[int]] = collections.defaultdict(set)
        for one, two in pairs:
            if self.kinds.get(one) not in mapfiles.IMPASSABLE and self.kinds.get(two) not in mapfiles.IMPASSABLE:
                self.adjacent[one].add(two)
                self.adjacent[two].add(one)
        self.travel = mapscripts.travel_defines()
        factor = json.loads(TRAVEL.read_text(encoding='utf-8'))['traveller_factor']
        self.land = self.travel['BASE_TRAVEL_SPEED_LAND'] * factor
        self.water_speed = self.travel['BASE_TRAVEL_SPEED_WATER'] * factor
        named, speeds = mapscripts.province_terrains(), mapscripts.terrain_speeds()
        self.pace: dict[int, float] = {}
        for province in self.centres:
            terrain = named.get(str(province))
            if terrain is None and self.kinds.get(province) in mapfiles.WATER:
                coastal = any(self.kinds.get(other) not in mapfiles.WATER for other in self.adjacent[province])
                terrain = named['default_coastal_sea' if coastal else 'default_sea']
            self.pace[province] = speeds.get(terrain or named['default_land'], 1.0)

    def step_days(self, one: int, two: int, land: float, water: float) -> float:
        """Days from one province to the next, by the rule of the game: the distance between their
        middles over the speed of the traveller from a land or a water province, slowed by the
        terrain left, plus the days to embark onto water or to disembark from it."""
        wet, wet_next = self.kinds.get(one) in mapfiles.WATER, self.kinds.get(two) in mapfiles.WATER
        days = math.dist(self.centres[one], self.centres[two]) / ((water if wet else land) * self.pace[one])
        if wet_next and not wet:
            days += self.travel['TRAVEL_EMBARK_COST']
        if wet and not wet_next:
            days += self.travel['TRAVEL_DISEMBARK_COST']
        return days

    def fastest(self, start: int, goal: int, land: float, water: float) -> float | None:
        """Days along the fastest route from one province to another, or None when none leads
        there: the cheapest chain of neighbours by `step_days`."""
        best = {start: 0.0}
        waiting = [(0.0, start)]
        while waiting:
            days, at = heapq.heappop(waiting)
            if at == goal:
                return days
            if days > best[at]:
                continue
            for after in self.adjacent[at]:
                total = days + self.step_days(at, after, land, water)
                if total < best.get(after, math.inf):
                    best[after] = total
                    heapq.heappush(waiting, (total, after))
        return None

    def name(self, county: str) -> str:
        row = self.counties.get(county)
        return (row.get('name') if row else None) or county

    def county_for(self, title: str) -> str | None:
        """The county a title stands on: its barony's, itself when it has land, or the capital it names.

        17577 of 17620 titles land on a county, the rest titular titles naming no capital
        (1 September 2026)."""
        row = self.titles.get(title)
        if row is None:
            return None
        if 'province' in row:
            return self.county_of.get(row['province'])
        if row.get('provinces'):
            return title
        return row.get('capital')

    def held(self, region: str) -> set[str]:
        """The counties a region of the game holds: those it names, those under the titles it names
        de jure as the files give it, those its provinces lie in, and those of the regions it holds.

        De jure is how the game itself takes it (its own note in `_geographical_regions.info`)."""
        if region not in self._held:
            self._held[region] = set()          # a loop holds nothing more the second time round
            parts = self.regions.get(region, {})
            found = {county for kind in ('counties', 'duchies', 'kingdoms', 'empires', 'hegemonies')
                     for title in parts.get(kind, []) for county in self.under.get(title, set())}
            found |= {county for number in parts.get('provinces', [])
                      if number.isdigit() and (county := self.county_of.get(int(number)))}
            for inner in parts.get('regions', []):
                found |= self.held(inner)
            self._held[region] = found
        return self._held[region]

    def ring(self, county: str, steps: int) -> list[str]:
        """The counties exactly this many steps away, over land neighbours and crossings both."""
        seen, edge = {county}, {county}
        for _ in range(steps):
            edge = {other for one in edge for other in self.neighbours.get(one, set()) | set(self.across.get(one, {}))} - seen
            seen |= edge
        return sorted(edge)

    def capital(self, county: str) -> int | None:
        """The province that stands for a county: its capital barony's, when the map has it."""
        row = self.counties.get(county)
        provinces = row.get('provinces') if row else None
        return provinces[0] if provinces and provinces[0] in self.centres else None

    def where(self, county: str) -> tuple[float, float] | None:
        """The point of a county: the mean of its capital barony's province."""
        province = self.capital(county)
        if province is None:
            return None
        x, y = self.centres[province]
        return float(x), float(y)          # plain floats: numpy booleans do not subtract

    def apart(self, start: int, goal: int) -> tuple[float, float, float | None]:
        """(pixels, kilometres, days) between two provinces: the straight line between their
        middles, and the days of the median traveller along the fastest route between them, or
        None for the days when no route leads there."""
        pixels = math.dist(self.centres[start], self.centres[goal])
        return pixels, pixels * self.km_per_pixel, self.fastest(start, goal, self.land, self.water_speed)

    def bearing(self, start: int, goal: int) -> str:
        """Eight points from one province to another, north up.

        No two provinces share their middle on 1.21.1.1, so there is always a direction
        (13 December 2026)."""
        here, there = self.centres[start], self.centres[goal]
        east, north = float(there[0] - here[0]), float(here[1] - there[1])
        if abs(east) < DIAGONAL_MARGIN * abs(north):
            east = 0
        elif abs(north) < DIAGONAL_MARGIN * abs(east):
            north = 0
        sign = ((east > 0) - (east < 0), (north > 0) - (north < 0))
        return COMPASS[sign]
