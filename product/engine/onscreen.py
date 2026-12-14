"""What of the widget tree is drawn: the state byte and alpha, the state of a switch, and the
offsets and drawing area of this run that these questions and those of `geometry` stand on.

The offsets and the drawing area belong to a run: `derive.fields_for` publishes them through
`use_fields` and `use_screen`, and every question stops loudly until it has.
"""
import struct
from collections.abc import Iterable

from product.engine import channel, gamewindow, recorded, widgettree


def window_size(pid: int) -> tuple[int, int]:
    """The drawing area of the game window, live from Windows, since `pdx_settings.txt` is only
    written on exit."""
    hwnd, _, _ = gamewindow.window_of(pid)
    return gamewindow.client_size(hwnd)


ALPHA: int | None = None
WINDOW_FLAG: int | None = None
SCALE: int | None = None
DRAWING_AREA: tuple[int, int] | None = None


def use_screen(pid: int) -> tuple[int, int]:
    """Publish the drawing area of this run, asked once, since it is fixed while the game runs.

    A guessed 1600x900 in `click.on_screen` called good widgets off screen once the drawing area
    became 1920x1200."""
    global DRAWING_AREA
    DRAWING_AREA = window_size(pid)
    return DRAWING_AREA


def drawing_area() -> tuple[int, int]:
    """The drawing area published for this run, or a hard stop."""
    if DRAWING_AREA is None:
        raise SystemExit('the drawing area is not known yet: call use_screen(pid) first, or '
                         'derive.fields_for(pid), which does it')
    return DRAWING_AREA


def use_fields(alpha: int | None, flag: int | None, scale: int | None) -> None:
    """Publish the two visibility offsets and the scale offset for this build, as the derivation
    holds them, None until then, so that a question asked too early stops instead of finding
    nothing drawn."""
    global ALPHA, WINDOW_FLAG, SCALE
    ALPHA, WINDOW_FLAG, SCALE = alpha, flag, scale


def offset(which: str) -> int:
    """The published offset of `alpha`, `flag` or `scale`, or a hard stop."""
    value = {'alpha': ALPHA, 'flag': WINDOW_FLAG, 'scale': SCALE}[which]
    if value is None:
        raise SystemExit(f'the {which} offset is not known yet: call derive.fields_for(pid) first, '
                         'which derives it or reads it back from the stored derivation')
    return value


PICTURE: int | None = None
BUTTON_FRAME: int | None = None
CHECKED: int | None = None
CHECK_BUTTON = 'CheckButton'
BUTTONS = ('PushButton', CHECK_BUTTON)      # the classes whose picture keeps its frame at `BUTTON_FRAME`


def use_switches(picture: int | None, button_frame: int | None, checked: int | None) -> None:
    """Publish where a button keeps the frame it draws and a check button whether it is checked, as
    the derivation holds them (`tools\\ck3\\switches.py`).

    None on a build they were not derived on, and then no widget says a state."""
    global PICTURE, BUTTON_FRAME, CHECKED
    PICTURE, BUTTON_FRAME, CHECKED = picture, button_frame, checked


def switches_for(addresses: Iterable[int], classes: dict[int, str | None]) -> tuple[dict[int, int], dict[int, int]]:
    """(check button -> 0 or 1, button -> the frame it draws now), the frame read behind the
    widget's pointer to its picture; both empty while the places are not known.

    A check button drew frame 1 unchecked and 2 checked, 524 of 524 (11 December 2026, Ghur
    played, 1.21.1.1)."""
    if PICTURE is None or BUTTON_FRAME is None or CHECKED is None:
        return {}, {}
    buttons = [a for a in addresses if classes.get(a) in BUTTONS]
    checked = channel.field_for((a for a in buttons if classes[a] == CHECK_BUTTON), CHECKED)
    pictures = channel.field_for(buttons, PICTURE, 8)
    frames = channel.field_for(set(pictures.values()), BUTTON_FRAME, 4)
    return checked, {a: frames[picture] for a, picture in pictures.items() if picture in frames}


SWITCHED_OFF = 0x02     # `enabled` false on this widget or an ancestor
HIDDEN = 0x08           # a `visible` condition that does not hold, on this widget
PASSES_CLICKS = 0x20    # `alwaystransparent`, or the class default for icons and layouts
CLIPS = 0x40            # cuts its children off at its frame: `scissor`, scroll, edit and zoom areas


def flags_for(addresses: Iterable[int]) -> dict[int, int]:
    """The state byte of many objects, a bit pattern of which only `HIDDEN` decides what is drawn.

    The bits were laid beside the gui files over all 294 named window objects on two states
    (3 October 2026, 1.20.0.3; `brief\\zichtbaarheid.md`)."""
    return channel.field_for(addresses, offset('flag'))


def alphas_for(addresses: Iterable[int]) -> dict[int, float]:
    """The alpha of many objects, the way `flags_for` reads the state byte, leaving out one that
    cannot be read."""
    return {address: struct.unpack('<f', value.to_bytes(4, 'little'))[0]
            for address, value in channel.field_for(addresses, offset('alpha'), 4).items()}


def shown(nodes: widgettree.Nodes, addresses: Iterable[int]) -> dict[int, int]:
    """Of `addresses`, the ones nothing hides, each with its own state byte: no `HIDDEN` on it or an
    ancestor, an unreadable byte counting as gone.

    The one place that says whether a window is drawn; alpha, clipping and the drawing area are
    separate questions."""
    chains: dict[int, list[int]] = {}
    for address in addresses:
        chain: list[int] = []
        node = address
        while node in nodes:
            chain.append(node)
            node = nodes[node][5]
        chains[address] = chain
    flags = flags_for({a for chain in chains.values() for a in chain})
    return {address: flags[address] for address, chain in chains.items()
            if all(a in flags and not flags[a] & HIDDEN for a in chain)}


def drawn_one(nodes: widgettree.Nodes, candidates: list[int], name: str) -> int:
    """Of several window objects carrying the same name, the one `shown` says is drawn, since
    `GUI.CreateWidget` builds a new object beside the parked one.

    Taken first, the parked `army_window` carried no text at all, and a round of 178 windows came
    from the wrong side (24 August 2026)."""
    if len(candidates) == 1:
        return candidates[0]
    drawn = list(shown(nodes, candidates))
    if len(drawn) == 1:
        return drawn[0]
    if not drawn:
        raise SystemExit(f'{name}: {len(candidates)} objects carry this name and none of them is drawn')
    raise SystemExit(f'{name}: {len(candidates)} objects carry this name and {len(drawn)} of them are drawn, so which one holds '
                     'the content cannot be decided here')


def shown_in_record(node: recorded.Harvested, by_address: dict[str, recorded.Harvested], hover: bool = False) -> bool:
    """`shown` and `is_visible` together for a widget as a record holds it: nothing up the chain
    hides it or sits at alpha zero, with `hover` but its own alpha, and an unreadable byte or alpha
    counts as not drawn.

    By alpha alone the click map kept 6794 hidden buttons of 12250 as covering what lay under them
    (21 October 2026, 1.20.1.2)."""
    walk: recorded.Harvested | None = node
    while walk is not None:
        state, alpha = walk['state'], walk['alpha']
        if state is None or state & HIDDEN or alpha is None or (alpha <= 0.0 and not (hover and walk is node)):
            return False
        walk = by_address.get(walk['parent'])
    return True


def is_visible(nodes: widgettree.Nodes, address: int, hover: bool = False) -> bool:
    """Is nothing up the parent chain at alpha zero, the widget's own alpha not counting with
    `hover`, and an ancestor that can no longer be read counting as gone?

    The months of a trade route's income chart sit at alpha zero until the mouse enters, and then
    show their tooltip (4 December 2026, 1.21.1)."""
    own = address
    while address in nodes:
        alpha = channel.read(address + offset('alpha'), 4)
        if alpha is None or (struct.unpack('<f', alpha)[0] == 0.0 and not (hover and address == own)):
            return False
        address = nodes[address][5]
    return True
