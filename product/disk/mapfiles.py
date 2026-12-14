"""The map files of the game: the province image and its definitions, the borders and crossings,
and the kind of each province.
"""
import os
import pathlib
import re

import numpy
from numpy.typing import NDArray
from PIL import Image

from product import paths


def map_file(name: str) -> str:
    return os.path.join(paths.require('GAME'), 'game', 'map_data', name)


def province_colours() -> dict[int, int]:
    """Colour -> province number, from `definition.csv`, the one link between the image and a
    number."""
    out: dict[int, int] = {}
    with open(map_file('definition.csv'), encoding='utf-8', errors='replace') as file:
        for line in file:
            parts = line.strip().split(';')
            if len(parts) >= 5 and parts[0].isdigit() and int(parts[0]) > 0:
                red, green, blue = (int(p) for p in parts[1:4])
                out[(red << 16) | (green << 8) | blue] = int(parts[0])
    return out


def province_keys() -> dict[int, str]:
    """Province number -> its key in `definition.csv`, which the localisation names, `river_thames`
    as "River Thames"."""
    out: dict[int, str] = {}
    with open(map_file('definition.csv'), encoding='utf-8', errors='replace') as file:
        for line in file:
            parts = line.strip().split(';')
            if len(parts) >= 5 and parts[0].isdigit() and int(parts[0]) > 0:
                out[int(parts[0])] = parts[4]
    return out


def province_image() -> NDArray[numpy.int32]:
    """The map as province numbers, one per pixel, stopping when a pixel carries a colour the
    definitions do not list.

    None of the 42,467,328 pixels did (1 September 2026)."""
    lookup = numpy.zeros(1 << 24, dtype=numpy.int32)
    for colour, number in province_colours().items():
        lookup[colour] = number
    Image.MAX_IMAGE_PIXELS = None       # the map is larger than PIL's guard against decompression bombs
    image = numpy.asarray(Image.open(map_file('provinces.png')), dtype=numpy.uint8)
    packed = ((image[:, :, 0].astype(numpy.int32) << 16)
              | (image[:, :, 1].astype(numpy.int32) << 8) | image[:, :, 2].astype(numpy.int32))
    numbers: NDArray[numpy.int32] = lookup[packed]
    unknown = int((numbers == 0).sum())
    if unknown:
        raise AssertionError(f'{int(unknown)} pixels carry a colour definition.csv does not list; the image '
                             'and the definitions have come apart')
    return numbers


def centres(numbers: NDArray[numpy.int32] | None = None) -> dict[int, tuple[float, float]]:
    """Province number -> (x, y), the mean of its pixels, which can fall outside a concave province."""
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
    """Every pair of provinces whose pixels lie next to each other, four-neighbour, packed by one past
    the highest province number."""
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
    with open(map_file('adjacencies.csv'), encoding='utf-8', errors='replace') as file:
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
    """Province number -> what `default.map` names it, sea, lake, river or impassable, from a range
    or a list, the later line winning.

    Reading ranges alone left 793 provinces without a kind on 1.21.1.1, 681 impassable among
    them (13 December 2026)."""
    out: dict[int, str] = {}
    text = pathlib.Path(map_file('default.map')).read_text(encoding='utf-8', errors='replace')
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
