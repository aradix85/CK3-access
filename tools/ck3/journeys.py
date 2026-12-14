"""The travel time of the map layer against the game's own estimate, in the travel plans of saves.

A plan in a save carries where it left from and on which day, the route as provinces (those
passed and those still ahead), the speed of the traveller from land and from water, and per
destination the arrival the game estimated and its place in the route (read 12 December 2026 in
Ghur played, 1.21.0.3). **Only a first leg not yet arrived is measured.** Before a later destination
the stay at the one before counts; and once a traveller has arrived, the speed the plan holds is no
longer the one of the road: over all 579 first legs of three saves the rule lay a median 8.4
percent off, over the 153 not arrived 6.3. The game estimates at departure: counted from the day of
the save along the rest of the route, from the province last passed, the same legs lay 12.4
percent off (13 December 2026, with every kind of province `default.map` names).

Three answers are laid beside the game's: the rule on the game's own route at the traveller's own
speed (`Map.step_days`), the fastest route over our neighbours at that speed (`Map.fastest`), and
that route at the median traveller (`travel.txt`), which is what the reader says. And the median
factor of the travellers over the base speeds, which `travel.txt` keeps.

Usage: python -m tools.ck3.journeys <save> [<save> ...]
"""
import re
import statistics
import sys
from typing import TypedDict

from product.disk import mapdata
from product.voice import terminal
from tools.ck3 import savegame

PLAN = re.compile(r'\n\t\t\d+=\{')
DATE = r'(-?\d+)\.(\d+)\.(\d+)'
MONTHS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)      # the game has no leap years


class Leg(TypedDict):
    """The first leg of one plan: its route, the traveller's speeds and the days the game estimated."""
    route: list[int]
    land: float
    water: float
    days: int


def day_of(text: str) -> int:
    """A date of the game as days since the year 0."""
    found = re.fullmatch(DATE, text)
    if found is None:
        raise ValueError(f'{text!r} is no date of the game')
    year, month, day = (int(part) for part in found.groups())
    return year * 365 + sum(MONTHS[:month - 1]) + day - 1


def legs(save: str) -> tuple[list[Leg], int]:
    """The first legs not yet arrived of the plans of one save, and how many plans gave none: not
    left yet, arrived, no estimate, or a route that does not end at its destination."""
    found = savegame.block(savegame.unpack(savegame.named(save)), 'travel_plans') or ''
    out: list[Leg] = []
    skipped = 0
    for plan in PLAN.split(found)[1:]:
        left = re.search(r'departure_date=(\S+)', plan)
        start = re.search(r'departure_location=(\d+)', plan)
        first = re.search(r'index=0\s+arrival_date=(\S+)\s+estimated_arrival_date=(\S+)\s+departure_date=\S+\s+'
                          r'province=(\d+)\s+path_index=(\d+)', plan)
        passed = re.search(r'visited_locations=\{([\d\s]*)\}', plan)
        ahead = re.search(r'\bpath=\{([\d\s]*)\}', plan)
        land = re.search(r'current_land_speed=([\d.]+)', plan)
        water = re.search(r'current_water_speed=([\d.]+)', plan)
        if (not (left and start and first and ahead and land and water) or left.group(1).startswith('-1')
                or first.group(2).startswith('-1') or not first.group(1).startswith('-1')):
            skipped += 1
            continue
        route = [int(start.group(1)), *(int(n) for n in (passed.group(1).split() if passed else [])),
                 *(int(n) for n in ahead.group(1).split())]
        at = int(first.group(4))
        days = day_of(first.group(2)) - day_of(left.group(1))
        if at >= len(route) or route[at] != int(first.group(3)) or at == 0 or days <= 0:
            skipped += 1
            continue
        out.append({'route': route[:at + 1], 'land': float(land.group(1)), 'water': float(water.group(1)),
                    'days': days})
    return out, skipped


def spread(ours: list[float], theirs: list[int]) -> str:
    """How far the answers lie from the game's, as a share of the game's."""
    ranked = sorted(abs(one - two) / two for one, two in zip(ours, theirs, strict=True))
    return (f'median {100 * statistics.median(ranked):.1f}%, ninetieth percentile '
            f'{100 * ranked[int(0.9 * (len(ranked) - 1))]:.1f}%, worst {100 * ranked[-1]:.1f}%')


def main() -> None:
    terminal.utf8()
    world = mapdata.Map()
    every: list[Leg] = []
    for save in sys.argv[1:]:
        found, skipped = legs(save)
        print(f'{save}: {len(found)} first legs not yet arrived, {skipped} plans without one')
        every += found
    theirs = [leg['days'] for leg in every]
    rule, own, typical = [], [], []
    for leg in every:
        steps = list(zip(leg['route'], leg['route'][1:], strict=False))
        rule.append(sum(world.step_days(one, two, leg['land'], leg['water']) for one, two in steps))
        start, goal = leg['route'][0], leg['route'][-1]
        own.append(world.fastest(start, goal, leg['land'], leg['water']) or 0.0)
        typical.append(world.fastest(start, goal, world.land, world.water_speed) or 0.0)
    factor = statistics.median(leg['land'] for leg in every) / world.travel['BASE_TRAVEL_SPEED_LAND']
    print(f'{len(every)} legs; the travellers go a median {factor:.3f} times the base speed from land')
    print(f'the rule on the route of the game, own speed: {spread(rule, theirs)}')
    print(f'our fastest route, own speed:                 {spread(own, theirs)}')
    print(f'our fastest route, the median traveller:      {spread(typical, theirs)}')


if __name__ == '__main__':
    main()
