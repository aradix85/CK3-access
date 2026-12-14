"""Derives where the key sits in a record of a numbering database, proven by the keys the files carry,
and stores it under the key of this exe.
"""
import re
import struct
from typing import TypeVar

from product.derivation import offsets
from product.engine import channel
from product.model import anchor, records
from product.model.numberdb import (
    BEHIND,
    CHUNK,
    HEAD,
    SAMPLE,
    STRING,
    Layout,
    array_at,
    database_object,
    key_test,
    members,
    on_disk,
)

K = TypeVar('K')


def _key_at(chunk: bytes, at: int, shaped: re.Pattern[str]) -> bool:
    """Is there a key here at all - short enough to sit in place, or behind a pointer?"""
    text = records.string_at(chunk, at)
    if text is not None:
        return bool(shaped.match(text))
    return records.long_string_at(chunk, at) is not None


def _strides(spots: list[int], how_many: int) -> list[int]:
    """The distances that turn up most often between two marks in a row, commonest first."""
    counts: dict[int, int] = {}
    for i, first in enumerate(spots):
        for second in spots[i + 1:i + 40]:
            counts[second - first] = counts.get(second - first, 0) + 1
    if not counts:
        raise SystemExit('no key at all in this block')
    return sorted(counts, key=lambda distance: (-counts[distance], distance))[:how_many]


def _step(spots: list[int]) -> int:
    """The record length: the distance that turns up most often between two keys in a row."""
    return _strides(spots, 1)[0]


def _own_number_strides(block: bytes, rows: int) -> list[int]:
    """Record lengths at which a record's own slot number comes back, shortest first, each still to
    be proven by keys the files carry.

    The spacing of pointers is no measure: the culture record of 1848 bytes was not among the twenty
    commonest distances (21 October 2026, 1.20.1.1)."""
    words = len(block) // 4
    value = [v & 0xFFFFFF for v in struct.unpack_from(f'<{words}I', block)]
    twos = {i for i, v in enumerate(value) if v == 2}
    found: set[int] = set()
    for one in (i for i, v in enumerate(value) if v == 1):
        for stride in range(2, min(words - one, 4096), 2):         # whole words, records 8-aligned
            start = one - stride
            if one + stride not in twos or start < 0:
                continue
            seen = min(rows, (words - start) // stride)
            if seen >= 4 and all(value[start + n * stride] == n for n in range(seen)):
                found.add(stride * 4)
    if not found:
        raise SystemExit(f'no record in the first {len(block)} bytes of this block carries its own number, '
                         'at any record length that lets four fit in them, up to 16 kB')
    return sorted(found)


def _winner(scores: dict[K, int], what: str) -> K:
    """The one candidate the files agree with most, where a tie is a failure rather than a coin toss."""
    ranked = sorted(scores.items(), key=lambda pair: -pair[1])
    if not ranked:
        raise SystemExit(f'no {what} agrees with the files on disk')
    if len(ranked) > 1 and ranked[1][1] == ranked[0][1]:
        raise SystemExit(f'two candidates for the {what} score alike')
    return ranked[0][0]


def _agrees(chunks: dict[int, bytes], at: int, known: set[str]) -> int | None:
    """How many of these records show a key the files carry at this offset, or None if too few do.

    A long key is followed behind its pointer: counting only keys that fit in the record scored the
    religion field 16 of 49."""
    texts = records.names_of(chunks, at)
    if not texts:
        return None
    hits = sum(1 for text in texts.values() if text in known)
    return hits if hits >= 0.9 * len(texts) else None


def _derive_blocks(address: int, known: set[str]) -> Layout:
    """The record length from the spacing of keys the files carry, and the key field as the one the
    files match whole.

    A culture record carries a second key-shaped string 272 bytes before its own."""
    starts, filled = records.block_table(address)
    block = channel.read_known(starts[0], CHUNK)
    # The spacing of keys the files carry: on 1.20 a religion, faith or rite record also holds
    # strings that only look like one (2 October 2026).
    texts = records.names_of({at: block[at:at + STRING] for at in range(0, len(block) - STRING, 8)}, 0)
    spots = sorted(at for at, text in texts.items() if text in known)
    record = _step(spots)
    # Only the filled slots count: of the 154 religion records in the chunk 49 are filled.
    rows = min(filled, len(block) // record)
    chunks = {n: block[n * record:(n + 1) * record] for n in range(rows)}
    scores: dict[int, int] = {}
    for at in sorted({spot % record for spot in spots}):
        hits = _agrees(chunks, at, known)
        if hits:
            scores[at] = hits
    return {'record': record, 'key': _winner(scores, 'key field')}


def _derive_array(address: int, known: set[str]) -> Layout:
    """Which slot holds the array of definitions, and where the key sits inside one, scoring every
    slot, since the object holds more than one array over the same things."""
    head = channel.read_known(address, HEAD)
    shaped = key_test(known)
    scores: dict[tuple[int, int], int] = {}
    for at in range(0, HEAD - STRING, 8):
        found = array_at(head, at)
        entries = members(found, SAMPLE) if found else None
        if not entries:
            continue
        chunks = channel.readmany(entries, BEHIND)
        if len(chunks) < len(entries):
            continue
        for inside in sorted({spot for one in chunks.values()
                              for spot in range(0, BEHIND - STRING, 8) if _key_at(one, spot, shaped)}):
            hits = _agrees(chunks, inside, known)
            if hits:
                scores[(at, inside)] = hits
    if not scores:
        raise SystemExit(f'no array of definitions in this database: none of under 10000 pointers in its '
                         f'first {HEAD} bytes, with a key on disk in the first {BEHIND} bytes of a definition')
    at, inside = _winner(scores, 'array of definitions')
    return {'array': at, 'key': inside}


def _pointers_at(block: bytes, at: int, rows: int, record: int) -> dict[int, int] | None:
    """The value at this offset in every one of the first `rows` records, if all of them are
    pointers, since a field that only sometimes holds one leads to stray addresses."""
    out: dict[int, int] = {}
    for n in range(rows):
        value = struct.unpack_from('<Q', block, n * record + at)[0]
        if not records.POINTER[0] <= value < records.POINTER[1]:
            return None
        out[n] = value
    return out


def _derive_indirect(address: int, known: set[str]) -> Layout:
    """A block database whose record holds a pointer to the object with the key: the record length
    from the record's own number, and the length, pointer and key offset that read the most keys
    the files carry, the key offset kept relative to the pointer's value.

    A title record points eight bytes into its object, whose key sits at +0x20, so 24 is stored
    (1 September 2026)."""
    starts, filled = records.block_table(address)
    block = channel.read_known(starts[0], CHUNK)
    spots = [at for at in range(0, len(block) - 8, 8)
             if records.POINTER[0] <= struct.unpack_from('<Q', block, at)[0] < records.POINTER[1]]
    shaped = key_test(known)
    readings: dict[tuple[int, int, int], dict[int, str]] = {}
    for record in _own_number_strides(block, min(filled, SAMPLE)):
        rows = min(filled, len(block) // record, SAMPLE)
        for at in sorted({spot % record for spot in spots}):
            targets = _pointers_at(block, at, rows, record)
            if not targets:
                continue
            chunks = channel.readmany(sorted(set(targets.values())), BEHIND)
            by_slot = {n: chunks[where] for n, where in targets.items() if where in chunks}
            if len(by_slot) < rows:
                continue
            for inside in sorted({spot for one in by_slot.values()
                                  for spot in range(0, BEHIND - STRING, 8) if _key_at(one, spot, shaped)}):
                texts = records.names_of(by_slot, inside)
                if texts and _agrees(by_slot, inside, known):
                    readings[(record, at, inside)] = texts
    if not readings:
        raise SystemExit('no pointer in a record of this database leads to a key on disk within '
                         f'{BEHIND} bytes of where it points')
    return dict(zip(('record', 'pointer', 'key'), _one_reading(readings), strict=True))


def _one_reading(readings: dict[tuple[int, int, int], dict[int, str]]) -> tuple[int, int, int]:
    """Of the (record, pointer, key) that read keys the files carry, the one that reads the most,
    where two that tie have to read the same keys and the key nearest the pointer's target wins.

    A culture record holds two ways to its template (21 October 2026)."""
    best = max(len(texts) for texts in readings.values())
    tied = sorted((key for key, texts in readings.items() if len(texts) == best), key=lambda k: (k[2], k[1], k[0]))
    first = readings[tied[0]]
    if any(readings[other] != first for other in tied[1:]):
        raise SystemExit(f'{len(tied)} pointers lead to keys equally well and read different ones')
    return tied[0]


def derive_layout(pid: int, kind: str) -> Layout:
    """Where the key sits in a record of this database, kept under the key of this exe."""
    address, shape = database_object(pid, kind)
    known = on_disk(kind)
    if shape == 'blocks':
        layout = _derive_blocks(address, known)
    elif shape == 'indirect':
        layout = _derive_indirect(address, known)
    else:
        layout = _derive_array(address, known)
    stored = anchor.load_model()
    stored['key'] = offsets.build_key()
    stored.setdefault('databases', {})[kind] = layout
    anchor.store_model(stored)
    return layout
