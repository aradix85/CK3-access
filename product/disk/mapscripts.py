"""The game's script files the map rests on: landed titles, regions, holy sites, holy wars,
terrain and the defines of travel.
"""
import functools
import os
import pathlib
import re
from typing import Required, TypedDict

from product.disk import database, gamewords, guiparse, mapfiles


def regions() -> dict[str, dict[str, list[str]]]:
    """Region key -> what `map_data/geographical_regions` puts in it, by kind: titles per tier,
    provinces, and other regions; the last file to name a key wins."""
    out: dict[str, dict[str, list[str]]] = {}
    folder = mapfiles.map_file('geographical_regions')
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
    """One landed title: `tier` always, `chain`, `name` and `names` on every title `titles` returns, and
    the rest where the files give it."""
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
    """Title key -> its tier, land, capital, de jure chain from the nesting of `landed_titles`, and
    names, read once a run, a later file that names a county without baronies not emptying it.

    17620 titles, 11297 baronies with a province and 3476 counties, every capital a county
    (1 September 2026)."""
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
