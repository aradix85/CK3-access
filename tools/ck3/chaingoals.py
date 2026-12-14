"""What brings a window up from inside another, read off the gui files: its goal, and the calls
and toggles that reach it.
"""
import re
from typing import NamedTuple, TypedDict

from product.disk import guibuild, guimap


class Goal(NamedTuple):
    """What has to happen before a window is drawn: a view opens, a variable is set (`value` None when
    it only has to exist), a state a toggle declares as its `down` comes on in the data `context` of
    the window, or by hand a `call` or a `right` click on a piece of an onclick."""
    kind: str
    name: str
    value: str | None = None
    context: str | None = None


class ChainRoute(TypedDict):
    """A window, or a view without a window name, that pressing inside another window brings up."""
    target: str | None
    sources: list[str]
    goal: Goal
    view: str | None


CONDITION = re.compile(r"(?:Get)?VariableSystem\.(HasValue|Exists)\(\s*'([^']+)'(?:\s*,\s*'([^']*)')?")
SETS = re.compile(r"(?:Get)?VariableSystem\.(Set|Toggle|Clear)\(\s*'([^']+)'(?:\s*,\s*'([^']*)')?")
VIEW_CALL = re.compile(r"(?:Open|Toggle)GameView(?:Data)?\s*\(\s*'([^']+)'")
# A state that is one question to one object, `[TenetWindow.IsVisible]`, and a call that opens
# something on an object, `TenetWindow.Toggle`; both spelt out in words, `IsFilterPresetsShown`.
QUESTION = re.compile(r'^\[(\w+)\.Is(\w*)\]$')
OPENING = re.compile(r'(\w+)\.(?:Toggle|Open|Show)(\w*)')
WORD = re.compile(r'[A-Z][a-z]*')
STATE_WORDS = {'Shown', 'Visible', 'Open'}
# Words a window's name or a call carries that name nothing (`names_window`).
NAMES_NOTHING = frozenset({'window', 'view', 'popup', 'list', 'subview', 'subwindow', 'sub', 'select',
                           'selection', 'for', 'get', 'access', 'item', 'gui'})


def goal_of(target: str, tables: guimap.Tables) -> Goal:
    """What has to happen before `target` is drawn, read from its last `visible` line: a variable, a
    state a button toggles in the target's data context, or else a view that opens."""
    attributes = guimap.window_attributes(target, tables)
    visible = [value for key, value in attributes if key == 'visible' and value]
    if not visible:
        return Goal('view', target)
    # A variable under a Not is one the window waits to see cleared: the court scene editor shows
    # while `royal_court_screenshot_window` does not exist, and setting it would hide the editor.
    condition = bare(visible[-1])
    found = next((m for m in CONDITION.finditer(condition)
                  if not condition[:m.start()].endswith('Not(')), None)
    if found:
        return Goal('variable', found.group(2), found.group(3) or None)
    context = [value for key, value in attributes if key == 'datacontext' and value]
    return Goal('state', condition, target, bare(context[-1]) if context else None)


def bare(expression: str) -> str:
    """An expression without its whitespace, so that two spellings of one condition compare equal."""
    return re.sub(r'\s+', '', expression)


def down_states(down: str) -> set[str]:
    """The states a button's `down` declares: the condition itself, and each term of an `Or`.

    The diplomacy button of the character window is down on either of two terms and toggles the
    first (7 November 2026)."""
    whole = bare(down)
    found = re.fullmatch(r'\[Or\((.*)\)\]', whole)
    if not found:
        return {whole}
    terms: list[str] = []
    depth = start = 0
    for at, letter in enumerate(found.group(1)):
        depth += {'(': 1, ')': -1}.get(letter, 0)
        if letter == ',' and depth == 0:
            terms.append(found.group(1)[start:at])
            start = at + 1
    terms.append(found.group(1)[start:])
    return {whole} | {f'[{term}]' for term in terms}


def toggles(node: guibuild.Node, goal: Goal, context: tuple[str, ...]) -> bool:
    """Is this widget the button whose `down` is the state the goal waits on, inside the data context
    of the target, `context` being its own and inherited contexts?"""
    down = guibuild.attribute(node, 'down')
    return (goal.kind == 'state' and down is not None and goal.name in down_states(down)
            and (goal.context is None or goal.context in {bare(c) for c in context}))


def reaches(value: str, goal: Goal) -> bool:
    """Does this onclick reach the goal: a call by hand, a call that opens on the state's object, a
    view call for a view or a state, or setting, not clearing, the variable to the value wanted?

    Beside the button that sets `dynasty_view_expand` to `houses` sits a twin setting it to `none`,
    told apart only by the value."""
    if goal.kind == 'call':
        return goal.name in value
    if goal.kind == 'state' and opens_state(value, goal.name):
        return True
    if goal.kind in ('view', 'state'):
        found = VIEW_CALL.search(value)
        return bool(found and found.group(1) == (goal.name if goal.kind == 'view' else goal.value))
    for how, name, held in SETS.findall(value):
        if name != goal[1] or how == 'Clear':
            continue
        if goal[2] is None and how in ('Set', 'Toggle'):
            return True
        if goal[2] is not None and how == 'Set' and held == goal[2]:
            return True
    return False


def opens_state(call: str, state: str) -> bool:
    """Does `call` open what `state` asks about: the same object, a verb that opens, and a word after
    it shared with the question unless one side has none?"""
    question = QUESTION.match(state)
    if not question:
        return False
    asked = set(WORD.findall(question.group(2))) - STATE_WORDS
    for target, rest in OPENING.findall(call):
        said = set(WORD.findall(rest))
        if target == question.group(1) and (not asked or not said or asked & said):
            return True
    return False


def _stem(word: str) -> str:
    word = word.lower()
    if word.endswith('ies'):
        return word[:-3] + 'y'
    return word[:-1] if word.endswith('s') and len(word) > 3 else word


def _same_word(one: str, other: str) -> bool:
    """`divergence` names `diverge` and `planner` names `plan`: one begins with the other."""
    return one == other or (min(len(one), len(other)) >= 4 and (one.startswith(other) or other.startswith(one)))


def names_window(call: str, window: str) -> str | None:
    """The piece of `call` that opens on an object and names `window` by its words, every word of
    the window said by the call or its object, or None.

    Of the 31 pairs of an opening call and its window in the hand routes of the harvest, 21
    were found and 10 not (4 December 2026)."""
    wanted = {_stem(word) for word in window.split('_')} - NAMES_NOTHING
    for found in OPENING.finditer(call):
        about, said = ({_stem(word) for word in re.findall(r'[A-Z][a-z]*|[a-z]+', part)} - NAMES_NOTHING
                       for part in found.groups())
        if (wanted and all(any(_same_word(word, other) for other in said | about) for word in wanted)
                and (not said or any(_same_word(word, other) for word in wanted for other in said))):
            return found.group(0)
    return None


def fires_for(source: guibuild.Node | None, goal: Goal,
              context: tuple[str, ...]) -> tuple[list[str], list[str]]:
    """Every call this block fires, split into those that reach `goal` and the rest, a click and a
    shortcut firing every onclick of a block in order; `context` is the block's data contexts.

    A click on Go to Capital moved the camera and folded its menu, both of its calls
    (21 October 2026)."""
    if source is None:
        return [], []
    wanted: list[str] = []
    others: list[str] = []
    toggle = toggles(source, goal, context)
    for key, value in source['attrs']:
        if key not in ('onclick', 'onrightclick') or not value:
            continue
        right = goal.kind == 'right' and key == 'onrightclick' and goal.name in value
        left = goal.kind != 'right' and key == 'onclick' and (toggle or reaches(value, goal))
        if right or left:
            wanted.append(value)
        else:
            others.append(f'{key}: {value}')
    return wanted, others


def unhiding(source: str, goal: Goal, tables: guimap.Tables) -> list[Goal]:
    """The states that show a hidden trigger: every `visible` condition above a block of `source` that
    reaches `goal`, nearest first, that a button of the window declares as its `down`."""
    table, local, known, _root = tables
    downs: set[str] = set()
    above: list[str] = []
    stack: list[tuple[guibuild.Node, tuple[str, ...], tuple[str, ...]]] = [
        (guimap.window(source, table, local, known), (), ())]
    while stack:
        node, context, conditions = stack.pop()
        context += guibuild.contexts(node)
        visible = guibuild.attribute(node, 'visible')
        conditions += (bare(visible),) if visible else ()
        down = guibuild.attribute(node, 'down')
        if down and any(key == 'onclick' and value for key, value in node['attrs']):
            downs |= down_states(down)
        if fires_for(node, goal, context)[0]:
            above += [c for c in reversed(conditions) if c not in above]
        stack.extend((child, context, conditions) for child in node['children'])
    return [Goal('state', condition) for condition in above if condition in downs]


def chain_routes(start: set[str], tables: guimap.Tables) -> list[ChainRoute]:
    """Which windows can be reached by acting inside a window a player can already open, disk
    only: per target or unnamed view every source whose onclicks reach its goal, a state only
    for a target nested in the source, and else a call that names the window by its words."""
    table, local, known, _root = tables
    goals = {w: goal_of(w, tables) for w in known}
    found: dict[str, ChainRoute] = {}
    calls: list[tuple[str, str]] = []
    for source in sorted(start):
        tree = guimap.window(source, table, local, known)
        nodes: list[tuple[guibuild.Node, tuple[str, ...]]] = []
        stack: list[tuple[guibuild.Node, tuple[str, ...]]] = [(tree, ())]
        while stack:
            node, context = stack.pop()
            context = context + guibuild.contexts(node)
            stack.extend((child, context) for child in node['children'])
            nodes.append((node, context))
        inside = {guibuild.attribute(node, 'name') for node, _ in nodes} & known.keys()
        here = {target: goal for target, goal in goals.items() if goal.kind != 'state' or target in inside}
        for node, context in nodes:
            for key, value in node['attrs']:
                if key != 'onclick' or not value:
                    continue
                _offer(found, source, node, context, value, here, start, known)
                calls.append((source, value))
    # The last resort, for a window nothing above reaches: a call that names it by its words.
    for target in sorted(set(known) - set(start) - set(found)):
        for source, value in calls:
            piece = names_window(value, target)
            if piece:
                row = found.setdefault(target, {'target': target, 'sources': [], 'goal': Goal('call', piece), 'view': None})
                if source not in row['sources'] and row['goal'].name == piece:
                    row['sources'].append(source)
    return sorted(found.values(), key=lambda row: (row['view'] or '', row['target'] or ''))


def _offer(found: dict[str, ChainRoute], source: str, node: guibuild.Node, context: tuple[str, ...],
           call: str, goals: dict[str, Goal], start: set[str], known: guimap.Known) -> None:
    """Every target and every unnamed view this one call of `node` brings up from `source`."""
    for target, goal in goals.items():
        if target not in start and (toggles(node, goal, context) or reaches(call, goal)):
            row = found.setdefault(target, {'target': target, 'sources': [], 'goal': goal,
                                            'view': None})
            if source not in row['sources']:
                row['sources'].append(source)
    for view in VIEW_CALL.findall(call):
        if view not in known:
            row = found.setdefault(view, {'target': None, 'sources': [],
                                          'goal': Goal('view', view), 'view': view})
            if source not in row['sources']:
                row['sources'].append(source)
