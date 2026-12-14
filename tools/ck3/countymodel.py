"""Where the counties stand in memory, derived against the save that is loaded and kept per build.

The measuring side of `counties.py`. Every place is found by laying the save beside memory, never
written down: the county manager near the faith database by its class, its table by the class of
what it points at, the title and its key by the county keys of the save, and each field by the
offset where every county reads what the save says. Then the faith of a rite, against the rite
database of the save; the holder of a county in the record of its title; the faiths of a holy
site; the de facto liege of every title, in its record; and the council tasks and the wars, a
record each, by the ids the save gives them. A place
that reads less than all of them stops with what it did read.

Usage: python -m tools.ck3.countymodel <pid> <save the game loaded>
"""
import bisect
import collections
import os
import re
import struct
import sys

from product.derivation import offsets
from product.engine import channel
from product.model import anchor, conversion, counties, numberdb, numbering, records, wars
from product.voice import terminal
from tools.ck3 import savegame

WINDOW = 1 << 16        # how far around the faith database the manager is looked for, either way
HEAD = 512              # how far into the manager its table is looked for
TITLE = 256             # how far into a county its title pointer, and into a title its key
SPAN = 1104             # the size of a county object on 1.21.1.1, measured 11 December 2026
RITE = 2048             # how far into a rite record its faith is looked for
SAMPLE = 64
OWN = 512               # how far into a record of game state its own id is looked for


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


def save_lieges(text: str) -> tuple[dict[int, int], set[int]]:
    """(title number -> the number of its de facto liege, the titles held without one), from the
    titles of the save."""
    block = savegame.block(text, 'landed_titles') or ''
    lieges: dict[int, int] = {}
    tops: set[int] = set()
    for entry in re.split(r'\n(?=\d+=\{\n)', block):
        head, liege = re.match(r'(\d+)=\{', entry), re.search(r'\n\tde_facto_liege=(\d+)', entry)
        if head and liege:
            lieges[int(head.group(1))] = int(liege.group(1))
        elif head and re.search(r'\n\tholder=\d+', entry):
            tops.add(int(head.group(1)))
    return lieges, tops


def find_liege(pid: int, text: str) -> tuple[int, int]:
    """(the offset in a title record where every title of the save reads the number of its de
    facto liege, and every title held without one reads `counties.NO_LIEGE`; how many titles)."""
    lieges, tops = save_lieges(text)
    both = numbering.records_and_objects(pid, 'title')
    span = numbering.layout_of(pid, 'title')['record']
    rows = channel.readmany([both[n][0] for n in (*lieges, *tops) if n in both], span)
    chunks = {n: rows[both[n][0]] for n in (*lieges, *tops) if n in both and both[n][0] in rows}
    for at in range(0, span - 3, 4):
        if all(struct.unpack_from('<I', chunks[n], at)[0] == lieges.get(n, counties.NO_LIEGE) for n in chunks):
            if len(chunks) < len(lieges) + len(tops):
                raise SystemExit(f'{len(lieges) + len(tops) - len(chunks)} titles of the save have no record to read')
            return at, len(chunks)
    raise SystemExit('no offset in a title record reads the de facto liege of the save at every title')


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
    faith = anchor.object_of(pid, numberdb.CLASSES['faith'][0])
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
            for spot in range(0, len(titles[at][one]) - numberdb.STRING, 8):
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


# What the save says of the records of one database: id -> the key of its type, and per field
# id -> a number (a character under the mask of its database) or a text, which the save writes
# as memory holds it, links and their codes included.
Saved = tuple[dict[int, str], dict[str, dict[int, int]], dict[str, dict[int, str]]]


def save_tasks(text: str) -> Saved:
    """The active council tasks of the save: their type, the ruler whose council works them and the
    province a task that has one targets."""
    active = savegame.block(savegame.block(text, 'council_task_manager') or '', '\tactive') or ''
    types: dict[int, str] = {}
    court: dict[int, int] = {}
    target: dict[int, int] = {}
    for entry in re.split(r'\n\t\t(?=\d+=\{)', active):
        head = re.match(r'(\d+)=\{\s*type=(\w+)\s+owner=\d+\s+court_owner=(\d+)', entry)
        if head:
            n = int(head.group(1))
            types[n], court[n] = head.group(2), int(head.group(3))
            province = re.search(r'target=\{\s*type=prov\s+identity=(\d+)', entry)
            if province:
                target[n] = int(province.group(1))
    return types, {'court': court, 'target': target}, {}


def save_wars(text: str) -> Saved:
    """The active wars of the save: the type of their casus belli, its main attacker and main
    defender, and the name the game gives the war."""
    active = savegame.block(savegame.block(text, 'wars') or '', '\tactive_wars') or ''
    types: dict[int, str] = {}
    attacker: dict[int, int] = {}
    defender: dict[int, int] = {}
    name: dict[int, str] = {}
    for entry in re.split(r'\n\t\t(?=\d+=\{)', active):
        head = re.match(r'(\d+)=\{', entry)
        belli = re.search(r'casus_belli=\{\s*type=(\w+).*?\n\t\t\t\tattacker=(\d+)\s+defender=(\d+)', entry, re.DOTALL)
        called = re.search(r'\n\t\t\tname="([^"]*)"', entry)
        if head and belli and called:
            n = int(head.group(1))
            types[n], attacker[n], defender[n] = belli.group(1), int(belli.group(2)), int(belli.group(3))
            name[n] = called.group(1)
    return types, {'attacker': attacker, 'defender': defender}, {'name': name}


def find_records(pid: int, cls: str, prefix: str, saved: Saved) -> dict[str, int]:
    """Where a record of a database of game state keeps its own id, a pointer to its type and the
    key in that, and each field of the save, every one read at every record of the save; the
    names come back with `prefix`, `task` or `war`."""
    types, numbers, texts = saved
    starts, _ = records.block_table(anchor.object_of(pid, cls))
    mask = anchor.load_model()['number_mask']
    block = channel.read_known(starts[0], channel.READ_MOST)
    first = sorted((n & mask, n) for n in types if (n & mask) < records.BLOCK)

    def carries(step: int, at: int) -> bool:
        """Do the ids of the save that fit in the block read stand at this record length?"""
        tried = first[:bisect.bisect(first, ((len(block) - at - 4) // step, 1 << 32))]
        return len(tried) >= 4 and all(struct.unpack_from('<I', block, slot * step + at)[0] == n for slot, n in tried)
    stride, own = next(((step, at) for step in range(16, 4096, 8) for at in range(0, min(step, OWN), 4)
                        if carries(step, at)), (0, 0))
    if not stride:
        raise SystemExit(f'no record length at which the {prefix} records carry the ids of the save')
    where = {n: starts[(n & mask) // records.BLOCK] + ((n & mask) % records.BLOCK) * stride for n in types}
    held = channel.readmany(list(where.values()), stride)
    chunks = {n: held[at] for n, at in where.items() if at in held}
    if len(chunks) < len(types) or any(struct.unpack_from('<I', chunks[n], own)[0] != n for n in types):
        raise SystemExit(f'a {prefix} record of the save is not at its slot with its own id')
    found = {f'{prefix}_stride': stride, f'{prefix}_id': own}
    for field, wanted in numbers.items():
        at = next((at for at in range(0, stride - 3, 4)
                   if all(struct.unpack_from('<I', chunks[n], at)[0] & mask == value for n, value in wanted.items())), None)
        if at is None:
            raise SystemExit(f'no offset in a {prefix} record reads its {field} of the save at every record')
        found[f'{prefix}_{field}'] = at
    for field, said in texts.items():
        at = next((at for at in range(0, stride - numberdb.STRING + 1, 8)
                   if records.names_of({n: chunks[n] for n in said}, at) == said),
                  None)
        if at is None:
            raise SystemExit(f'no offset in a {prefix} record reads its {field} of the save at every record')
        found[f'{prefix}_{field}'] = at
    # The type: a pointer to an object carrying the key the save writes.
    sample = {n: chunks[n] for n in list(types)[:SAMPLE]}
    for at in range(0, stride - 7, 8):
        for spot in range(0, TITLE - numberdb.STRING, 8):
            keys = numbering.keys_behind(sample, at, spot)
            if len(keys) == len(sample) and all(keys[n] == types[n] for n in sample):
                found[f'{prefix}_type'], found[f'{prefix}_type_key'] = at, spot
                return found
    raise SystemExit(f'no pointer in a {prefix} record leads to the key of its type')


def derive_layout(pid: int, save: str) -> dict[str, int]:
    text = savegame.unpack(savegame.named(save))
    held, rites = save_counties(text), save_rites(text)
    places: dict[str, int] = {'manager': find_manager(pid)}
    address = anchor.object_of(pid, numberdb.CLASSES['faith'][0]) + places['manager']
    places['table'], places['count'] = find_table(address, set(anchor.vtables(pid, counties.COUNTY)))
    found = counties.objects(pid, places)
    places['title'], places['title_key'] = find_title(found, set(held))
    pointers = channel.readmany([one + places['title'] for one in found], 8)
    titles = {one: struct.unpack('<Q', pointers[one + places['title']])[0] for one in found}
    texts = channel.readmany([title + places['title_key'] for title in titles.values()], numberdb.STRING)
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
    # The de facto liege stands in the record too, as the number of the liege's title: measured on
    # Harold, 13 December 2026, at +296 for 2000 of 2000 titles, and 0xFFFFFFFF for 300 held
    # without one; +328 agreed for 1719, the de jure liege where the two are the same.
    places['liege'], lieged = find_liege(pid, text)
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
    tasks, fought = save_tasks(text), save_wars(text)
    places.update(find_records(pid, conversion.CLASS, 'task', tasks))
    places.update(find_records(pid, wars.CLASS, 'war', fought))
    stored = anchor.load_model()
    if stored.get('key') != offsets.build_key():
        raise SystemExit('the stored model is of another build: derive the character record first, '
                         'python -m tools.ck3.model <pid> <save>')
    stored['counties'] = places
    anchor.store_model(stored)
    print(f'read the save at all {len(chunks)} counties, {len(of_key)} holders, {lieged} titles with or without '
          f'a liege, {len(rites)} rites and '
          f'{len(tasks[0])} council tasks and {len(fought[0])} wars of {os.path.basename(savegame.named(save))}')
    return places


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    terminal.utf8()
    places = derive_layout(int(sys.argv[1]), sys.argv[2])
    print(', '.join(f'{name} +{value}' for name, value in places.items()))


if __name__ == '__main__':
    main()
