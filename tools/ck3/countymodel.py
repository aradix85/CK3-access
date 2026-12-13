"""Where the counties stand in memory, derived against the save that is loaded and kept per build.

The measuring side of `counties.py`. Every place is found by laying the save beside memory, never
written down: the county manager near the faith database by its class, its table by the class of
what it points at, the title and its key by the county keys of the save, and each field by the
offset where every county reads what the save says. Then the faith of a rite, against the rite
database of the save. A place that reads less than all of them stops with what it did read.

Usage: python -m tools.ck3.countymodel <pid> <save the game loaded>
"""
import collections
import os
import re
import struct
import sys

from tools import terminal
from tools.ck3 import anchor, channel, counties, derive, numbering, records, savegame

WINDOW = 1 << 16        # how far around the faith database the manager is looked for, either way
HEAD = 512              # how far into the manager its table is looked for
TITLE = 256             # how far into a county its title pointer, and into a title its key
SPAN = 1104             # the size of a county object on 1.21.1.1, measured 11 December 2026
RITE = 2048             # how far into a rite record its faith is looked for
SAMPLE = 64


def save_counties(text: str) -> dict[str, dict[str, int]]:
    """County key -> its numbers in the save: culture, rite, prosperity and the rest."""
    block = savegame.block(text, 'county_manager') or ''
    out: dict[str, dict[str, int]] = {}
    for entry in re.split(r'\n\t\t(?=c_\S+=\{)', block):
        key = re.match(r'(c_\S+)=\{', entry)
        if key:     # the fields of the county itself, one level in; a played county nests more
            out[key.group(1)] = {name: int(value) for name, value in re.findall(r'\n\t\t\t(\w+)=(-?\d+)\b', entry)}
    return out


def save_holders(text: str) -> dict[str, int]:
    """County key -> the number of the character holding it, from the titles of the save."""
    block = savegame.block(text, 'landed_titles') or ''
    out: dict[str, int] = {}
    for entry in re.split(r'\n(?=\d+=\{\n)', block):
        key, holder = re.search(r'\bkey=(c_\S+)', entry), re.search(r'\n\tholder=(\d+)', entry)
        if key and holder:
            out[key.group(1)] = int(holder.group(1))
    return out


def save_holy_sites(text: str) -> dict[int, list[int]]:
    """Holy site number -> the numbers of the faiths that hold it holy, from the save."""
    sites = savegame.block(savegame.block(text, 'religion') or '', '\tholy_sites') or ''
    out: dict[int, list[int]] = {}
    for entry in re.split(r'\n\t\t(?=\d+=\{)', sites):
        number, faiths = re.match(r'(\d+)=\{', entry), re.search(r'\n\t\t\tfaiths=\{([\d ]*)\}', entry)
        if number:
            out[int(number.group(1))] = [int(n) for n in faiths.group(1).split()] if faiths else []
    return out


def save_rites(text: str) -> dict[int, int]:
    """Rite number -> the number of its faith, from the rite database of the save."""
    block = savegame.block(text, 'rites') or ''
    return {int(number): int(faith) for number, faith in re.findall(r'\n\t\t(\d+)=\{\s*rite_type=\S+\s+faith=(\d+)', block)}


def find_manager(pid: int) -> int:
    """The offset of the county manager from the faith database: where its vtable stands."""
    faith = anchor.object_of(pid, numbering.CLASSES['faith'][0])
    marks = set(anchor.vtables(pid, counties.MANAGER))
    for start in range(faith - WINDOW, faith + WINDOW, channel.READ_MOST):
        chunk = channel.read(start, channel.READ_MOST) or b''
        for at in range(0, len(chunk) - 7, 8):
            if struct.unpack_from('<Q', chunk, at)[0] in marks:
                return start + at - faith
    raise SystemExit(f'no county manager within {WINDOW} bytes of the faith database')


def find_table(address: int, marks: set[int]) -> tuple[int, int]:
    """(offset of the table pointer, offset of the count) in the manager: a pointer to pointers at
    objects of the county class, with a believable count four bytes past its room."""
    head = channel.read_known(address, HEAD)
    for at in range(8, HEAD - 16, 8):
        table, count = struct.unpack_from('<Q', head, at)[0], struct.unpack_from('<I', head, at + 12)[0]
        if not records.POINTER[0] <= table < records.POINTER[1] or not 1000 <= count <= 100000:
            continue
        first = channel.read(table, SAMPLE * 8) or b''
        pointed = [struct.unpack_from('<Q', first, n * 8)[0] for n in range(len(first) // 8)]
        heads = channel.readmany(pointed, 8)
        if heads and all(struct.unpack('<Q', heads[one])[0] in marks for one in pointed if one in heads):
            return at, at + 12
    raise SystemExit('no table of counties in the head of the county manager')


def find_title(found: list[int], keys: set[str]) -> tuple[int, int]:
    """(offset of the title pointer in a county, offset of the key in the title object): the pair
    that reads a county key of the save in the most of a sample."""
    hinted: collections.Counter[tuple[int, int]] = collections.Counter()
    titles: dict[int, dict[int, bytes]] = collections.defaultdict(dict)
    for one in found[:SAMPLE]:
        chunk = channel.read_known(one, TITLE)
        for at in range(0, TITLE, 8):
            target = struct.unpack_from('<Q', chunk, at)[0]
            if not records.POINTER[0] <= target < records.POINTER[1]:
                continue
            titles[at][one] = channel.read(target, TITLE) or b''
            for spot in range(0, len(titles[at][one]) - numbering.STRING, 8):
                if records.string_at(titles[at][one], spot) in keys:
                    hinted[(at, spot)] += 1
    # A short key stands in place and hints where; a key longer than fifteen characters stands
    # behind a pointer, which `names_of` follows, so the count is made with it.
    score = {(at, spot): sum(1 for text in records.names_of(titles[at], spot).values() if text in keys)
             for at, spot in hinted}
    if not score:
        raise SystemExit('no county in the sample names a county of the save')
    pair = max(score, key=lambda one: score[one])
    if score[pair] < SAMPLE * 0.9:
        raise SystemExit(f'the best title reading names a county of the save in {score[pair]} of {SAMPLE}')
    return pair


def find_field(chunks: dict[str, bytes], wanted: dict[str, int]) -> int:
    """The offset where every county reads the number the save gives it."""
    best, hits = -1, -1
    for at in range(0, SPAN - 3, 4):
        count = sum(1 for key, value in wanted.items() if struct.unpack_from('<i', chunks[key], at)[0] == value)
        if count > hits:
            best, hits = at, count
    if hits < len(wanted):
        raise SystemExit(f'no offset reads the save at every county: the best, +{best}, at {hits} of {len(wanted)}')
    return best


def find_holy_faiths(pid: int, wanted: dict[int, list[int]]) -> tuple[int, int]:
    """(offset of the pointer, offset of the count) in a holy site record where the numbers of the
    faiths that hold it holy stand, as the save gives them, at every holy site."""
    rows = numbering.rows(pid, 'holy_site')
    span = numbering.layout_of(pid, 'holy_site')['record']
    held = channel.readmany([rows[n] for n in wanted if n in rows], span)
    best, hits = (-1, -1), -1
    for at in range(0, span - 15, 8):
        for count_at in (at + 8, at + 12):
            count = 0
            for number, faiths in wanted.items():
                chunk = held.get(rows.get(number, -1))
                if not chunk or struct.unpack_from('<I', chunk, count_at)[0] != len(faiths):
                    continue
                items = channel.read(struct.unpack_from('<Q', chunk, at)[0], 4 * len(faiths)) if faiths else b''
                if items is not None and list(struct.unpack(f'<{len(faiths)}I', items)) == faiths:
                    count += 1
            if count > hits:
                best, hits = (at, count_at), count
            if hits == len(wanted):
                return best
    raise SystemExit(f'no list in a holy site record reads its faiths for every holy site: {best} at {hits} of {len(wanted)}')


def derive_layout(pid: int, save: str) -> dict[str, int]:
    text = savegame.unpack(savegame.named(save))
    held, rites = save_counties(text), save_rites(text)
    places: dict[str, int] = {'manager': find_manager(pid)}
    address = anchor.object_of(pid, numbering.CLASSES['faith'][0]) + places['manager']
    places['table'], places['count'] = find_table(address, set(anchor.vtables(pid, counties.COUNTY)))
    found = counties.objects(pid, places)
    places['title'], places['title_key'] = find_title(found, set(held))
    pointers = channel.readmany([one + places['title'] for one in found], 8)
    titles = {one: struct.unpack('<Q', pointers[one + places['title']])[0] for one in found}
    texts = channel.readmany([title + places['title_key'] for title in titles.values()], numbering.STRING)
    named = records.names_of({one: texts[title + places['title_key']] for one, title in titles.items()}, 0)
    chunks = {named[one]: chunk for one, chunk in channel.readmany(list(named), SPAN).items()
              if named.get(one) in held}
    for field in counties.FIELDS:
        places[field] = find_field(chunks, {key: held[key][field] for key in chunks})
    # The holder sits in the record of the title database, not in the title object the county
    # points at (the record points at that object): a handle, its generation in the top byte, its
    # number, the save's, under the mask of the character database. Measured on Harold, 13 December
    # 2026: Harold's handle at +360 of the record of c_middlesex, and in no byte of its object.
    holders, mask = save_holders(text), anchor.load_model()['number_mask']
    record_of = {title: row for row, title in numbering.records_and_objects(pid, 'title').values()}
    of_key = {key: record_of[titles[one]] for one, key in named.items() if key in holders and titles[one] in record_of}
    span = numbering.layout_of(pid, 'title')['record']
    rows_of = channel.readmany(list(of_key.values()), span)
    best, hits = -1, -1
    for at in range(0, span - 3, 4):
        count = sum(1 for key, row in of_key.items()
                    if row in rows_of and struct.unpack_from('<I', rows_of[row], at)[0] & mask == holders[key])
        if count > hits:
            best, hits = at, count
    if hits < len(of_key):
        raise SystemExit(f'no offset in a title record reads its holder for every county: +{best} at {hits} of {len(of_key)}')
    places['holder'] = best
    rows = numbering.rows(pid, 'rite')
    records_of = channel.readmany([rows[n] for n in rites if n in rows], RITE)
    best, hits = -1, -1
    for at in range(0, RITE - 3, 4):
        count = sum(1 for n, faith in rites.items()
                    if rows.get(n) in records_of and struct.unpack_from('<i', records_of[rows[n]], at)[0] == faith)
        if count > hits:
            best, hits = at, count
    if hits < len(rites):
        raise SystemExit(f'no offset in a rite record reads its faith for every rite: +{best} at {hits} of {len(rites)}')
    places['rite_faith'] = best
    places['holy_faiths'], places['holy_count'] = find_holy_faiths(pid, save_holy_sites(text))
    model = anchor.load_model()
    if model.get('key') != derive.build_key():
        raise SystemExit('the stored model is of another build: derive the character record first, '
                         'python -m tools.ck3.model <pid> <save>')
    model['counties'] = places
    anchor.store_model(model)
    print(f'read the save at all {len(chunks)} counties, {len(of_key)} holders and {len(rites)} rites of '
          f'{os.path.basename(savegame.named(save))}')
    return places


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    terminal.utf8()
    places = derive_layout(int(sys.argv[1]), sys.argv[2])
    print(', '.join(f'{name} +{value}' for name, value in places.items()))


if __name__ == '__main__':
    main()
