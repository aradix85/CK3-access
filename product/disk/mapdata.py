"""The static map layer: where a county is, what it borders, and how far away things are.

Disk only. It never opens a save and never talks to the game, which is the whole point: this is
the half of the answer that is the same for every player and can be worked out before anything is
running. The landed titles are read the way the engine merges them, mods included; the map files
themselves come from the game folder, so a mod that redraws the map is not read.

Nothing here is kept on disk. The province centres and the adjacency come out of `provinces.png` in
a few seconds, and a cached copy would be a file that quietly disagrees with the player's own map
after a patch or a new mod. Derive rather than write down; within a run the titles are read once.

**Days follow the rule of the game** (measured 12 December 2026 against the arrival the game itself
estimated, in the travel plans of three saves, `journeys.py`): per step of the fastest route over
neighbouring provinces, the distance between their middles over the traveller's speed from a land
or a water province, slowed by the terrain left, plus the days to embark and to disembark - the
speeds and days from NTravel in common/defines, the terrain from common/province_terrain and
common/terrain_types. On a traveller's own speed that lies a median 6.3 percent from the game; at
the median traveller, which is what the reader can know, 11.8 (13 December 2026).

Kilometres follow the map, not the globe: one scale for all of it, so that a distance keeps step
with the travel days the game counts in pixels and with what a sighted player sees (her decision,
9 December 2026). The map itself has no single scale - over 134 counties with a known real place it
runs from 1.2 km per pixel around England and the Volga to 2.4 in Arabia, Africa and Southeast
Asia - so the one scale is the median over every pair of those anchors, derived from the map as it
is: 1.757 on 1.21.1.1, a median 10 percent off the real distance, up to 22 too long in western
Europe and 17 too short in Africa. The anchors sit in `map_anchors.json`: the real place of 134
counties, from Wikipedia, each within 25 km of a second list made apart from it.
"""
import collections
import functools
import heapq
import itertools
import json
import math
import os
import pathlib
import re
import statistics
from typing import Required, TypedDict

import numpy
from numpy.typing import NDArray
from PIL import Image

from product import paths, terminal
from product.disk import database, gamewords, guiparse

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


def _map_file(name: str) -> str:
    return os.path.join(paths.require('GAME'), 'game', 'map_data', name)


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


def province_colours() -> dict[int, int]:
    """Colour -> province number, from `definition.csv`. The colour is the only link between the
    image and a number, so a province whose colour is missing here cannot exist on the map."""
    out: dict[int, int] = {}
    with open(_map_file('definition.csv'), encoding='utf-8', errors='replace') as file:
        for line in file:
            parts = line.strip().split(';')
            if len(parts) >= 5 and parts[0].isdigit() and int(parts[0]) > 0:
                red, green, blue = (int(p) for p in parts[1:4])
                out[(red << 16) | (green << 8) | blue] = int(parts[0])
    return out


def province_keys() -> dict[int, str]:
    """Province number -> its key in `definition.csv`, which the localisation names: a river or a
    sea has no title, but `river_thames` is "River Thames" (read 13 December 2026, 1.21.1.1)."""
    out: dict[int, str] = {}
    with open(_map_file('definition.csv'), encoding='utf-8', errors='replace') as file:
        for line in file:
            parts = line.strip().split(';')
            if len(parts) >= 5 and parts[0].isdigit() and int(parts[0]) > 0:
                out[int(parts[0])] = parts[4]
    return out


def regions() -> dict[str, dict[str, list[str]]]:
    """Region key -> what `map_data/geographical_regions` puts in it, by kind: titles per tier,
    provinces, and other regions; the last file to name a key wins."""
    out: dict[str, dict[str, list[str]]] = {}
    folder = _map_file('geographical_regions')
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.txt'):
            continue
        for entry in guiparse.parse(pathlib.Path(folder, name).read_text(encoding='utf-8-sig', errors='replace')):
            if entry['key'] and entry['body'] is not None:
                out[entry['key']] = {child['key']: [item['value'] for item in child['body'] or [] if item['value']]
                                     for child in entry['body'] if child['key'] and child['body'] is not None}
    return out


def holy_site_counties() -> dict[str, str]:
    """Holy site key -> the county it lies in, from `common/religion/holy_site_types`; the game
    calls a holy site a county, held by whoever holds that county."""
    out: dict[str, str] = {}
    for _, _, full in database.files('religion/holy_site_types'):
        for entry in guiparse.read(full):
            county = _value(entry, 'county') if entry['key'] and entry['body'] is not None else None
            if entry['key'] and county:
                out[entry['key']] = county
    return out


def holy_war_casus_belli() -> dict[str, bool]:
    """Casus belli key -> whether it is a great holy war, for every casus belli the game flags as a
    holy war in `common/casus_belli_types`: `is_holy_war = yes` or `is_great_holy_war = yes`."""
    return {entry['key']: _value(entry, 'is_great_holy_war') == 'yes'
            for _, _, full in database.files('casus_belli_types') for entry in guiparse.read(full)
            if entry['key'] and entry['body'] is not None
            and 'yes' in (_value(entry, 'is_holy_war'), _value(entry, 'is_great_holy_war'))}


def province_image() -> NDArray[numpy.int32]:
    """The map as province numbers, one per pixel.

    The check that can fail is that every pixel resolves: measured 1 September 2026, zero of the
    42467328 pixels carried a colour the definitions do not list. If that ever stops holding, the
    image and the definitions have come apart and nothing below this line means anything.
    """
    lookup = numpy.zeros(1 << 24, dtype=numpy.int32)
    for colour, number in province_colours().items():
        lookup[colour] = number
    Image.MAX_IMAGE_PIXELS = None       # the map is larger than PIL's guard against decompression bombs
    image = numpy.asarray(Image.open(_map_file('provinces.png')), dtype=numpy.uint8)
    packed = ((image[:, :, 0].astype(numpy.int32) << 16)
              | (image[:, :, 1].astype(numpy.int32) << 8) | image[:, :, 2].astype(numpy.int32))
    numbers: NDArray[numpy.int32] = lookup[packed]
    unknown = int((numbers == 0).sum())
    if unknown:
        raise AssertionError(f'{int(unknown)} pixels carry a colour definition.csv does not list; the image '
                             'and the definitions have come apart')
    return numbers


def centres(numbers: NDArray[numpy.int32] | None = None) -> dict[int, tuple[float, float]]:
    """Province number -> (x, y), the mean of its pixels.

    The mean of a concave shape can fall outside it, and for a bearing and a rough distance that
    does not matter. Do not use this to decide whether a point is inside a province.
    """
    numbers = province_image() if numbers is None else numbers
    height, width = numbers.shape
    highest = int(numbers.max())
    count = numpy.bincount(numbers.ravel(), minlength=highest + 1)
    columns = numpy.tile(numpy.arange(width, dtype=numpy.float64), height)
    rows = numpy.repeat(numpy.arange(height, dtype=numpy.float64), width)
    sum_x = numpy.bincount(numbers.ravel(), weights=columns, minlength=highest + 1)
    sum_y = numpy.bincount(numbers.ravel(), weights=rows, minlength=highest + 1)
    return {number: (sum_x[number] / count[number], sum_y[number] / count[number])
            for number in range(1, highest + 1) if count[number]}


def touching(numbers: NDArray[numpy.int32] | None = None) -> set[tuple[int, int]]:
    """Every pair of provinces whose pixels lie next to each other.

    Four-neighbour, because a diagonal touch is a corner and not a border. Packed into one integer
    per pair so that `unique` does the counting; a Python loop over the differing pixels is minutes
    where this is seconds. The packing takes its room from the image: one past the highest province
    number on it (13474 on 1.21.0.3; a fixed 20000 stood here until 23 November 2026, and a map
    grown past it would have folded two pairs into one without a word).
    """
    numbers = province_image() if numbers is None else numbers
    spread = int(numbers.max()) + 1
    out: set[tuple[int, int]] = set()
    for left, right in ((numbers[:, :-1], numbers[:, 1:]), (numbers[:-1, :], numbers[1:, :])):
        differ = left != right
        low = numpy.minimum(left[differ], right[differ]).astype(numpy.int64)
        high = numpy.maximum(left[differ], right[differ]).astype(numpy.int64)
        for packed in numpy.unique(low * spread + high).tolist():
            out.add((packed // spread, packed % spread))
    return out


def special_links() -> list[tuple[int, int, str]]:
    """The connections the image cannot show: straits and ferries from `adjacencies.csv`."""
    out: list[tuple[int, int, str]] = []
    with open(_map_file('adjacencies.csv'), encoding='utf-8', errors='replace') as file:
        for line in file:
            parts = line.strip().split(';')
            if len(parts) > 3 and parts[0].isdigit() and parts[1].isdigit():
                out.append((int(parts[0]), int(parts[1]), parts[2]))
    return out


KINDS = ('sea_zones', 'river_provinces', 'lakes', 'impassable_mountains', 'impassable_seas')
# A line of `default.map` that gives provinces a kind: `sea_zones = RANGE { 632 641 }` from one
# number to the other, `lakes = LIST { 1080 1088 }` or `list` each one named.
KIND_LINE = re.compile(r'^\s*(\w+)\s*=\s*(RANGE|LIST)\s*\{([^}]*)\}', re.MULTILINE | re.IGNORECASE)


def province_kinds() -> dict[int, str]:
    """Province number -> what it is, from `default.map`: sea, lake, river, impassable.

    Only the kinds `default.map` names are in here. A province it does not name is ordinary land,
    and that is an absence rather than a finding. **A list counts as much as a range:** until
    13 December 2026 only a range was read, and 793 provinces had no kind on 1.21.1.1 - 681
    impassable mountains and wastes, the Siberian Wastes and the Eastern Sahara among them, 46
    rivers, 34 lakes, 21 seas and 11 impassable seas - so a route could cross them. A province
    the file names twice takes the later line, as it is read: 1080, 1088 and 13158 are lakes and
    then impassable mountains.
    """
    out: dict[int, str] = {}
    text = pathlib.Path(_map_file('default.map')).read_text(encoding='utf-8', errors='replace')
    for found in KIND_LINE.finditer(text):
        if found.group(1) not in KINDS:
            continue
        numbers = [int(n) for n in found.group(3).split() if n.isdigit()]
        if found.group(2).upper() == 'RANGE':
            numbers = list(range(numbers[0], numbers[1] + 1))
        for number in numbers:
            out[number] = found.group(1)
    return out


# What a traveller crosses by ship, and what nobody crosses, as `province_kinds` names them.
WATER = ('sea_zones', 'river_provinces', 'lakes')
IMPASSABLE = ('impassable_mountains', 'impassable_seas')


def _top_values(branch: str) -> dict[str, str]:
    """Every top-level `key = value` of one folder of common, in load order, the last one winning."""
    out: dict[str, str] = {}
    for _, _, full in database.files(branch):
        for entry in guiparse.read(full):
            if entry['body'] is None and entry['key'] and entry.get('value'):
                out[entry['key']] = entry['value'] or ''
    return out


def province_terrains() -> dict[str, str]:
    """Province number, as text, -> its terrain, from common/province_terrain; and the defaults the
    game gives a province it does not name, under `default_land`, `default_sea` and
    `default_coastal_sea`."""
    return _top_values('province_terrain')


def terrain_speeds() -> dict[str, float]:
    """Terrain -> how fast one moves over it, `movement_speed` in common/terrain_types, 1 where a
    terrain names none (as `_terrains.info` says)."""
    out: dict[str, float] = {}
    for _, _, full in database.files('terrain_types'):
        for entry in guiparse.read(full):
            if entry['key'] and entry['body'] is not None:
                speed = _value(entry, 'movement_speed')
                out[entry['key']] = float(speed) if speed else 1.0
    return out


def travel_defines() -> dict[str, float]:
    """The numbers of `NTravel` in common/defines, the last file that sets one winning: the base
    speed from a land and from a water province, and the days added to embark and to disembark."""
    out: dict[str, float] = {}
    for _, _, full in database.files('defines'):
        for entry in guiparse.read(full):
            if entry['key'] == 'NTravel':
                for child in entry['body'] or []:
                    key, value = child['key'], child.get('value')
                    if key and child['body'] is None and value and re.fullmatch(r'-?[\d.]+', value):
                        out[key] = float(value)
    return out


# Hegemony sits above empire: `h_china` holds empires, `h_roman_empire` stands alone. Without it the
# running game's first titles read as keys no file carries, and every Chinese chain lacked its top
# (measured 21 October 2026, 1.20.1.1).
TIERS = {'h': 'hegemony', 'e': 'empire', 'k': 'kingdom', 'd': 'duchy', 'c': 'county', 'b': 'barony'}


class Title(TypedDict, total=False):
    """One landed title. `tier`, `chain`, `name` and `names` are on every title `titles` returns;
    `capital` only where the files name one, `province` only on a barony that has one,
    `provinces` only on a county, and `definite` where the files say so."""
    tier: Required[str]
    chain: list[str]
    capital: str
    province: int
    provinces: list[int]
    cultural: list[str]         # the keys of its cultural names, as `landed_titles` gives them
    name: str
    names: list[str]            # every name the game can show for it: its own, then the cultural ones
    definite: bool              # `definite_form`: the game shows its name alone, Holy Roman Empire


def _value(block: guiparse.Entry, key: str) -> str | None:
    for child in block.get('body') or []:
        if child['key'] == key:
            return child.get('value')
    return None


@functools.cache
def titles() -> dict[str, Title]:
    """Title key -> what it is, what land sits under it, which title it calls its capital, the de
    jure titles above it, and its name. Read once a run: the map and the proof of the title
    numbering (`numbering.on_disk`) both ask, and nobody writes into it.

    The de jure chain is not a field: it is where the title sits in the nesting of
    `landed_titles`, so it comes out of the walk for free. Measured 1 September 2026: 17620 titles,
    of which 11297 baronies carry a province, 3476 counties carry baronies and none of them lacks a
    chain. 2804 titles name a capital and every one of those capitals is a county, so the way from
    a title to a place is one hop rather than a walk.

    **A later file that names a county without baronies does not empty it.** Mods do that to add a
    single line, and overwriting on every mention cost 1228 counties their provinces before this
    rule was here.
    """
    out: dict[str, Title] = {}

    def walk(blocks: list[guiparse.Entry], chain: list[str]) -> None:
        for block in blocks:
            key = block.get('key') or ''
            body = block['body'] or []
            tier = TIERS.get(key[:1]) if key[1:2] == '_' else None
            below = chain + [key] if tier else chain
            if tier:
                row = out.setdefault(key, {'tier': tier})
                row['chain'] = chain
                capital = _value(block, 'capital')
                if capital:
                    row['capital'] = capital
                definite = _value(block, 'definite_form')
                if definite:
                    row['definite'] = definite == 'yes'
                for child in body:
                    if child['key'] == 'cultural_names':
                        row.setdefault('cultural', []).extend(
                            value for entry in child.get('body') or [] if (value := entry.get('value')))
                if tier == 'barony':
                    number = _value(block, 'province')
                    if number and number.isdigit():
                        row['province'] = int(number)
                if tier == 'county':
                    provinces = []
                    for child in body:
                        if (child.get('key') or '').startswith('b_'):
                            number = _value(child, 'province')
                            if number and number.isdigit():
                                provinces.append(int(number))
                    if provinces or 'provinces' not in row:
                        row['provinces'] = provinces
            if body:
                walk(body, below)

    for _, _, full in database.files('landed_titles'):
        walk(guiparse.parse(pathlib.Path(full).read_text(encoding='utf-8-sig', errors='replace')), [])
    names = gamewords.localization()
    for key, row in out.items():
        row['name'] = names.get(key, key)
        row['names'] = list(dict.fromkeys([row['name'], *(names[other] for other in row.get('cultural', [])
                                                           if other in names)]))
    return out


class Map:
    """Everything the static layer knows, built once and asked many times.

    Building walks the province image twice and the title files once, a few seconds in all. Hold on
    to one of these rather than calling the functions above per question.
    """

    def __init__(self) -> None:
        numbers = province_image()
        self.centres = centres(numbers)
        self.kinds = province_kinds()
        self.titles = titles()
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
        borders, links = touching(numbers), special_links()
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
        self.keys = province_keys()
        self.regions = regions()
        # Title -> the counties under it, to place a region that names duchies or kingdoms.
        self.under: collections.defaultdict[str, set[str]] = collections.defaultdict(set)
        for county in self.counties:
            for title in (county, *self.titles[county].get('chain', [])):
                self.under[title].add(county)
        self._held: dict[str, set[str]] = {}
        # The provinces a traveller steps between, and how fast one leaves each.
        self.adjacent: collections.defaultdict[int, set[int]] = collections.defaultdict(set)
        for one, two in pairs:
            if self.kinds.get(one) not in IMPASSABLE and self.kinds.get(two) not in IMPASSABLE:
                self.adjacent[one].add(two)
                self.adjacent[two].add(one)
        self.travel = travel_defines()
        factor = json.loads(TRAVEL.read_text(encoding='utf-8'))['traveller_factor']
        self.land = self.travel['BASE_TRAVEL_SPEED_LAND'] * factor
        self.water_speed = self.travel['BASE_TRAVEL_SPEED_WATER'] * factor
        named, speeds = province_terrains(), terrain_speeds()
        self.pace: dict[int, float] = {}
        for province in self.centres:
            terrain = named.get(str(province))
            if terrain is None and self.kinds.get(province) in WATER:
                coastal = any(self.kinds.get(other) not in WATER for other in self.adjacent[province])
                terrain = named['default_coastal_sea' if coastal else 'default_sea']
            self.pace[province] = speeds.get(terrain or named['default_land'], 1.0)

    def step_days(self, one: int, two: int, land: float, water: float) -> float:
        """Days from one province to the next, by the rule of the game: the distance between their
        middles over the speed of the traveller from a land or a water province, slowed by the
        terrain left, plus the days to embark onto water or to disembark from it."""
        wet, wet_next = self.kinds.get(one) in WATER, self.kinds.get(two) in WATER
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
        """The county a title stands on, which is what turns a title held in the game into a place.

        A barony sits in one, a county with land is one, and everything above names a capital on
        disk - and every capital in the files is a county, so this is one hop and not a walk.
        Measured 1 September 2026: 17577 of the 17620 titles land on a county. The 43 that do not
        are titular duchies, kingdoms and empires that name no capital, k_ottoman and the beyliks
        among them; a title with no land under it has no place, and that is an answer rather than
        a gap.
        """
        row = self.titles.get(title)
        if row is None:
            return None
        if 'province' in row:
            return self.county_of.get(row['province'])
        if row.get('provinces'):
            return title
        return row.get('capital')

    def held(self, region: str) -> set[str]:
        """The counties a region of the game holds: those it names, those under the titles it
        names, those its provinces lie in, and those of the regions it holds. De jure as the files
        give it, as the game itself takes it (its own note in `_geographical_regions.info`)."""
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
        """Eight points from one province to another. North is up, so y runs the other way round.
        No two provinces share their middle, so there is always a direction between two (counted
        13 December 2026, 1.21.1.1: none of 12955, where rounded to a pixel one pair does)."""
        here, there = self.centres[start], self.centres[goal]
        east, north = float(there[0] - here[0]), float(here[1] - there[1])
        if abs(east) < DIAGONAL_MARGIN * abs(north):
            east = 0
        elif abs(north) < DIAGONAL_MARGIN * abs(east):
            north = 0
        sign = ((east > 0) - (east < 0), (north > 0) - (north < 0))
        return COMPASS[sign]

def main() -> None:
    """The counts of the layer, and a few distances, to judge the numbers by. What a player hears
    of a place is `places.py`."""
    terminal.utf8()
    world = Map()
    print(f'{len(world.centres)} provinces on the map, {len(world.county_of and set(world.county_of.values()))} counties with land, {len(world.neighbours)} with neighbours, {len(world.titles)} titles')
    placed = sum(1 for title in world.titles if world.county_for(title))
    print(f'{int(placed)} of {len(world.titles)} titles land on a county')
    for title in ('b_praha', 'd_bohemia', 'k_bohemia', 'e_west_slavia', 'k_ottoman'):
        print(f'   {title} sits on {world.county_for(title)}')
    for one, two in (('c_praha', 'c_roma'), ('c_praha', 'c_middlesex'), ('c_roma', 'c_toledo')):
        start, goal = world.capital(one), world.capital(two)
        if start is None or goal is None:
            print(f'   {one} or {two} has no place on the map')
            continue
        _pixels, km, days = world.apart(start, goal)
        print(f'   {world.name(two)} lies {world.bearing(start, goal)} of {world.name(one)}, {int(round(km, -1))} km, '
              f'{"no route" if days is None else f"{round(days)} days"}')


if __name__ == '__main__':
    main()
