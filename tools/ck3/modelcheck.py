"""Checks the stored derivation of the character record against the running game, without a save."""
import struct

from product.engine import channel
from product.model import anchor, records
from product.model.records import BEHIND, BLOCK, POINTER, names_of, value_of

# Relations that hold by definition, used to check the derivation without a save. Skipped for a
# character whose block is empty, because an unlanded one carries zeros and proves nothing.
RELATIONS = [
    ('current_strength', '<=', 'strength'),
    ('strength_without_hires', '<=', 'strength'),
    ('levy', '<=', 'current_strength'),
    ('power', '<=', 'max_power'),
]


def sample_slots(pid: int, wanted: int = 200) -> tuple[anchor.Model, dict[int, bytes]]:
    """Slots spread over the whole database, with what their record says about itself.

    Spread, because the low numbers are the dead and the historical a player never meets."""
    model, starts, blocks = records._layout(pid)
    slots = blocks * BLOCK
    step = max(1, slots // wanted)
    picked = list(range(0, slots, step))[:wanted]
    length = model['record_length'] - model['number_field_in_record']
    where = {slot: records._record_address(starts, model, slot) for slot in picked}
    raw = channel.readmany(sorted(where.values()), length)
    out: dict[int, bytes] = {}
    for slot, address in where.items():
        chunk = raw.get(address)
        if chunk:
            out[slot] = chunk
    return model, out


def check(pid: int, wanted: int = 400) -> list[str]:
    """What no longer holds of the stored derivation in the running game, from four predictions that
    each fail on a shifted offset and need no save."""
    defects: list[str] = []
    model, sampled = sample_slots(pid, wanted)
    if not sampled:
        return ['no record could be read at all; is a game loaded?']

    mask = model['number_mask']
    own = sum(1 for slot, chunk in sampled.items()
              if struct.unpack_from('<I', chunk, 0)[0] & mask == slot)
    if own < 0.9 * len(sampled):
        defects.append(f'only {int(own)} of {len(sampled)} records carry the slot they were read from, so the record '
                       'length or the handle offset has moved')

    if 'name' in model:
        readable = 0
        for text in names_of(sampled, model['name']['offset']).values():
            if text and len(text) >= 2 and text.isprintable():
                readable += 1
        if readable < 0.5 * len(sampled):
            defects.append(f"only {int(readable)} of {len(sampled)} records hold a readable name at +0x{model['name']['offset']:03x}")

    places = model.get('indirect', {})
    targets: dict[int, tuple[dict[int, int], dict[int, bytes]]] = {}
    per_pointer: dict[int, list[str]] = {}
    for field, place in places.items():
        per_pointer.setdefault(place['pointer'], []).append(field)
    for pointer in per_pointer:
        here: dict[int, int] = {}
        for slot, chunk in sampled.items():
            value = struct.unpack_from('<Q', chunk, pointer)[0]
            if POINTER[0] <= value < POINTER[1]:
                here[slot] = value
        # A missing pointer is not a defect, too few to check on is: of 200 slots spread over the
        # database 51 carried no money block and 171 no landed block (29 August 2026).
        if len(here) < 20:
            defects.append(f'only {len(here)} of {len(sampled)} records carry the pointer at +0x{pointer:03x}, too few to '
                           'check it against')
        targets[pointer] = (here, channel.readmany(sorted(set(here.values())), BEHIND))

    live: dict[int, dict[str, int | float]] = {}
    for slot in sampled:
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
