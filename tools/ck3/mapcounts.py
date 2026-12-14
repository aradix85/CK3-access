"""Prints the counts of the map layer and a few distances, to judge the numbers by.

Usage:  python -m tools.ck3.mapcounts
"""

from product.disk import mapdata
from product.voice import terminal


def main() -> None:
    """The counts of the map layer and a few distances; what a player hears of a place is `places`."""
    terminal.utf8()
    world = mapdata.Map()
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
