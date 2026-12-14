"""Which counties councils are converting now: the court chaplain's conversion of a county to his
ruler's faith, and the steward's promotion of his ruler's culture.

The game keeps every task a councillor works in a database of `CActiveCouncilTask`; a record
names its own id, the ruler whose council works it and the province it targets, and points at
its type, which carries the key (measured 13 December 2026 on Ghur played, 1.21.1.1:
all 12346 tasks of the save, `countymodel.py`). Which tasks convert is read from the game's own
files: `task_conversion` in `common/council_tasks/00_court_chaplain_tasks.txt`, and
`task_promote_culture` in `00_steward_tasks.txt`.

Product side: nothing here loads a measuring tool.
"""
import struct
from typing import NamedTuple

from product.model import counties, numbering

CLASS = '.?AV?$TPdxRefDatabase@VCActiveCouncilTask@@$07@@'
CONVERTS = {'task_conversion': 'faith', 'task_promote_culture': 'culture'}


class Task(NamedTuple):
    converts: str       # 'faith' or 'culture'
    court: int          # the handle of the ruler whose council works it
    province: int       # the province it targets


def active(pid: int) -> list[Task]:
    """Every conversion of faith or culture a council works now."""
    places = counties.stored()
    chunks = numbering.live(pid, CLASS, places['task_stride'], places['task_id'])
    types = numbering.keys_behind(chunks, places['task_type'], places['task_type_key'])
    return [Task(CONVERTS[types[slot]], struct.unpack_from('<I', chunk, places['task_court'])[0],
                 struct.unpack_from('<I', chunk, places['task_target'])[0])
            for slot, chunk in chunks.items() if types.get(slot) in CONVERTS]
