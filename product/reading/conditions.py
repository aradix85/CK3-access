"""What a condition of the gui files comes to in a window, by the widgets the game shows or hides
there under a condition of their own.
"""
from collections.abc import Mapping

from product.disk import guibuild
from product.engine import onscreen, recorded

LOGIC = ('And', 'Or', 'Not')


def _bare(text: str) -> str:
    """A condition without its brackets and its spaces, so that two places that write it alike compare."""
    return ''.join(text.split()).removeprefix('[').removesuffix(']')


def _split(inner: str) -> list[str]:
    """The arguments of a call, split at the commas outside parentheses and quotes."""
    parts: list[str] = []
    depth, quoted, start = 0, False, 0
    for at, char in enumerate(inner):
        if char == "'":
            quoted = not quoted
        elif not quoted and char == '(':
            depth += 1
        elif not quoted and char == ')':
            depth -= 1
        elif not quoted and depth == 0 and char == ',':
            parts.append(inner[start:at])
            start = at + 1
    parts.append(inner[start:])
    return parts


def holds(condition: str, witnessed: Mapping[str, bool | None]) -> bool | None:
    """Does this condition hold in the window, by what `witnessed` says of its parts joined with And,
    Or and Not; None where the window shows nothing to tell."""
    text = _bare(condition)
    if text in ('yes', 'no'):
        return text == 'yes'
    if text in witnessed:
        return witnessed[text]
    for word in LOGIC:
        if text.startswith(word + '(') and text.endswith(')'):
            parts = [holds(part, witnessed) for part in _split(text[len(word) + 1:-1])]
            if word == 'Not':
                return None if parts[0] is None else not parts[0]
            if word == 'And':
                return False if False in parts else None if None in parts else True
            return True if True in parts else None if None in parts else False
    return None


def witnessed(tree: list[recorded.Harvested], source_of: dict[int, guibuild.Node | None],
              by_address: dict[str, recorded.Harvested]) -> dict[str, bool | None]:
    """Each condition the window shows the value of: the `visible` of a widget under a drawn parent,
    held or not by its own state byte, where it calls nothing of a data context, which may differ
    from widget to widget; None where two such widgets disagree.

    The name plates of an event portrait stand under `IsGameSettingEnabled('show_event_name_plates')`,
    and the big portraits show their tooltip only without them (read in character_event.gui,
    14 December 2026)."""
    out: dict[str, bool | None] = {}
    for node in tree:
        source = source_of.get(id(node))
        parent = by_address.get(node['parent'])
        if source is None or node['state'] is None or parent is None or not onscreen.shown_in_record(parent, by_address):
            continue
        for key, value in source['attrs']:
            if key == 'visible' and value and '.' not in str(value):
                held = not node['state'] & onscreen.HIDDEN
                out[_bare(str(value))] = held if out.get(_bare(str(value)), held) == held else None
    return out
