"""What the red cross and the green tick of the game say where no text does: a choice that cannot be
made, and a requirement that is met or not.
"""
from product.disk import guibuild
from product.engine import recorded
from product.reading import widgets
from product.voice import wording

CROSS = 'icon_cross.dds'
TICK = 'icon_check.dds'
# The words the same two marks have in a text of the game (`icons`).
SAID = {TICK: 'icon_trigger_pass', CROSS: 'icon_trigger_fail'}


def _mark(source: guibuild.Node | None) -> str | None:
    """Which of the two this widget draws under a condition of its own, when no tooltip of its own
    makes it a line itself, or None."""
    if (source is None or not (guibuild.attribute(source, 'visible') or '').startswith('[')
            or any(guibuild.attribute(source, key) for key in ('tooltip', 'raw_tooltip'))):
        return None
    picture = (guibuild.attribute(source, 'texture') or '').rsplit('/', 1)[-1]
    return picture if picture in SAID else None


def crossed(record: recorded.Record, by_address: dict[str, recorded.Harvested],
            source_of: dict[int, guibuild.Node | None], area: tuple[int, int]) -> set[str]:
    """The buttons and pictures the game draws its red cross on while a condition holds, though they
    still take a click or show their tooltip, such as a decision that is not possible.

    Without the condition every save said unavailable, for the cross in the picture that says its
    achievements are off (16 December 2026)."""
    found: set[str] = set()
    for node in record['tree']:
        hangs_in = by_address.get(node['parent'])
        if hangs_in is None or _mark(source_of.get(id(node))) != CROSS or not widgets.on_screen(node, by_address, area):
            continue
        button = widgets.button_of(hangs_in, by_address)
        if button is not None:
            found.add(button['address'])
        elif hangs_in['class'] == 'Icon':
            found.add(hangs_in['address'])
    return found


def requirements(record: recorded.Record, by_address: dict[str, recorded.Harvested],
                 source_of: dict[int, guibuild.Node | None], area: tuple[int, int]) -> dict[str, str]:
    """Text -> "met:" or "not met:" for a text its gui file sets alone beside a tick and a cross, of
    which the game draws one.

    Read in the gui files of 1.21.2, these are the six requirements to create a title, where "You
    have the approval of the Head of Faith" may stand behind a cross; the answer to a proposal
    stands beside the same two with three texts and says itself what it is (16 December 2026)."""
    beside: dict[str, list[str]] = {}
    for node in record['tree']:
        if node['text']:
            beside.setdefault(node['parent'], []).append(node['address'])
    found: dict[str, str] = {}
    for node in record['tree']:
        mark = _mark(source_of.get(id(node)))
        parent = by_address.get(node['parent'])
        row = source_of.get(id(parent)) if parent is not None else None
        if mark is None or row is None or not widgets.on_screen(node, by_address, area):
            continue
        if ({_mark(child) for child in row['children']} >= set(SAID)
                and sum(1 for child in row['children'] if guibuild.written(child)) == 1):
            found.update(dict.fromkeys(beside.get(node['parent'], []), wording.say(SAID[mark])))
    return found
