"""A widget expanded as the engine builds it, inherited defaults, mixed-in templates and filled
slots, and what a built widget carries.
"""
from typing import NotRequired, TypedDict

from product.disk import guifiles, guiparse


class Node(TypedDict):
    """A widget expanded: its attributes as (key, value), its children built the same way, and on
    the empty node of a widget met again inside itself `repeats` (`build`)."""
    type: str | None
    attrs: list[tuple[str | None, str | None]]
    children: 'list[Node]'
    repeats: 'NotRequired[Node]'


# An entry with the file it is written in, which is where a local name in it is looked up.
Scoped = tuple[guiparse.Entry, str]
# Slot -> the `blockoverride` that fills it.
Overrides = dict[str | None, Scoped]
# An entry with its file and the slots in force for it and for what is built under it.
Filled = tuple[guiparse.Entry, str, Overrides]
MAX_DEPTH = 60


class Templates:
    """The template tables, a local name looked up in the file of the entry that uses it.

    `era_innov_blockers` is local to cooltip.gui and used by tooltips that three windows in other
    files pull in (21 October 2026)."""

    def __init__(self, table: guifiles.Table, local: guifiles.LocalTable) -> None:
        self.table, self.local = table, local

    def look_up(self, name: str, scope: str) -> guifiles.Definition | None:
        return self.local.get((scope, name)) or self.table.get(name)

    def inherited(self, name: str | None, scope: str) -> list[Scoped]:
        """The bodies of the inheritance chain, the base first, each entry with its own file, ending at a
        type whose parent is itself."""
        bodies: list[list[Scoped]] = []
        while name:
            found = self.look_up(name, scope)
            if found is None:
                break
            bodies.append([(entry, found['file']) for entry in _using_first(found['body'])])
            if found['parent'] == name:
                break
            if len(bodies) > MAX_DEPTH:
                raise guiparse.GuiError(f'{scope}: the inheritance of {name!r} goes round')
            name, scope = found['parent'], found['file']
        return [scoped for body in reversed(bodies) for scoped in body]


def _using_first(body: list[guiparse.Entry]) -> list[guiparse.Entry]:
    """The entries of one body with its `using` lines in front and the rest in file order, per body
    and not across bodies.

    The herd leaderboard writes a label before its `using`, and the game builds the template's
    icon, number and icon before the label in all eight rows (11 December 2026)."""
    return [entry for entry in body if entry['key'] == 'using'] + [entry for entry in body if entry['key'] != 'using']


def _inline_using(nodes: list[Scoped], templates: Templates, depth: int = 0) -> list[Scoped]:
    """`using = X` drops the body of template X in at that spot, only its own body and not its
    ancestors', each entry keeping its file."""
    out: list[Scoped] = []
    for entry, scope in nodes:
        name = entry['value']
        if entry['key'] != 'using' or not name:
            out.append((entry, scope))
            continue
        found = templates.look_up(name, scope)
        if found is None:
            raise guiparse.GuiError(f'{scope}: using = {name}, and no template has that name')
        if depth >= MAX_DEPTH:
            raise guiparse.GuiError(f'{scope}: using = {name} nests deeper than {MAX_DEPTH}')
        out += _inline_using([(inner, found['file']) for inner in _using_first(found['body'])], templates,
                             depth + 1)
    return out


def _fill_blocks(nodes: list[Scoped], overrides: Overrides, templates: Templates,
                 seen: frozenset[str | None] = frozenset()) -> list[Filled]:
    """Named slots take the content written for them or their own default, each entry with the slots
    in force for it, a `blockoverride` inside the content of a slot in force for that content
    alone, and a slot met again inside itself left out.

    A slot that declares itself again ran 39 of 196 windows out of stack before this."""
    out: list[Filled] = []
    for entry, scope in nodes:
        if entry['key'] == 'blockoverride':
            continue
        if entry['key'] != 'block':
            out.append((entry, scope, overrides))
            continue
        if entry['arg'] in seen:
            continue
        source, where = overrides.get(entry['arg'], (entry, scope))
        content = _inline_using([(inner, where) for inner in _using_first(source['body'] or [])], templates)
        brought: Overrides = {inner['arg']: (inner, at) for inner, at in content
                              if inner['key'] == 'blockoverride'}
        out += _fill_blocks(content, {**overrides, **brought} if brought else overrides, templates,
                            seen | {entry['arg']})
    return out


def flattened(key: str | None, body: list[guiparse.Entry], scope: str, templates: Templates,
               overrides: Overrides | None) -> list[Filled]:
    """The entries of one widget after inheritance, `using` and slots, each with the slots in
    force for it: the ones from above, then the ones this widget writes itself."""
    nodes = _inline_using(templates.inherited(key, scope) + [(entry, scope) for entry in _using_first(body)],
                          templates)
    effective: Overrides = dict(overrides or {})
    for entry, where in nodes:
        if entry['key'] == 'blockoverride':
            effective[entry['arg']] = (entry, where)
    return _fill_blocks(nodes, effective, templates)


def build(key: str | None, body: list[guiparse.Entry], scope: str, templates: Templates,
          overrides: Overrides | None = None, depth: int = 0, in_tooltip: bool = False,
          above: tuple[tuple[guiparse.Entry, Overrides], ...] = (), built: tuple[Node, ...] = ()) -> Node:
    """One widget fully expanded, every block a node, a tooltip inside a tooltip left out, and a widget
    met again inside itself with the same slots an empty node naming the one it repeats (`repeats`).

    Expanding a tooltip inside a tooltip turned one window into three and a half million nodes."""
    if depth >= MAX_DEPTH:
        raise guiparse.GuiError(f'{scope}: {key} lies deeper than {MAX_DEPTH} widgets')
    node: Node = {'type': key, 'attrs': [], 'children': []}
    # `above` ends at the entry this node was built from and `built` at the node, so the two run
    # in step from the end; `built` starts one earlier, at the window, which no entry stands for.
    built += (node,)
    for entry, where, effective in flattened(key, body, scope, templates, overrides):
        if entry['body'] is None:
            node['attrs'].append((entry['key'], entry['value']))
        elif entry['key'] == 'tooltipwidget' and in_tooltip:
            continue
        else:
            again = [earlier for (met, slots), earlier in zip(reversed(above), reversed(built), strict=False)
                     if entry is met and _same(slots, effective)]
            node['children'].append(
                {'type': entry['key'], 'attrs': [], 'children': [], 'repeats': again[0]} if again
                else build(entry['key'], entry['body'], where, templates, effective, depth + 1,
                           in_tooltip or entry['key'] == 'tooltipwidget',
                           above + ((entry, effective),), built))
    _caption(node)
    return node


def _caption(node: Node) -> None:
    """Give the widgets of a button's `buttonText` block the button's own text, which the game
    shows there, in front of what the block writes itself."""
    text = [(name, value) for name, value in node['attrs'] if name in ('text', 'raw_text') and value]
    for block in node['children']:
        if text and block['type'] == BUTTON_TEXT:
            for widget in block['children']:
                widget['attrs'][:0] = text


BUTTON_TEXT = 'buttonText'      # the block that holds the widget a button shows its text in


def _same(one: Overrides, other: Overrides) -> bool:
    """Do these slots take their content from the same `blockoverride` entries?"""
    return one.keys() == other.keys() and all(one[slot][0] is other[slot][0] for slot in one)


def attribute(node: Node, key: str) -> str | None:
    """The value of the last attribute with this key, since an instance overrides what its type wrote
    first, or None.

    Reading the first cost 100 names their source over 218 harvested windows (22 October 2026)."""
    found = None
    for name, value in node['attrs']:
        if name == key:
            found = value
    return found


def contexts(node: Node) -> tuple[str, ...]:
    """Every data context this widget sets, in file order, each giving its children one more object.

    With only the last, the filter button of the marriage window did not match the context of
    `filter_window` (24 October 2026, Ghur played)."""
    return tuple(value for name, value in node['attrs'] if name == 'datacontext' and value)


def written(node: Node) -> str | None:
    """What the file puts in this widget as its text, `text` or `raw_text`, whichever is written last.

    A `raw_text` after a type's `text` was what the screen showed in 20 of 20 harvested texts
    (10 December 2026)."""
    found = None
    for name, value in node['attrs']:
        if name in ('text', 'raw_text') and value:
            found = value
    return found
