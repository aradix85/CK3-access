"""The anchor into the game model: from the exe to a database of the game state, without searching.

The chain. A character is a `CCharacter` and the storage is `TPdxRefDatabase<CCharacter, 8>`. That
object has a vtable, so the class can be found by name in the exe. A global variable in the exe
points at the object; it sits at a fixed place within a build. From there:

    global -> database -> block table -> block -> record

**The same chain reaches the other databases of the game state** - cultures, faiths, religions -
because they are the same template with another type in it, and it reaches `CTraitDatabase`, which
is a different shape. `object_of` therefore takes the class name and a test for what makes an
address believable; `numbering.py` supplies both. Nothing here knows what sits inside a record.

This module stops at the database. **Walking the block table and reading a record is `records.py`**,
and deriving what sits where inside one is `model.py`; keeping either here would mean two places
knowing the same layout. The numbers are slot numbers without any shift: low numbers are filled with the dead
and with historical characters, the living sit above 32768.

Why this still works after a patch. None of it is written down. The vtable comes from the exe, the
offset of the global is derived and stored under a key made from that same exe, so a patch derives
it again. Within a build it is read back at every start and has to point at something that still
looks like a database - a table, and counts that are not absurd - or it is derived again. The
class is not checked there: within one build the global does not move.

Deriving costs about two and a half minutes, rechecking a fraction of a second.
"""
import json
import os
import pathlib
import struct
import sys
from collections.abc import Callable
from typing import TypedDict

from product import paths, terminal
from product.derivation import offsets, search
from product.engine import channel, memory, vtablemap

MODEL = os.path.join(paths.REPORTS, 'model.json')
CLASS = '.?AV?$TPdxRefDatabase@VCCharacter@@$07@@'
# The head of a TPdxRefDatabase, the shape of the character database and of most others: the table
# of block starts at +8, how many blocks at +16 and how many the table has room for at +20, how many
# slots are filled at +60. These are not derived, so every read proves them again:
# `records.block_table` stops with a sentence when a head does not read as one, the records that come
# out have to carry their own number, and their keys have to be keys the files on disk carry.
HEAD = {'table': 8, 'blocks': 16, 'room': 20, 'count': 60}


class Place(TypedDict):
    """A field reached through a pointer in the record: the pointer, the offset behind it, the form."""
    pointer: int
    offset: int
    form: str


class Name(TypedDict):
    offset: int
    form: str


class Model(TypedDict, total=False):
    """`reports\\model.json`. This module writes the globals, `model` the character record and the
    player, `numbering` the layouts of the other databases, `countymodel` where the counties stand;
    each part is there once it is derived."""
    key: str
    globals: dict[str, int]
    number_field_in_record: int
    number_mask: int
    record_length: int         # measured at every start by `records`, never stored
    name: Name
    fields: dict[str, int]
    indirect: dict[str, Place]
    evidence: dict[str, str]
    derived_on: str
    player_spots: list[str]
    player_key: str             # the build the player spots hold for; `key` moves with any global
    player_derived_on: str
    databases: dict[str, dict[str, int]]
    counties: dict[str, int]


def load_model() -> Model:
    model: Model = json.loads(pathlib.Path(MODEL).read_text(encoding='utf-8'))
    return model


def store_model(model: Model) -> None:
    pathlib.Path(MODEL).write_text(json.dumps(model, indent=1, ensure_ascii=False), encoding='utf-8')


def vtables(pid: int, name: str = CLASS) -> list[int]:
    """Every vtable address of the class carrying exactly this RTTI name.

    More than one is normal - multiple inheritance gives a class a vtable per base, and
    `CTraitDatabase` has two. None means the name is wrong rather than the class missing, so
    it stops instead of searching memory for something that cannot be there.
    """
    found = [rva for rva, written in memory.vtables_by_name(name).items() if written == name]
    if not found:
        raise SystemExit(f'no vtable named {name} in the exe')
    return [vtablemap.module_base(pid) + rva for rva in sorted(found)]


def is_ref_database(address: int) -> bool:
    """Does this address carry a believable TPdxRefDatabase? A table, and counts that are not
    absurd. The stack copies fall away here by themselves: they have an empty table."""
    b = channel.read(address, HEAD['room'] + 4)
    if b is None:
        return False
    table = struct.unpack_from('<Q', b, HEAD['table'])[0]
    count, capacity = (struct.unpack_from('<I', b, HEAD[field])[0] for field in ('blocks', 'room'))
    return bool(table) and 0 < count <= capacity <= 100000


def find_objects(pid: int, name: str = CLASS,
                 valid: Callable[[int], bool] = is_ref_database) -> list[int]:
    """Every believable object of this class, in the order memory gives them.

    Search on bytes 1 through 7 of the address: the first byte of an address in this range is
    zero, and a search starting with a zero byte cannot skip ahead and grinds to a halt.

    A class with two vtables has two sub-objects at two addresses, and only one of them is the
    object a global points at - `CTraitDatabase` is such a class. Returning the first believable
    one therefore is not enough; the caller decides which of them it can use.
    """
    found: list[int] = []
    carrying = 0
    left_out: list[search.Skips] = []
    for vt in vtables(pid, name):
        pattern = struct.pack('<Q', vt)[1:].hex()
        answer = channel.ask('find ' + pattern, timeout=600)
        left_out.append(search.skips(answer))
        for line in answer.split('\n'):
            if not line.startswith('t\t'):
                continue
            address = int(line.split('\t')[1], 16) - 1
            head = channel.read(address, 8)
            if head is None or struct.unpack('<Q', head)[0] != vt:
                continue
            carrying += 1
            if valid(address) and address not in found:
                found.append(address)
    if not found:
        raise SystemExit(f'no object of {name} found in memory: {carrying} places carry its vtable and none '
                         'reads as the object, so if there are more than its copies on a stack, its head '
                         f'changed; the search {search.skipped(*left_out) or "skipped nothing"}')
    return found


def derive_global(pid: int, name: str = CLASS, valid: Callable[[int], bool] = is_ref_database) -> tuple[int, int]:
    """The offset of the global variable pointing at one of those objects.

    Search for pointers holding the value of the object and keep the hit that falls inside the
    module itself: that is a global, and its offset is fixed within a build.

    **Search on bytes 1 through 7 here too, not on all eight.** One address in 256 ends in a zero
    byte, and a search that starts on one cannot skip ahead; it crawls through eleven gigabytes.
    Measured 29 August 2026 on the religion database, which sat at ...100 and had not answered
    after twenty minutes. The hit then sits one byte past the pointer, so the eight bytes are read
    back to prove it really holds the address.
    """
    tries: int = 4
    base = vtablemap.module_base(pid)
    end = base + memory.image_size()
    left_out: list[search.Skips] = []
    for address in find_objects(pid, name, valid)[:tries]:
        answer = channel.ask('find ' + struct.pack('<Q', address)[1:].hex(), timeout=900)
        left_out.append(search.skips(answer))
        for line in answer.split('\n'):
            if not line.startswith('t\t'):
                continue
            where = int(line.split('\t')[1], 16) - 1
            if not base <= where < end:
                continue
            held = channel.read(where, 8)
            if held is not None and struct.unpack('<Q', held)[0] == address:
                return where - base, address
    raise SystemExit(f'no global pointing at {name}; only heap and stack copies, and the search '
                     f'{search.skipped(*left_out) or "skipped nothing"}')


def object_of(pid: int, name: str = CLASS, valid: Callable[[int], bool] = is_ref_database) -> int:
    """The object, from the stored offset or else derived again.

    Every database of the game state is reached this way: the character store, but also the
    cultures, faiths and religions that `numbering.py` reads. They differ only in their class
    name and in what makes an address believable, so both are arguments.
    """
    model = load_model()
    base = vtablemap.module_base(pid)
    known = model.get('globals', {}) if model.get('key') == offsets.build_key() else {}
    rva = known.get(name)
    if rva:
        b = channel.read(base + rva, 8)
        if b is not None:
            address: int = struct.unpack('<Q', b)[0]
            if valid(address):
                return address
    rva, address = derive_global(pid, name, valid)
    model['key'] = offsets.build_key()
    model.setdefault('globals', {})[name] = rva
    store_model(model)
    return address


def database(pid: int) -> int:
    """The character database."""
    return object_of(pid)


if __name__ == '__main__':
    terminal.utf8()
    pid = int(sys.argv[1])
    db = database(pid)
    # Reading the database and a character is `records.py`: this module's job ends at the database.
    # Imported here rather than at the top, because records imports this one.
    from product.model import records
    starts, filled = records.block_table(db)
    print(f'database at {db:x}, {len(starts)} blocks, {int(filled)} of {len(starts) * records.BLOCK} slots filled')
    for number in [int(a) for a in sys.argv[2:]] or [records.player(pid)[0]]:
        print(f'{int(number)} -> {records.character(pid, number)}')
