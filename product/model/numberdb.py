"""The databases that number cultures, faiths, religions, rites, traits, titles and holy sites: their
class and shape, where the object sits, and what a key of each may look like.

Faiths, religions and rites keep the key in a record whose slot is the number, cultures, titles and
holy sites behind a pointer in it, and traits in an array of definitions that is the same on every
state.
"""
import re
import struct

from product.derivation import offsets
from product.disk import database, mapscripts
from product.engine import channel
from product.model import anchor, records

# Where the key sits in a record of one database: `record`, `key`, and `array` or `pointer`.
Layout = dict[str, int]

# The class of each database, and which of the three shapes it has.
CLASSES = {
    # Since 1.20 a culture record holds no key, only the names a player sees, and a pointer to its
    # template, which carries the key the save calls culture_template.
    'culture': ('.?AV?$TPdxRefDatabase@VCCulture@@$07@@', 'indirect'),
    'faith': ('.?AV?$TPdxRefDatabase@VCFaith@@$07@@', 'blocks'),
    'religion': ('.?AV?$TPdxRefDatabase@VCReligion@@$07@@', 'blocks'),
    # Since 1.20 a character carries a rite and the faith follows from it.
    'rite': ('.?AV?$TPdxRefDatabase@VCRite@@$07@@', 'blocks'),
    'trait': ('.?AVCTraitDatabase@@', 'array'),
    'title': ('.?AV?$TPdxRefDatabase@VCLandedTitle@@$07@@', 'indirect'),
    # A holy site record holds no key, only a pointer to its type, which the save calls
    # holy_site_type and which carries it.
    'holy_site': ('.?AV?$TPdxRefDatabase@VCHolySite@@$07@@', 'indirect'),
}
CHUNK = channel.READ_MOST   # of the first block, and a block is longer: 1024 records
STRING = 32
SAMPLE = 32
HEAD = 256                  # how far into an array database its array is looked for
BEHIND = 512                # how far behind a pointer a key is looked for


def key_test(known: set[str]) -> re.Pattern[str]:
    """What a key of this database may look like: the characters the files use for it, plus digits
    and the underscore for what the game founds itself, such as `dynamic_rite_151`.

    Written by hand it turned down perfect readings five times, of `yi`, `RICE_hafsa`, `d_al-qays`,
    `b_ka'abir` and the founded rites, the last on 21 October 2026."""
    letters = ''.join(sorted(set(''.join(known)) | set('0123456789_')))
    return re.compile(f'^[A-Za-z][{re.escape(letters)}]+$')


def on_disk(kind: str) -> set[str]:
    """Every key of this database as the files give it, mods merged in the engine's own order, the
    titles from `mapscripts.titles`, the one place that tells a title key by its tier letter."""
    if kind == 'title':
        return set(mapscripts.titles())
    return {key for key, _, _ in database.entries(kind)}


def _is_array_database(address: int) -> bool:
    """A CTraitDatabase: an array with its length beside it whose entries are addresses, since a
    copy on the stack passes on pointer and length alone."""
    head = channel.read(address, HEAD)
    if head is None:
        return False
    return any(members(found) for found in
               (array_at(head, at) for at in range(0, HEAD - STRING, 8)) if found)


def array_at(head: bytes, at: int) -> tuple[int, int] | None:
    """(address, count) of the pointer array sitting at this offset, or None."""
    where, count = struct.unpack_from('<QI', head, at)
    if not records.POINTER[0] <= where < records.POINTER[1] or not 0 < count < 10000:
        return None
    return where, count


def members(found: tuple[int, int], how_many: int = 8) -> list[int] | None:
    """The first few entries of that array, or None when they are not pointers at all."""
    where, count = found
    raw = channel.read(where, min(count, how_many) * 8)
    if not raw:
        return None
    entries = [struct.unpack_from('<Q', raw, i * 8)[0] for i in range(len(raw) // 8)]
    return entries if all(records.POINTER[0] <= one < records.POINTER[1] for one in entries) else None


def database_object(pid: int, kind: str) -> tuple[int, str]:
    """The address of the object of this database, and its shape."""
    name, shape = CLASSES[kind]
    valid = _is_array_database if shape == 'array' else anchor.is_ref_database
    return anchor.object_of(pid, name, valid), shape


def stored(kind: str) -> Layout | None:
    """The layout of this database stored for this build, or None."""
    model = anchor.load_model()
    if model.get('key') != offsets.build_key():
        return None
    return model.get('databases', {}).get(kind)
