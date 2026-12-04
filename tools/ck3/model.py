r"""The character record laid out: which offset carries what, derived rather than written down.

There are two kinds of field and they need different treatment. A **scalar** sits in the record
itself - culture, rite, the dynasty house, the name. An **indirect** field sits in a block the
record points at: money in one, everything about levies and holdings in another. Both are derived
here against a save, and both are checked at every start without one.

**The answer key has to be a save written from the loaded state, not the save the state was loaded
from.** Measured 29 August 2026 on two states, one modded from 1067 and one vanilla from 867: the
seven levy fields are recomputed around loading and do not survive the round trip, so against the
file the game was started from they disagree for a third of all characters while every other field
agrees. Handing this routine the wrong save therefore produces a shifted-looking offset that is not
shifted, which is the most expensive kind of wrong answer this project can produce.

**Checking at start needs no save, and that is the point.** A stored derivation has to prove
itself against the running game every time, the way `derive.py` does it for the widget fields. The
predictions are structural: the handle in the record has to be the slot it was read from, the name
has to be a well formed string, every pointer has to lead somewhere readable, and the levy numbers
have to stand in the relations that hold by definition - a current strength cannot exceed a
maximum. Each of those can fail on a shifted offset, which is what makes them worth running.

Usage:
    python -m tools.ck3.model <pid>                 check the stored derivation
    python -m tools.ck3.model <pid> <save>          derive again against that save
    python -m tools.ck3.model <pid> --player <save> derive where the player is kept
"""
import os
import struct
import sys
import time
from typing import TypeVar

from tools import terminal
from tools.ck3 import anchor, channel, derive, memory, savegame, vtablemap

STRING_IN_PLACE = 15

# What the save says about one character, as the text the save writes: the name, then each field of
# `WANTED`, None where the save writes nothing.
Row = dict[str, str | None]
# One character as `character` reads it from memory.
Character = dict[str, int | float | str | None]
# A place in a record, or a pointer and the offset behind it.
P = TypeVar('P')

# The fields looked for, with where the save keeps them. `alive` and `landed` name the block of
# the character's save entry; the memory side is what this module derives.
WANTED = [
    ('culture', 'record', None),
    # Since 1.20 a character carries its rite, and the faith follows from the rite: the save of
    # 1.19.0.6 wrote faith=10 for the player of 867, the same character written by 1.20.0.3 has
    # rite=64 and no faith at all - measured 1 October 2026.
    ('rite', 'record', None),
    ('dynasty_house', 'record', None),
    ('gold', 'alive', ('gold', 'value')),
    ('piety', 'alive', ('piety', 'currency')),
    ('prestige', 'alive', ('prestige', 'currency')),
    ('current_strength', 'landed', None),
    ('strength', 'landed', None),
    ('strength_for_liege', 'landed', None),
    ('strength_without_hires', 'landed', None),
    ('levy', 'landed', None),
    ('power', 'landed', None),
    ('max_power', 'landed', None),
    ('balance', 'landed', None),
    ('liege_tax', 'landed', None),
    ('dread', 'landed', None),
    ('domain_limit', 'landed', None),
    ('realm_capital', 'landed', None),
]

# Relations that hold by definition, used to check the derivation without a save. Skipped for a
# character whose block is empty, because an unlanded one carries zeros and proves nothing.
RELATIONS = [
    ('current_strength', '<=', 'strength'),
    ('strength_without_hires', '<=', 'strength'),
    ('levy', '<=', 'current_strength'),
    ('power', '<=', 'max_power'),
]


def to_fixed(text: str) -> int:
    """A decimal from the save as the whole number the game keeps: the point moved five places.

    Through the digits and not through a float, because float arithmetic turns 36.06569 into
    3606568.9999 and the comparison then fails for a value that is perfectly right.
    """
    sign = -1 if text.startswith('-') else 1
    whole, _, fraction = text.lstrip('-+').partition('.')
    return sign * int(whole + (fraction + '00000')[:5])


def forms(text: str) -> dict[bytes, str]:
    """Every byte form this value could be kept in, named. Six of them, and naming them is the
    point: a negative result means nothing unless it says what was looked for."""
    out: dict[bytes, str] = {}
    if '.' not in text:
        whole = int(text)
        if -2 ** 31 <= whole < 2 ** 31:
            out[struct.pack('<i', whole)] = 'int32'
        out[struct.pack('<q', whole)] = 'int64'
    fixed = to_fixed(text)
    if -2 ** 31 <= fixed < 2 ** 31:
        out.setdefault(struct.pack('<i', fixed), 'fixed32')
    out.setdefault(struct.pack('<q', fixed), 'fixed64')
    out.setdefault(struct.pack('<f', float(text)), 'float32')
    out.setdefault(struct.pack('<d', float(text)), 'float64')
    return out


# How each form is unpacked.
UNPACK = {'int32': '<i', 'fixed32': '<i', 'int64': '<q', 'fixed64': '<q', 'float32': '<f',
          'float64': '<d'}


def value_of(chunk: bytes, offset: int, form: str) -> int | float:
    value: int | float = struct.unpack_from(UNPACK[form], chunk, offset)[0]
    return value


def stored() -> anchor.Model | None:
    model = anchor.load_model()
    return model if model.get('key') == derive.build_key() else None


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


def answer_key(save_path: str) -> dict[int, Row]:
    """What the save says about every landed character, as the text the save writes.

    Kept as text on purpose: `power` is a whole number for one character and 34891.956 for the
    next, so deciding the byte form here would throw half the key away.
    """
    import re
    text = savegame.unpack(save_path)
    index = savegame.character_index(text)
    rows: dict[int, Row] = {}
    for number, start in sorted(index.items()):
        body = text[start:text.find('\n}\n', start)]
        if 'current_strength=' not in body:
            continue
        sections = {'record': body,
                    'alive': savegame.block(body, 'alive_data') or '',
                    'landed': savegame.block(body, 'landed_data') or ''}
        row: Row = {'name': body.split('first_name="', 1)[1].split('"', 1)[0]}
        for field, where, path in WANTED:
            section = sections[where]
            key = field
            if path:
                section, key = savegame.block(section, path[0]) or '', path[1]
            found = re.search(rf'\b{key}=(-?[\d.]+)', section)
            row[field] = found.group(1) if found else None
        rows[number] = row
    if not rows:
        raise SystemExit(f'{os.path.basename(save_path)} names no character with a current_strength, of '
                         f'{len(index)} it names at all: the save is written another way than this reads it')
    return rows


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


def _best(counts: dict[tuple[P, str], int], asked: int) -> tuple[P, str, int] | None:
    """The place that holds for at least nineteen in twenty, and its form.

    Where a value fits both a four and an eight byte form the wider one is kept: a negative amount
    of gold sign-extends into the upper half, measured 28 August 2026, so the field really is
    eight bytes and the narrow match is the low half of it.
    """
    order = {'int32': 0, 'fixed64': 1, 'int64': 2, 'fixed32': 3, 'float64': 4, 'float32': 5}
    good = [(place, form, hits) for (place, form), hits in counts.items()
            if asked and hits >= 0.95 * asked]
    if not good:
        return None
    good.sort(key=lambda row: (-row[2], order.get(row[1], 9), row[0]))
    return good[0]


def derive_all(pid: int, rows: dict[int, Row]) -> tuple[
        dict[int, bytes], int, tuple[int, str, int], dict[str, int],
        dict[tuple[str, int, str], int], dict[tuple[str, int, int, str], int]]:
    """Every offset, found by laying the save beside the memory of the running game.

    A place counts only when it works for nineteen out of twenty characters rather than for one.
    That is what separates a field from a number that happened to sit somewhere once, and it is
    the reason this takes eighty characters instead of the player.
    """
    good, wrong = records_for(pid, list(rows))
    if len(good) < 20:
        raise SystemExit(f'only {len(good)} of {len(rows)} records could be read and matched; too few to derive on')
    length = len(next(iter(good.values())))

    name_counts: dict[tuple[int, str], int] = {}
    name_asked = 0
    for handle, chunk in good.items():
        wanted = rows[handle]['name']
        if wanted is None or not wanted.isalpha():
            continue
        name_asked += 1
        for offset in range(0, length - 32, 8):
            if string_at(chunk, offset) == wanted:
                name_counts[(offset, 'string')] = name_counts.get((offset, 'string'), 0) + 1
    name = _best(name_counts, name_asked)
    if not name:
        raise SystemExit('no offset carries the name of nineteen in twenty characters')

    patterns: dict[int, dict[bytes, list[tuple[str, str]]]] = {}
    asked: dict[str, int] = {}
    for handle in good:
        table: dict[bytes, list[tuple[str, str]]] = {}
        for field, _, _ in WANTED:
            text = rows[handle].get(field)
            if text is None:
                continue
            asked[field] = asked.get(field, 0) + 1
            for pattern, form in forms(text).items():
                table.setdefault(pattern, []).append((field, form))
        patterns[handle] = table

    scalar: dict[tuple[str, int, str], int] = {}
    for handle, chunk in good.items():
        for offset in range(length - 8):
            for width in (4, 8):
                for field, form in patterns[handle].get(chunk[offset:offset + width], ()):
                    scalar[(field, offset, form)] = scalar.get((field, offset, form), 0) + 1

    # The offsets that hold a pointer in every record; there are at least twenty, checked above.
    pointers = set.intersection(*({offset for offset in range(0, length - 8, 8)
                                   if POINTER[0] <= struct.unpack_from('<Q', chunk, offset)[0]
                                   < POINTER[1]} for chunk in good.values()))

    indirect: dict[tuple[str, int, int, str], int] = {}
    for pointer_offset in sorted(pointers):
        targets = {h: struct.unpack_from('<Q', c, pointer_offset)[0] for h, c in good.items()}
        chunks = channel.readmany(sorted(set(targets.values())), BEHIND)
        for handle in good:
            block = chunks.get(targets[handle])
            if block is None:
                continue
            for offset in range(len(block) - 8):
                for width in (4, 8):
                    for field, form in patterns[handle].get(block[offset:offset + width], ()):
                        spot = (field, pointer_offset, offset, form)
                        indirect[spot] = indirect.get(spot, 0) + 1
    return good, wrong, name, asked, scalar, indirect


def build(pid: int, rows: dict[int, Row], against: str) -> anchor.Model:
    """Derive and fold the result into the model, keeping the offsets relative to the handle
    field - the base `reports\\claims.json` and `check.py` already count against."""
    good, wrong, name, asked, scalar, indirect = derive_all(pid, rows)
    model = anchor.load_model()
    fields: dict[str, int] = {}
    places: dict[str, anchor.Place] = {}
    evidence: dict[str, str] = {}

    for field, _, _ in WANTED:
        direct = {(offset, form): hits for (f, offset, form), hits in scalar.items() if f == field}
        chosen = _best(direct, asked.get(field, 0))
        if chosen:
            fields[field] = chosen[0]
            evidence[field] = f'{int(chosen[2])} of {int(asked[field])} in the record'
            continue
        through: dict[tuple[tuple[int, int], str], int] = {}
        for (f, pointer, offset, form), hits in indirect.items():
            if f == field:
                through[((pointer, offset), form)] = hits
        reached = _best(through, asked.get(field, 0))
        if not reached:
            evidence[field] = (f'nowhere, in none of the six forms, in the record or the first 0x{BEHIND:X} bytes '
                               f'behind a pointer in it ({int(asked.get(field, 0))} characters carry it)')
            continue
        (pointer, offset), form, hits = reached
        places[field] = {'pointer': pointer, 'offset': offset, 'form': form}
        evidence[field] = f'{int(hits)} of {int(asked[field])} through the pointer at +0x{pointer:03x}'

    model['key'] = derive.build_key()
    model['name'] = {'offset': name[0], 'form': 'string'}
    model['fields'] = fields
    model['indirect'] = places
    model['evidence'] = evidence
    # Which save it was derived against belongs in the file. A save carries the state that wrote
    # it, so an offset table without its provenance is a number nobody can put back in context.
    model['derived_on'] = f"{time.strftime('%Y-%m-%d')}, {len(good)} characters, {int(wrong)} records unreadable or reused, against {against}"
    anchor.store_model(model)
    return model


def sample_slots(pid: int, wanted: int = 200) -> tuple[anchor.Model, dict[int, bytes]]:
    """Slots spread over the whole database, with what their record says about itself.

    Spread rather than the first few: the low numbers are the dead and the historical, and a check
    that only ever looks at those proves nothing about the ones a player meets.
    """
    model, starts, blocks = _layout(pid)
    slots = blocks * BLOCK
    step = max(1, slots // wanted)
    picked = list(range(0, slots, step))[:wanted]
    length = model['record_length'] - model['number_field_in_record']
    where = {slot: _record_address(starts, model, slot) for slot in picked}
    raw = channel.readmany(sorted(where.values()), length)
    out: dict[int, bytes] = {}
    for slot, address in where.items():
        chunk = raw.get(address)
        if chunk:
            out[slot] = chunk
    return model, out


def check(pid: int, wanted: int = 400) -> list[str]:
    """Does the stored derivation still hold against the game running right now?

    Four predictions, each able to fail on a shifted offset, and none of them needing a save.
    """
    defects: list[str] = []
    model, records = sample_slots(pid, wanted)
    if not records:
        return ['no record could be read at all; is a game loaded?']

    mask = model['number_mask']
    own = sum(1 for slot, chunk in records.items()
              if struct.unpack_from('<I', chunk, 0)[0] & mask == slot)
    if own < 0.9 * len(records):
        defects.append(f'only {int(own)} of {len(records)} records carry the slot they were read from, so the record '
                       'length or the handle offset has moved')

    if 'name' in model:
        readable = 0
        for text in names_of(records, model['name']['offset']).values():
            if text and len(text) >= 2 and text.isprintable():
                readable += 1
        if readable < 0.5 * len(records):
            defects.append(f"only {int(readable)} of {len(records)} records hold a readable name at +0x{model['name']['offset']:03x}")

    places = model.get('indirect', {})
    targets: dict[int, tuple[dict[int, int], dict[int, bytes]]] = {}
    per_pointer: dict[int, list[str]] = {}
    for field, place in places.items():
        per_pointer.setdefault(place['pointer'], []).append(field)
    for pointer in per_pointer:
        here: dict[int, int] = {}
        for slot, chunk in records.items():
            value = struct.unpack_from('<Q', chunk, pointer)[0]
            if POINTER[0] <= value < POINTER[1]:
                here[slot] = value
        # A missing pointer is not a defect. Measured 29 August 2026 over 200 slots spread across
        # the whole database: 51 carry no money block and 171 no landed block, because most
        # characters are neither alive nor a ruler. What would be a defect is too few to check on.
        if len(here) < 20:
            defects.append(f'only {len(here)} of {len(records)} records carry the pointer at +0x{pointer:03x}, too few to '
                           'check it against')
        targets[pointer] = (here, channel.readmany(sorted(set(here.values())), BEHIND))

    live: dict[int, dict[str, int | float]] = {}
    for slot in records:
        values: dict[str, int | float] = {}
        for field, place in places.items():
            here, chunks = targets[place['pointer']]
            block = chunks.get(here[slot]) if slot in here else None
            if block is not None and place['offset'] + 8 <= len(block):
                values[field] = value_of(block, place['offset'], place['form'])
        live[slot] = values

    for left, how, right in RELATIONS:
        if left not in places or right not in places:
            continue
        held = broken = 0
        for values in live.values():
            if left not in values or right not in values or values[right] <= 0:
                continue
            if values[left] <= values[right]:
                held += 1
            else:
                broken += 1
        if held + broken >= 20 and held < 0.95 * (held + broken):
            defects.append(f'{left} {how} {right} fails for {int(broken)} of the {int(held + broken)} characters where it applies')

    # A shifted offset usually lands on an identifier or half a pointer, and those are enormous.
    # The band is wide on purpose: it is here to catch nonsense, not to judge a rich duke.
    for field, place in places.items():
        limit = 10 ** 11 if place['form'].startswith('fixed') else 10 ** 7
        seen = [values[field] for values in live.values() if field in values]
        wild = [value for value in seen if abs(value) > limit]
        if len(seen) >= 20 and len(wild) > 0.05 * len(seen):
            defects.append(f'{field} is outside any believable range for {len(wild)} of the {len(seen)} characters that '
                           'carry it')
    return defects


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


def derive_player(pid: int, number: int) -> list[int]:
    """Where the module keeps the handle of the character being played, derived against a save.

    The game does not keep a pointer to the player's record: searching all of memory for the
    address of that record gave exactly one hit, on the heap, with no class around it. What it
    keeps is the handle, the way it refers to a character everywhere else, and it keeps it inside
    the module, where a place is fixed within a build.

    Measured 30 August 2026 on the administrative state: six places in the module held 50149, the
    number the save writes down for its player. All six followed a mod event that moved the player
    to another character, and all six followed a load of another state. So they are kept as six
    witnesses rather than narrowed down to one: four bytes is a weak pattern, and a disagreement
    between them is worth hearing about instead of being resolved by picking a favourite.

    **Search on all four bytes.** The seven-byte search `anchor.derive_global` has to use for
    addresses would be wrong here for another reason: records sit next to each other, so a pattern
    that leaves out the low byte matches every neighbour in the block, and the DLL stops reporting
    at two hundred hits long before the real one appears.
    """
    base = vtablemap.module_base(pid)
    pattern = struct.pack('<I', number).hex()
    if pattern[:2] == '00':
        raise SystemExit(f'character {int(number)} begins with a zero byte, so it cannot lead a search; '
                         'derive against a state whose player has another number')
    answer = channel.ask(f'findin {base:x} {base + memory.image_size():x} {pattern}', timeout=900)
    spots = [int(line.split('\t')[1], 16) - base
             for line in answer.split('\n') if line.startswith('t\t')]
    if not spots:
        raise SystemExit(f'no place in the module holds {int(number)}; either this is not the player of the '
                         'state that is loaded, or the game keeps him somewhere else now; the search '
                         f'{derive.skipped(derive.skips(answer)) or "skipped nothing"}')
    model = anchor.load_model()
    # One state leaves coincidences in: on 1.20.0.3 the 1066 player, 32769, sat in 27 places and the
    # 867 player in 8, and only 6 held both. So a second derivation on the same build keeps the
    # places both states agree on, and says which characters it rests on.
    # The spots carry their own build key. The file's `key` moves whenever `anchor` derives one
    # global again, and on 21 October 2026 it had moved to 1.20.1.1 over the spots of 1.20.0.3,
    # which this would have taken for an earlier derivation on the same build.
    earlier = (model.get('player_spots') if model.get('player_key') == derive.build_key() else None) or []
    if earlier:
        both = sorted(set(spots) & {int(spot, 16) for spot in earlier})
        if not both:
            raise SystemExit('no place held the player in this state and in the one before; '
                             'the player is kept somewhere else, or one of the two was not loaded')
        spots = both
    model['key'] = derive.build_key()
    model['player_key'] = derive.build_key()
    model['player_spots'] = [f'{spot:x}' for spot in sorted(spots)]
    model['player_derived_on'] = time.strftime('%Y-%m-%d %H:%M') + f' against character {int(number)}' \
        + (', keeping the places that also held the player before ({})'.format(model.get('player_derived_on', '?')) if earlier else '')
    anchor.store_model(model)
    return sorted(spots)


def player(pid: int) -> tuple[int, str | None]:
    """The handle of the character being played, and the name that goes with it.

    Every stored place has to say the same thing and the answer has to be a character the database
    knows, because a stop condition that quietly returns nonsense is worse than none: a state that
    has been moved to another character looks perfectly normal from the tree - the date is right,
    the windows are there - and everything measured after it is about somebody else.
    """
    model = stored()
    if model is None or model.get('player_key') != derive.build_key() or not model.get('player_spots'):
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


# Recomputed around loading, so the file the game was started from disagrees with memory for them.
# Measured 29 August 2026 on two states: against the save loaded from, the seven below disagree
# for a third of all characters while every other field agrees to the unit; against a save written
# from the loaded state, all of them agree for all characters.
RECOMPUTED_ON_LOAD = ('current_strength', 'strength', 'strength_for_liege',
                      'strength_without_hires', 'levy', 'power', 'max_power')
# Refreshed on each character's own day of the month, so on a state that has not run a month since
# it began memory disagrees with the save for it. Measured 4 December 2026 on Harold, 1.21.1: begun
# on 15 September 1066 and never run, 0 of 358 agreed and the save's number stood nowhere behind
# the money pointer for 600 characters, with gold as the control at 600 of 600; after the clock ran
# to 9 October, 289 of 358 agreed and the others still held their old number; on Ghur played, 15
# months in, all agree.
REFRESHED_BY_MONTH = ('balance',)


def compare(pid: int, save_path: str, count: int = 400) -> tuple[
        dict[str, tuple[int, int]], int, int, list[str], int]:
    """Every derived field of many characters, laid beside the save. The regression test.

    Returns per field how often memory and save agree, split into the fields that survive a load
    and the seven that do not - because a disagreement in the second group says the answer key is
    the wrong file, and a disagreement in the first says a field has moved.
    """
    model, _starts, blocks = _layout(pid)
    slots = blocks * BLOCK
    rows = answer_key(save_path)
    handles = sorted(rows)[::max(1, len(rows) // count)][:count]
    good, wrong = records_for(pid, handles)
    pointers = {p['pointer'] for p in model.get('indirect', {}).values()}
    blocks_read: dict[int, tuple[dict[int, int], dict[int, bytes]]] = {}
    for pointer in pointers:
        targets = {h: struct.unpack_from('<Q', c, pointer)[0] for h, c in good.items()}
        blocks_read[pointer] = (targets, channel.readmany(sorted(set(targets.values())), BEHIND))

    counters: dict[str, tuple[int, int]] = {}
    misses: list[str] = []
    names = names_of(good, model['name']['offset']) if 'name' in model else {}
    for handle, chunk in good.items():
        live: dict[str, int | float | str] = {}
        if handle in names:
            live['name'] = names[handle]
        for field, offset in model['fields'].items():
            live[field] = struct.unpack_from('<i', chunk, offset)[0]
        for field, place in model.get('indirect', {}).items():
            targets, chunks = blocks_read[place['pointer']]
            block = chunks.get(targets[handle])
            if block is not None:
                live[field] = value_of(block, place['offset'], place['form'])
        for field, text in rows[handle].items():
            if text is None or field not in live or live[field] is None:
                continue
            behind = model.get('indirect', {}).get(field)
            form = behind['form'] if behind else 'int32'
            if field == 'name':
                # No conversion is needed here, and that was measured rather than assumed on
                # 29 August 2026: the record holds exactly the form the save writes, `SU_rI_` and
                # not `Sūrī`, for all 73 substituted names among four hundred characters. Turning
                # that key into the name a player hears is the presentation layer's job.
                agrees = live[field] == text
            elif form.startswith('fixed'):
                agrees = live[field] == to_fixed(text)
            elif '.' in text:
                continue
            else:
                agrees = live[field] == int(text)
            ok, total = counters.get(field, (0, 0))
            counters[field] = (ok + (1 if agrees else 0), total + 1)
            if not agrees and len(misses) < 5:
                misses.append(f'{field} of character {int(handle)}: memory {live[field]}, save {text}')
    return counters, len(good), wrong, misses, slots


USAGE = ('usage: python -m tools.ck3.model <pid>, or <pid> <save> to derive again, '
         'or <pid> --player <save> to derive where the player is kept')


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(USAGE)
    pid = int(sys.argv[1])
    vtablemap.configure(pid)
    fields = derive.stored()
    if fields is None:
        raise SystemExit('no stored derivation for this build of the game: derive it first with '
                         'python -m tools.ck3.derive <pid>')
    derive.configure_channel(fields)

    if len(sys.argv) > 3 and sys.argv[2] == '--player':
        path = savegame.named(sys.argv[3])
        number = savegame.player(savegame.unpack(path))
        spots = derive_player(pid, int(number))
        print(f"{os.path.basename(path)} says its player is {number}; {len(spots)} places in the module hold it: {', '.join(f'+{spot:x}' for spot in spots)}")
        handle, name = player(pid)
        print(f'reading it back gives {int(handle)}, {name}')
        return

    if len(sys.argv) > 2:
        path = savegame.named(sys.argv[2])
        print(f'deriving against {os.path.basename(path)}')
        rows = answer_key(path)
        spread = sorted(rows)[::max(1, len(rows) // 80)][:80]
        model = build(pid, {h: rows[h] for h in spread}, against=os.path.basename(path))
        print('{}\n'.format(model['derived_on']))
        print('name at +0x{:03x}'.format(model['name']['offset']))
        for field, _, _ in WANTED:
            if field in model['fields']:
                print(f"   {field!s:<24} record +0x{model['fields'][field]:03x}            {model['evidence'][field]}")
            elif field in model['indirect']:
                place = model['indirect'][field]
                print(f"   {field!s:<24} record +0x{place['pointer']:03x} -> +0x{place['offset']:03x} {place['form']!s:<8} {model['evidence'][field]}")
            else:
                print(f"   {field!s:<24} {model['evidence'][field]}")
        print()

    if stored() is None:
        raise SystemExit('there is no derivation for this build; give a save to derive against')
    defects = check(pid)
    for defect in defects:
        print(f'DEFECT: {defect}')
    print('the stored derivation %s' % (f'has {len(defects)} defects' if defects
                                        else 'holds against the running game'))


if __name__ == '__main__':
    terminal.utf8()
    main()
