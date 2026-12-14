"""Derives the character record against a save: the place of every field, and where the module keeps
the player.
"""
import struct
import time
from typing import TypeVar

from product.derivation import offsets, search
from product.engine import channel, memory, vtablemap
from product.model import anchor
from product.model.records import BEHIND, POINTER, records_for, string_at
from tools.ck3.answerkey import WANTED, Row, forms

# A place in a record, or a pointer and the offset behind it.
P = TypeVar('P')


def _best(counts: dict[tuple[P, str], int], asked: int) -> tuple[P, str, int] | None:
    """The place that holds for at least nineteen in twenty characters, and its form, the
    eight-byte fixed form before the four-byte one.

    A negative amount of gold sign-extends into the upper half (28 August 2026)."""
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
    """Every offset, found by laying the save beside the memory of the running game, where a place
    counts only when it works for nineteen in twenty characters."""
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

    model['key'] = offsets.build_key()
    model['name'] = {'offset': name[0], 'form': 'string'}
    model['fields'] = fields
    model['indirect'] = places
    model['evidence'] = evidence
    # Which save it was derived against belongs in the file: an offset table without its provenance
    # is a number nobody can put back in context.
    model['derived_on'] = f"{time.strftime('%Y-%m-%d')}, {len(good)} characters, {int(wrong)} records unreadable or reused, against {against}"
    anchor.store_model(model)
    return model


def derive_player(pid: int, number: int) -> list[int]:
    """Where the module keeps the handle of the character being played, searched on all four bytes
    of the number a save gives.

    Six places held the player on 30 August 2026, all six followed a change of player and a load,
    so all six are kept as witnesses."""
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
                         f'{search.skipped(search.skips(answer)) or "skipped nothing"}')
    model = anchor.load_model()
    # A second derivation on the same build keeps the places both states agree on: on 1.20.0.3 the
    # 1066 player sat in 27 places, the 867 player in 8, and 6 held both. The spots carry their own
    # build key, since the file's `key` moves whenever `anchor` derives a global again.
    earlier = (model.get('player_spots') if model.get('player_key') == offsets.build_key() else None) or []
    if earlier:
        both = sorted(set(spots) & {int(spot, 16) for spot in earlier})
        if not both:
            raise SystemExit('no place held the player in this state and in the one before; '
                             'the player is kept somewhere else, or one of the two was not loaded')
        spots = both
    model['key'] = offsets.build_key()
    model['player_key'] = offsets.build_key()
    model['player_spots'] = [f'{spot:x}' for spot in sorted(spots)]
    model['player_derived_on'] = time.strftime('%Y-%m-%d %H:%M') + f' against character {int(number)}' \
        + (', keeping the places that also held the player before ({})'.format(model.get('player_derived_on', '?')) if earlier else '')
    anchor.store_model(model)
    return sorted(spots)
