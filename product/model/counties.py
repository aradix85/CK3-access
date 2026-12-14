"""What the game holds per county now: its culture, its rite and so its faith, and its prosperity.

Per county the game keeps a `CCountyData`, and a `CCountyManager` keeps a table with a pointer to
each; the manager is a member of the same object as the faith database, a fixed distance past it,
and every county names its title with a pointer to the title object (measured 11 December 2026 on
1.21.1.1, on Ghur played and on Harold: 3549 counties, each field equal to the save at every one).
The places are derived against the save that is loaded and kept per build of the game
(`countymodel.py`, the measuring side); here they are only read. A county carries a rite, and the
rite record names its faith.

Product side: nothing here loads a measuring tool.
"""
import struct
from typing import NamedTuple

from product.derivation import offsets
from product.engine import channel
from product.model import anchor, numberdb, numbering, records

MANAGER = '.?AVCCountyManager@@'
COUNTY = '.?AVCCountyData@@'
FIELDS = ('rite', 'culture', 'prosperity')
NO_LIEGE = 0xFFFFFFFF       # what the liege of a title reads that has none: the top of a realm
NOT_DERIVED = ('the counties are not derived for this build of the game; run '
               'python -m tools.ck3.countymodel with the game running')


class County(NamedTuple):
    rite: int
    culture: int
    prosperity: int
    holder: int         # the handle of the character holding its title, generation included


class Keyed(NamedTuple):
    key: str            # the county's title key
    record: int         # the record of its title, which holds the holder


def layout() -> dict[str, int] | None:
    """Where the counties stand for this build of the game, or None when not derived for it."""
    model = anchor.load_model()
    return model.get('counties') if model.get('key') == offsets.build_key() else None


def manager(pid: int, places: dict[str, int]) -> int:
    """The county manager, a fixed distance from the faith database; it proves itself by its class."""
    address = anchor.object_of(pid, numberdb.CLASSES['faith'][0]) + places['manager']
    head = struct.unpack('<Q', channel.read_known(address, 8))[0]
    if head not in anchor.vtables(pid, MANAGER):
        raise SystemExit(f'no county manager {places["manager"]} bytes from the faith database; derive it again')
    return address


def objects(pid: int, places: dict[str, int]) -> list[int]:
    """The address of every county object, from the manager's table."""
    head = channel.read_known(manager(pid, places), places['count'] + 4)
    table, count = struct.unpack_from('<Q', head, places['table'])[0], struct.unpack_from('<I', head, places['count'])[0]
    raw = b''.join(channel.read_known(table + at, min(channel.READ_MOST, count * 8 - at))
                   for at in range(0, count * 8, channel.READ_MOST))
    return [struct.unpack_from('<Q', raw, n * 8)[0] for n in range(count)]


def stored() -> dict[str, int]:
    places = layout()
    if places is None:
        raise SystemExit(NOT_DERIVED)
    return places


def keyed(pid: int) -> dict[int, Keyed]:
    """County object -> its county key and the record of its title. The objects and their titles
    stay while a game runs, so a caller keeps this and reads the values with it. A county points
    at its title object, and the record of the title database points at that object too, so
    every record is read once to find the county's own."""
    places = stored()
    found = objects(pid, places)
    pointers = channel.readmany([one + places['title'] for one in found], 8)
    titles = {one: struct.unpack('<Q', pointers[one + places['title']])[0] for one in found
              if one + places['title'] in pointers}
    texts = channel.readmany([title + places['title_key'] for title in titles.values()], numberdb.STRING)
    names = records.names_of({one: texts[title + places['title_key']] for one, title in titles.items()
                              if title + places['title_key'] in texts}, 0)
    record_of = {title: row for row, title in numbering.records_and_objects(pid, 'title').values()}
    return {one: Keyed(name, record_of[titles[one]]) for one, name in names.items() if titles[one] in record_of}


def read(keys: dict[int, Keyed]) -> dict[str, County]:
    """County key -> its rite, culture and prosperity, and who holds it, as the game holds them now."""
    places = stored()
    low = min(places[field] for field in FIELDS)
    span = max(places[field] for field in FIELDS) + 4 - low
    values = channel.readmany([one + low for one in keys], span)
    holders = channel.readmany([held.record + places['holder'] for held in keys.values()], 4)
    out: dict[str, County] = {}
    for one, held in keys.items():
        chunk, holder = values.get(one + low), holders.get(held.record + places['holder'])
        if chunk and holder:
            rite, culture, prosperity = (struct.unpack_from('<i', chunk, places[field] - low)[0] for field in FIELDS)
            out[held.key] = County(rite, culture, prosperity, struct.unpack('<I', holder)[0])
    return out


class Realms:
    """Which realm holds a county now, as the realm map shows it: the de facto liege of its title,
    and that one's, up to a title with none (measured 13 December 2026 on Harold: the number of the
    liege's title in the title record, `countymodel.find_liege`). Where each title's record stands
    and its key are read once a run; the lieges at every question, for they change in play."""

    def __init__(self, pid: int) -> None:
        self.at = stored()['liege']
        self.rows = {n: row for n, (row, _) in numbering.records_and_objects(pid, 'title').items()}
        self.key = numbering.keys(pid, 'title')
        self.number = {key: n for n, key in self.key.items()}

    def tops(self, keys: list[str]) -> dict[str, str]:
        """Title key -> the key of the title at the top of its realm, itself for one with no
        liege; a step a level for all of them at once. A key the game does not hold, a title of a
        file a mod brings and the game left out, has no realm."""
        climbing = {key: self.number[key] for key in keys if key in self.number}
        out: dict[str, str] = {}
        while climbing:
            held = channel.readmany([self.rows[n] + self.at for n in climbing.values()], 4)
            above: dict[str, int] = {}
            for key, n in climbing.items():
                liege = struct.unpack('<I', held[self.rows[n] + self.at])[0]
                if liege == NO_LIEGE:
                    out[key] = self.key[n]
                else:
                    above[key] = liege
            climbing = above
        return out


def holy_faiths(pid: int) -> dict[int, list[int]]:
    """Holy site number -> the numbers of the faiths that hold it holy, from the holy site records."""
    places = stored()
    rows = numbering.rows(pid, 'holy_site')
    head = channel.readmany(list(rows.values()), places['holy_count'] + 4)
    lists = {n: (struct.unpack_from('<Q', head[row], places['holy_faiths'])[0],
                 struct.unpack_from('<I', head[row], places['holy_count'])[0]) for n, row in rows.items() if row in head}
    out: dict[int, list[int]] = {}
    for count in {count for _, count in lists.values()}:
        same = {pointer: n for n, (pointer, many) in lists.items() if many == count}
        for pointer, raw in channel.readmany(list(same), 4 * count).items() if count else []:
            out[same[pointer]] = list(struct.unpack(f'<{count}I', raw))
    return out


def faiths_of_rites(pid: int) -> dict[int, int]:
    """Rite number -> the number of its faith, from the rite records."""
    places = stored()
    at = numbering.rows(pid, 'rite')
    held = channel.readmany([row + places['rite_faith'] for row in at.values()], 4)
    return {n: struct.unpack('<i', held[row + places['rite_faith']])[0] for n, row in at.items()
            if row + places['rite_faith'] in held}
