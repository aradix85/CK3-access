"""The answer key: what a save says about every landed character, and which fields disagree with
memory for another reason than a moved offset.
"""
import os
import re
import struct

from tools.ck3 import savegame

# What the save says about one character, as the text the save writes: the name, then each field of
# `WANTED`, None where the save writes nothing.
Row = dict[str, str | None]

# The fields looked for, with where the save keeps them. `alive` and `landed` name the block of
# the character's save entry; the memory side is what `modelderive` derives.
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

# Recomputed around loading: against the save the state was loaded from these disagree for a third
# of all characters, against a save written from the loaded state for none (29 August 2026).
RECOMPUTED_ON_LOAD = ('current_strength', 'strength', 'strength_for_liege',
                      'strength_without_hires', 'levy', 'power', 'max_power')
# Refreshed on each character's own day of the month: on Harold, begun and never run, 0 of 358
# agreed, and 289 once the clock had run three weeks (1.21.1, 4 December 2026).
REFRESHED_BY_MONTH = ('balance',)


def to_fixed(text: str) -> int:
    """A decimal from the save as the whole number the game keeps, the point moved five places
    through the digits.

    A float turns 36.06569 into 3606568.9999."""
    sign = -1 if text.startswith('-') else 1
    whole, _, fraction = text.lstrip('-+').partition('.')
    return sign * int(whole + (fraction + '00000')[:5])


def forms(text: str) -> dict[bytes, str]:
    """Every byte form, of six, this value could be kept in, named so that a negative result says
    what was looked for."""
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


def answer_key(save_path: str) -> dict[int, Row]:
    """What the save says about every landed character, as text, since the byte form is decided
    per field later.

    `power` is a whole number for one character and 34891.956 for the next."""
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
