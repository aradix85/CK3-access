"""The holy wars being fought now: who attacks, who defends, and the name the game gives each.

The game keeps every war in a database of `CWar`; a record names its own id, its main attacker and
main defender, and the name the game shows, and points at the type of its casus belli, which
carries the key (measured 13 December 2026, 1.21.1.1: all 47 wars of Ghur 871 and all 6 of
Harold with a holy war, `countymodel.py`). **A holy war is one whose casus belli the game flags
so** in `common/casus_belli_types`, `is_holy_war` or `is_great_holy_war`
(`mapscripts.holy_war_casus_belli`): the ledger counts a faith 1 holy war where Castile, Catholic,
wages a minor holy war on Toledo and the Pope a crusade, and the papal wars carry the flag too.

Product side: nothing here loads a measuring tool.
"""
import struct
from typing import NamedTuple

from product.disk import mapscripts
from product.engine import widgettree
from product.model import counties, numbering, records

CLASS = '.?AV?$TPdxRefDatabase@VCWar@@$07@@'


class War(NamedTuple):
    attacker: int       # the handle of the main attacker
    defender: int       # the handle of the main defender
    name: str           # as the game shows it, its links stripped
    great: bool         # a great holy war, a crusade or a jihad


def holy(pid: int) -> list[War]:
    """Every holy war fought now, great or not."""
    places = counties.stored()
    chunks = numbering.live(pid, CLASS, places['war_stride'], places['war_id'])
    types = numbering.keys_behind(chunks, places['war_type'], places['war_type_key'])
    flagged = mapscripts.holy_war_casus_belli()
    names = records.names_of({slot: chunk for slot, chunk in chunks.items() if types.get(slot) in flagged}, places['war_name'])
    return [War(struct.unpack_from('<I', chunks[slot], places['war_attacker'])[0],
                struct.unpack_from('<I', chunks[slot], places['war_defender'])[0],
                ' '.join(widgettree.strip_markup(name).split()), flagged[types[slot]]) for slot, name in names.items()]
