"""The game's databases as the product reads them: a record by its handle, a name, a character, the
player - at the places `model.py` derived against a save and stored for this exe.

Split from `model.py` on 12 December 2026, so that the reader can know where the player sits
without loading the derivation and the reading of saves: what reads goes with the product, what
derives stays with the measuring tools (`tests\\test_lean_route.py`). Every read here proves the
stored places on what it reads, and stops with a sentence that names them where they fail.
"""
import struct

from product.derivation import offsets
from product.engine import channel, vtablemap
from product.model import anchor

STRING_IN_PLACE = 15

# One character as `character` reads it from memory.
Character = dict[str, int | float | str | None]

# How each form is unpacked.
UNPACK = {'int32': '<i', 'fixed32': '<i', 'int64': '<q', 'fixed64': '<q', 'float32': '<f',
          'float64': '<d'}

# **The field at +40 of the head is not the block size, measured 1 September 2026.** It reads 1024 for
# cultures, faiths and religions - the size they really use - and it read as the block size here
# until titles came along, where it says 32768 while the database works in blocks of 1024, and
# characters, where it says 65536 on 1.21.0.3. Three databases where the two coincided is a
# coincidence and not a counting rule. So a block holds BLOCK slots by hand, and that is proved where
# a database can prove it: the second block of the characters starts at slot BLOCK (`_layout`), and
# so does that of the titles (their own number at +16, Ghur played, 23 November 2026).
BLOCK = 1024
# Where a heap pointer of the game can lie: what tells a pointer from a number in a record. Proved
# at every read of a database, on its table and its blocks (`block_table`).
POINTER = (0x10000000000, 0x800000000000)
# How far behind a pointer in a record a field is looked for. 0x400 until 21 November 2026: on
# 1.21.0.3 the block of a landed ruler keeps the domain limit at +0x408, and the derivation said
# "nowhere" for it, so that sentence now says how far it looked.
BEHIND = 0x800


def value_of(chunk: bytes, offset: int, form: str) -> int | float:
    value: int | float = struct.unpack_from(UNPACK[form], chunk, offset)[0]
    return value


def stored() -> anchor.Model | None:
    model = anchor.load_model()
    return model if model.get('key') == offsets.build_key() else None


def _own_numbers(data: bytes, stride: int, model: anchor.Model, first: int) -> int:
    """Of slots 1 to 16 in these bytes, read at this stride, how many carry their own number when
    the bytes start at slot `first`."""
    at, mask = model['number_field_in_record'], model['number_mask']
    return sum(1 for slot in range(1, 17)
               if struct.unpack_from('<I', data, slot * stride + at)[0] & mask == first + slot)


def _record_length(block_start: int, model: anchor.Model) -> int:
    """The record length of this build, measured: the stride at which a slot's own handle repeats.

    It stood in `reports\\model.json` as a constant, 464, outside the key of the exe. On 1.20.0.3 a
    record grew to 472 bytes, measured 1 October 2026 as 39 of 39 slots, and every record read at
    the old stride was somebody else's - so it is measured at each start instead. Any length that
    lets sixteen records fit one read is tried; between 400 and 1200 bytes until 23 November 2026.
    """
    at = model['number_field_in_record']
    data = channel.read_known(block_start, channel.READ_MOST)
    longest = (len(data) - at - 4) // 16
    for stride in range(at + 8, longest + 1, 8):
        if _own_numbers(data, stride, model, 0) >= 14:
            return stride
    raise SystemExit(f'no record length up to {longest} bytes fits block 0: a record grew past that, or '
                     f'the handle is not at +{at}, where the model says it is')


def block_table(address: int) -> tuple[tuple[int, ...], int]:
    """Where each block of a database starts, and how many of its slots are filled.

    The one place a head is read, so the one place that proves `anchor.HEAD`, `BLOCK` and `POINTER`
    on it: a table that can be read, with every block a heap pointer, and no more slots filled than
    the blocks hold. A head that fails stops here and names the three, instead of further on as a
    read at an address that is none.
    """
    head = channel.read_known(address, anchor.HEAD['count'] + 4)
    table: int = struct.unpack_from('<Q', head, anchor.HEAD['table'])[0]
    count: int = struct.unpack_from('<I', head, anchor.HEAD['blocks'])[0]
    filled: int = struct.unpack_from('<I', head, anchor.HEAD['count'])[0]
    raw = channel.read(table, count * 8) if 0 < count * 8 <= channel.READ_MOST else None
    starts: tuple[int, ...] = struct.unpack(f'<{count}Q', raw) if raw else ()
    if (not starts or filled > count * BLOCK
            or not all(POINTER[0] <= one < POINTER[1] for one in (table, *starts))):
        raise SystemExit(f'the database at {address:x} does not read as one: a table at {table:x}, {count} '
                         f'blocks, {filled} slots filled. Its head is read as `anchor.HEAD` has it, a block '
                         f'as {BLOCK} slots, a heap pointer as lying from {POINTER[0]:x} up to '
                         f'{POINTER[1]:x}; one of those three no longer holds')
    return starts, filled


def _layout(pid: int) -> tuple[anchor.Model, tuple[int, ...], int]:
    """Where every record starts, from the block table, and how long a record is. The second block
    has to start at slot `BLOCK`, which is the proof of that number."""
    model = anchor.load_model()
    starts, _ = block_table(anchor.database(pid))
    model['record_length'] = _record_length(starts[0], model)
    if len(starts) > 1:
        second = channel.read_known(starts[1], 17 * model['record_length'])
        if _own_numbers(second, model['record_length'], model, BLOCK) < 14:
            raise SystemExit(f'the second block of the character database does not start at slot {BLOCK}: '
                             f'a block no longer holds {BLOCK} slots')
    return model, starts, len(starts)


def _record_address(starts: tuple[int, ...], model: anchor.Model, slot: int) -> int:
    per = BLOCK
    return starts[slot // per] + (slot % per) * model['record_length'] \
        + model['number_field_in_record']


def records_for(pid: int, handles: list[int]) -> tuple[dict[int, bytes], int]:
    """The bytes of each character's record, keyed by handle, with the wrong ones left out.

    A handle carries a generation in its top byte, so a slot can hold a different character than
    the one asked for. Checking that the record says what the caller asked for is the whole
    difference between reading a character and reading whoever took over its place.
    """
    model, starts, blocks = _layout(pid)
    mask = model['number_mask']
    length = model['record_length'] - model['number_field_in_record']
    where = {h: _record_address(starts, model, h & mask)
             for h in handles if (h & mask) // BLOCK < blocks}
    raw = channel.readmany(sorted(where.values()), length)
    good: dict[int, bytes] = {}
    for handle, address in where.items():
        chunk = raw.get(address)
        if chunk and struct.unpack_from('<I', chunk, 0)[0] == handle:
            good[handle] = chunk
    return good, len(where) - len(good)


def string_at(chunk: bytes, offset: int) -> str | None:
    """An MSVC string laid out in place: characters, then length, then capacity.

    Over fifteen characters the letters move behind a pointer and only that pointer is in the
    record, so this returns None and `long_string_at` says where to read. Measured 29 August 2026
    on four hundred characters of the Ghur state: 60 of them, so a reader that stops here is
    missing one name in seven.
    """
    if offset + 32 > len(chunk):
        return None
    length = struct.unpack_from('<Q', chunk, offset + 16)[0]
    capacity = struct.unpack_from('<Q', chunk, offset + 24)[0]
    if capacity != STRING_IN_PLACE or length > STRING_IN_PLACE:
        return None
    return chunk[offset:offset + length].decode('utf-8', 'replace')


def long_string_at(chunk: bytes, offset: int) -> tuple[int, int] | None:
    """(address, length) of a string too long to sit in the record, or None."""
    if offset + 32 > len(chunk):
        return None
    length = struct.unpack_from('<Q', chunk, offset + 16)[0]
    capacity = struct.unpack_from('<Q', chunk, offset + 24)[0]
    if capacity <= STRING_IN_PLACE or not 0 < length <= capacity < 4096:
        return None
    address = struct.unpack_from('<Q', chunk, offset)[0]
    if not POINTER[0] <= address < POINTER[1]:
        return None
    return address, length


def names_of(records: dict[int, bytes], offset: int) -> dict[int, str]:
    """The name of every record, following the pointer for the long ones, one bulk read per length.

    **A long name is read at its own length and no further**: the game owns only the bytes of
    the string, and the page after them may be unreadable. Read at the length of the longest name,
    the title `c_nf_lin_6797_10`, sixteen letters ending 32 bytes before a page boundary, came back
    unreadable, and the title numbering of Harold stopped on one key in 20,376 (4 December 2026,
    1.21.1; on Ghur played no key sat there)."""
    out: dict[int, str] = {}
    waiting: dict[int, tuple[int, int]] = {}
    for handle, chunk in records.items():
        text = string_at(chunk, offset)
        if text is not None:
            out[handle] = text
            continue
        far = long_string_at(chunk, offset)
        if far:
            waiting[handle] = far
    by_length: dict[int, set[int]] = {}
    for address, length in waiting.values():
        by_length.setdefault(length, set()).add(address)
    fetched = {(address, length): raw for length, addresses in by_length.items()
               for address, raw in channel.readmany(addresses, length).items()}
    for handle, far in waiting.items():
        if far in fetched:
            out[handle] = fetched[far].decode('utf-8', 'replace')
    return out


def fields_of(pid: int, handles: list[int]) -> dict[int, dict[str, int]]:
    """The fields that stand in the record itself - culture, rite, house - of many characters at
    once, keyed by handle; a handle whose slot another character took is left out."""
    model = anchor.load_model()
    good, _ = records_for(pid, handles)
    return {handle: {field: struct.unpack_from('<i', chunk, offset)[0] for field, offset in model['fields'].items()}
            for handle, chunk in good.items()}


def character(pid: int, handle: int) -> Character:
    """Every field of one character: the scalars from the record, the rest through the pointers."""
    model = anchor.load_model()
    good = records_for(pid, [handle])[0]
    if handle not in good:
        raise ValueError(f'character {int(handle)} is not in the database, or the slot was reused')
    chunk = good[handle]
    values: Character = {'number': struct.unpack_from('<I', chunk, 0)[0] & model['number_mask'],
                         'generation': struct.unpack_from('<I', chunk, 0)[0] >> 24}
    if 'name' in model:
        values['name'] = names_of({handle: chunk}, model['name']['offset']).get(handle)
    for field, offset in model['fields'].items():
        values[field] = struct.unpack_from('<i', chunk, offset)[0]
    for pointer in {p['pointer'] for p in model.get('indirect', {}).values()}:
        address = struct.unpack_from('<Q', chunk, pointer)[0]
        block = channel.read(address, BEHIND)
        for field, place in model.get('indirect', {}).items():
            if place['pointer'] == pointer and block is not None:
                values[field] = value_of(block, place['offset'], place['form'])
    return values


def player(pid: int) -> tuple[int, str | None]:
    """The handle of the character being played, and the name that goes with it.

    Every stored place has to say the same thing and the answer has to be a character the database
    knows, because a stop condition that quietly returns nonsense is worse than none: a state that
    has been moved to another character looks perfectly normal from the tree - the date is right,
    the windows are there - and everything measured after it is about somebody else.
    """
    model = stored()
    if model is None or model.get('player_key') != offsets.build_key() or not model.get('player_spots'):
        raise SystemExit('there is no derivation of where the player is kept for this build; '
                         'run `python -m tools.ck3.model <pid> --player <save>` on the state '
                         'that save belongs to')
    base = vtablemap.module_base(pid)
    spots = [base + int(spot, 16) for spot in model['player_spots']]
    raw = channel.readmany(spots, 4)
    missing = [s for s in spots if s not in raw]
    if missing:
        raise SystemExit(f'{len(missing)} of the {len(spots)} places the player is kept in cannot be read')
    values = {struct.unpack('<I', raw[s])[0] for s in spots}
    if len(values) > 1:
        raise SystemExit(f"the {len(spots)} places that hold the player disagree: {', '.join(str(v) for v in sorted(values))}. One of them is not the "
                         'player after all, so the derivation has to be done again')
    handle: int = values.pop()
    good, _ = records_for(pid, [handle])
    if handle not in good:
        raise SystemExit(f'the player reads as {int(handle)}, and the character database has no such '
                         'character; the derivation no longer holds')
    name = names_of(good, model['name']['offset']).get(handle)
    return handle, name
