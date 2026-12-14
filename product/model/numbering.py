"""Which number means which culture, faith, religion, rite, trait, title or holy site, read from the
running game, the only place the numbering of the loaded state stands.

Against the numbering of another save 2 of 237 faiths came out right (29 August 2026); a number
means something only inside the running state, since a player can found a faith or a culture.
"""
import struct

from product.engine import channel
from product.model import anchor, records
from product.model.numberdb import (
    HEAD,
    STRING,
    Layout,
    array_at,
    database_object,
    key_test,
    on_disk,
    stored,
)
from product.model.numberlayout import derive_layout


def _places(pid: int, kind: str, layout: Layout) -> dict[int, int]:
    """Per number the address where its key sits, as many as the database counts, in each of the
    three shapes."""
    address, shape = database_object(pid, kind)
    if shape == 'array':
        head = channel.read_known(address, HEAD)
        found = array_at(head, layout['array'])
        if found is None:
            raise SystemExit(f"the {kind} database no longer holds its array at +{layout['array']}")
        where, count = found
        raw = channel.read_known(where, count * 8)
        return {n: struct.unpack_from('<Q', raw, n * 8)[0] + layout['key'] for n in range(count)}
    starts, count = records.block_table(address)
    rows = {n: starts[n // records.BLOCK] + (n % records.BLOCK) * layout['record'] for n in range(count)}
    if shape == 'blocks':
        return {n: at + layout['key'] for n, at in rows.items()}
    spots = {n: at + layout['pointer'] for n, at in rows.items()}
    held = channel.readmany(sorted(spots.values()), 8)
    out: dict[int, int] = {}
    for number, at in spots.items():
        chunk = held.get(at)
        if chunk and len(chunk) == 8:
            target = struct.unpack('<Q', chunk)[0]
            if records.POINTER[0] <= target < records.POINTER[1]:
                out[number] = target + layout['key']
    return out


def layout_of(pid: int, kind: str) -> Layout:
    """The layout of a database for this build, derived first where it is not stored yet."""
    layout = stored(kind)
    if layout is None:
        keys(pid, kind)
        layout = stored(kind)
    if layout is None:
        raise SystemExit(f'the layout of the {kind} database was derived but not stored')
    return layout


def rows(pid: int, kind: str) -> dict[int, int]:
    """Number -> the address of its record, in a block database whose layout is known: the record
    holds more than the key, the faith of a rite for one (`counties`)."""
    layout = layout_of(pid, kind)
    starts, count = records.block_table(database_object(pid, kind)[0])
    return {n: starts[n // records.BLOCK] + (n % records.BLOCK) * layout['record'] for n in range(count)}


def records_and_objects(pid: int, kind: str) -> dict[int, tuple[int, int]]:
    """Number -> (its record, the object the record points at), in a database of the indirect
    shape: a title record holds who holds the title, its object the key (`counties`)."""
    at = rows(pid, kind)
    layout = layout_of(pid, kind)
    held = channel.readmany([row + layout['pointer'] for row in at.values()], 8)
    return {n: (row, struct.unpack('<Q', held[row + layout['pointer']])[0]) for n, row in at.items()
            if row + layout['pointer'] in held}


def live(pid: int, cls: str, stride: int, own: int) -> dict[int, bytes]:
    """Slot -> its record, for every record in every block that carries its own slot number, in a
    database of game state that keeps empty slots: the council tasks and the wars (`conversion`,
    `wars`).

    A war that ended leaves a gap: on Ghur 871 nine of the 47 wars stood beyond slot 47
    (13 December 2026)."""
    starts, _ = records.block_table(anchor.object_of(pid, cls))
    mask = anchor.load_model()['number_mask']
    at = {slot: starts[slot // records.BLOCK] + (slot % records.BLOCK) * stride for slot in range(len(starts) * records.BLOCK)}
    held = channel.readmany(list(at.values()), stride)
    return {slot: held[row] for slot, row in at.items()
            if row in held and struct.unpack_from('<I', held[row], own)[0] & mask == slot}


def keys_behind(chunks: dict[int, bytes], at: int, key: int) -> dict[int, str]:
    """Number -> the key of the object the pointer at `at` of its record leads to, read at `key`
    in that object: the type of a council task or of a war's casus belli."""
    pointers = {n: struct.unpack_from('<Q', chunk, at)[0] for n, chunk in chunks.items()}
    valid = {p for p in pointers.values() if records.POINTER[0] <= p < records.POINTER[1]}
    texts = channel.readmany([p + key for p in valid], STRING)
    found = records.names_of({p: texts[p + key] for p in valid if p + key in texts}, 0)
    return {n: found[p] for n, p in pointers.items() if p in found}


def _read(pid: int, kind: str, layout: Layout) -> tuple[int, dict[int, str]]:
    places = _places(pid, kind, layout)
    chunks = channel.readmany(sorted(places.values()), STRING)
    found = records.names_of({n: chunks[a] for n, a in places.items() if a in chunks}, 0)
    return len(places), found


def _holds(kind: str, count: int, found: dict[int, str]) -> bool:
    """Does this reading prove itself: every number with a well-formed key or an empty one, and nine
    in ten of them keys the files carry, the rest founded in play.

    Ghur played, saved on 1.20 and loaded on 1.21.0.3, kept 173 empty title slots among 18,722
    (21 November 2026)."""
    known = on_disk(kind)
    shaped = key_test(known)
    if len(found) != count or any(text and not shaped.match(text) for text in found.values()):
        return False
    return sum(1 for text in found.values() if text in known) >= 0.9 * count


def keys(pid: int, kind: str) -> dict[int, str]:
    """Number -> key from the running game, the files proving the reading and never making it, the
    layout derived again where the stored one does not hold, and an empty key left out."""
    layout = stored(kind)
    count, found = _read(pid, kind, layout) if layout else (0, {})
    if not layout or not _holds(kind, count, found):
        layout = derive_layout(pid, kind)
        count, found = _read(pid, kind, layout)
        if not _holds(kind, count, found):
            raise SystemExit(f'the layout just derived for {kind} does not read {int(count)} keys; what is not '
                             f'derived is the head of the database (`anchor.HEAD`) and the {records.BLOCK} slots '
                             'of a block, so look there')
    return {number: key for number, key in found.items() if key}


def key(pid: int, kind: str, number: int) -> str | None:
    """The key of one number of a block or an indirect database, read alone in a few reads, or None
    where the database does not hold it or its key is empty."""
    layout = layout_of(pid, kind)
    address, shape = database_object(pid, kind)
    starts, count = records.block_table(address)
    if not 0 <= number < count:
        return None
    at = starts[number // records.BLOCK] + (number % records.BLOCK) * layout['record']
    if shape == 'indirect':
        at = struct.unpack('<Q', channel.read_known(at + layout['pointer'], 8))[0]
    found = records.names_of({number: channel.read_known(at + layout['key'], STRING)}, 0)
    return found.get(number) or None
