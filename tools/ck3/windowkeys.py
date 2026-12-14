"""The keys inside a window as its gui files declare them, which of them only change the view,
and the report of what a round found they did.
"""
import collections
import json
import os
import pathlib
import re
import time
from collections.abc import Mapping
from typing import TypedDict

from product import paths
from product.derivation import offsets
from product.disk import guibuild, guimap
from product.engine import hotkeys
from product.model import records

WINDOW_KEYS = os.path.join(paths.REPORTS, 'window_keys.json')
# What a key inside a window does is what its widget's onclick calls, and some of those change the
# game rather than the view: Alt+C accepts an interaction, Alt+1 in the court window is a mass
# prisoner action, Alt+R in the army window splits an army. So this lists what may be pressed, and
# everything else is listed for a person to decide - an unknown call is never pressed by default.
# The top-level calls below were read from the onclicks of every binding in every window on
# 2 October 2026; each only switches a tab, a filter, a fold, a map mode, or opens or shuts a view.
# CloseAllTooltips came in on 22 October 2026: it shares Escape with shutting the window in fourteen
# windows, and `presses_for` leaves alone a key that any widget of the window acts on.
VIEW_ONLY = re.compile(r'^(?:(?:Get)?VariableSystem\.(?:Set|Clear|Toggle|SetOrToggle)|SetMapMode'
                       r'|OpenGameView|ToggleGameView|CharacterWindow\.SetTab|MyRealmWindow\.SetActiveTab'
                       r'|MyRealmWindow\.ResetMapMode|SetContestInfoTab|\w+Window\.SetTraditionCategory'
                       r'|LedgerListFilter\.SetCurrentFilter|PdxGuiFoldOut\.(?:Fold|Unfold)'
                       r'|InteractionEffectsDescription\.Show\w+|CouncilWindow\.Set\w*Council'
                       r'|TenetWindow\.Toggle|ReligionWindow\.Close|RiteWindow\.Close'
                       r'|InventoryView\.ClearSelectedSlot|BarbershopBackgroundCategory\.ToggleTextSearch'
                       r'|Activity\.OpenActivityView|TravelPlanner\.OpenTravelOptionSelectionWindow'
                       r'|PdxGuiTriggerAllAnimations|PlaySfxEvent|CloseGameView|OpenFromViewHistory'
                       r'|OpenGameViewData|ToggleGameViewData|PdxGuiTabs\.SetTab'
                       r'|\w+\.(?:Close|Hide|CloseAndDeselect|CloseSubwindows|NavigateBack)'
                       r'|\w+\.(?:Set\w*Tab|SetActiveTab|Open\w*Tab|SetShow\w+)'
                       r'|BattleSummaryWindow\.(?:OnShow\w+|RestoreSort)|CultureWindow\.HideReformationMode'
                       r'|CharacterLifestyleWindow\.OpenLifestyle|EpidemicsWindow\.ClearFocusedEpidemic'
                       r'|DiarchyWindow\.ToggleAvailableDiarchs|CloseAllTooltips)$')


class Binding(TypedDict):
    """One shortcut a widget declares, filed under the window it sits in (`window_bindings`)."""
    binding: str
    keys: str | None
    calls: list[str]
    view_only: bool


def window_bindings(only: set[str] | None = None) -> dict[str, list[Binding]]:
    """Window -> every shortcut its widgets declare, filed under the innermost window, with what
    pressing it calls and whether that only changes the view (`VIEW_ONLY`); disk only, and
    `only` for just those windows."""
    bound = hotkeys.shortcut_file()
    table, local, known, _root = guimap.tables()
    out: collections.defaultdict[str, list[Binding]] = collections.defaultdict(list)

    def walk(node: guibuild.Node, window: str, top: bool) -> None:
        if node['type'] == 'tooltipwidget':
            return
        names = [v for k, v in node['attrs'] if k == 'name' and v is not None]
        if names and names[0] in known and not top:
            window = names[0]
        clicks = [v for k, v in node['attrs'] if k == 'onclick' and v is not None]
        calls = [m.group(1) for m in (re.match(r'\s*\[\s*([A-Za-z_][\w.]*)', c) for c in clicks) if m]
        for key, value in node['attrs']:
            if key == 'shortcut' and value is not None:
                out[window].append({'binding': value, 'keys': bound.get(value), 'calls': calls,
                                    'view_only': bool(calls) and all(VIEW_ONLY.match(c) for c in calls)})
        for child in node['children']:
            walk(child, window, False)

    for window in sorted(only if only is not None else known):
        tree = guimap.window(window, table, local, known)
        walk(tree, window, True)
    return dict(out)


def window_keys_plan() -> None:
    """Prints what a key round inside the windows would press and what it leaves to a person,
    counted once per window, binding and calls."""
    found = window_bindings()
    pairs = {(window, r['binding'], r['keys'], tuple(r['calls']), r['view_only'])
             for window, rows in found.items() for r in rows}
    modified = [p for p in pairs if p[2] is None or re.search(r'alt|ctrl|shift', p[2], re.IGNORECASE)]
    print(f'{len(found)} windows, {len(pairs)} keys in them; view only {int(sum(p[4] for p in pairs))}, left to a person {int(sum(not p[4] for p in pairs))}; with a modifier or '
          f'computed {len(modified)}, of those view only {int(sum(p[4] for p in modified))}')
    left = collections.Counter((binding, keys or 'computed', ' '.join(calls) or 'no onclick')
                               for _, binding, keys, calls, view in pairs if not view)
    # Most windows first, and a tie in alphabetical order: the counts come out of a set, whose
    # order Python changes from run to run, so without it two runs print the same lines shuffled.
    for (binding, keys, calls), count in sorted(left.items(), key=lambda item: (-item[1], item[0])):
        print(f"  {int(count):3d} windows  {binding[:28]!s:<28} {keys!s:<12} {calls[:80]}")


# One key to press inside a window: its binding, its keys, and whether it toggles - a second press
# puts back what the first changed.
Key = tuple[str, str, bool]
# A tab and a sub-tab as the shortcut file names them: tab_2, ledger_tab_2; sub_tab_2, ledger_subtab_2.
SUB_TAB = re.compile(r'sub_?tab_\d+$')
TAB = re.compile(r'(?:^|_)tab_\d+$')


def binding_names(binding: str, bound: dict[str, str], numbers: int | None = None) -> list[str]:
    """The shortcut names one declared binding stands for: itself, or of a computed name its
    first `numbers` of the family and a quoted binding in it."""
    if not binding.startswith('['):
        return [binding]
    names: list[str] = []
    for piece in re.findall(r"'([A-Za-z_][A-Za-z0-9_]*)'", binding):
        if piece in bound:
            names.append(piece)
        else:
            family = sorted((int(n[len(piece):]), n) for n in bound
                            if n.startswith(piece) and n[len(piece):].isdigit())
            names += [n for _, n in family[:numbers]]
    return names


def presses_for(rows: list[Binding], bound: dict[str, str]) -> list[Key]:
    """(binding, keys, toggles) to press in one window: every view-only row once, the first three
    of a computed family, and never a key any widget of the window acts on.

    Alt+1 to Alt+3 are sub-tabs and also choose an event option, and Enter in the title window
    hires mercenaries (22 October 2026)."""
    numbers: int = 3
    acting = {bound[name].lower() for row in rows if row['calls'] and not row['view_only']
              for name in binding_names(row['binding'], bound) if name in bound}
    out: list[Key] = []
    for row in rows:
        if not row['view_only']:
            continue
        toggles = any('Toggle' in call for call in row['calls'])
        for name in binding_names(row['binding'], bound, numbers):
            keys = bound.get(name)
            if (keys and keys.lower() not in acting and not keys.lower().startswith('mb')
                    and all(k[1].lower() != keys.lower() for k in out)):
                out.append((name, keys, toggles))
    return out


def shutting_last(presses: list[Key]) -> list[Key]:
    """The keys with those that shut the window by their name, a confirmation and Escape, at the end."""
    return sorted(presses, key=lambda one: (one[0] == 'close_window', one[0].startswith('confirm')))


def steps_for(presses: list[Key]) -> list[tuple[Key, str | None]]:
    """The presses of one window in the order a round makes them, each with the tab it goes in on,
    every sub-tab again after each tab, and the first tab once more at the end.

    After a round ended on the second tab of the dynastic cycle, the routes to its eras found no
    button (9 November 2026, Zhuye Chixin)."""
    sub_tabs = [p for p in presses if SUB_TAB.search(p[0])]
    tabs = [p for p in presses if TAB.search(p[0]) and p not in sub_tabs]
    steps: list[tuple[Key, str | None]] = []
    for one in presses:
        if one in sub_tabs:
            continue
        steps.append((one, None))
        steps += [(sub, one[0]) for sub in sub_tabs if one in tabs]
    if not tabs:
        return steps + [(sub, None) for sub in sub_tabs]
    first = min(tabs, key=lambda one: int(one[0].rsplit('_', 1)[1]))
    last = max(at for at, (one, on_tab) in enumerate(steps) if one in tabs or on_tab is not None)
    if (steps[last][1] or steps[last][0][0]) != first[0]:
        steps.insert(last + 1, (first, None))
    return steps


def keys_moved(kept: Mapping[str, Mapping[str, list[list[str]]]], found: Mapping[str, list[Binding]],
               bound: dict[str, str]) -> dict[str, tuple[list[str], list[str]]]:
    """Window -> (keys its round pressed that the files no longer give it, keys they give it that
    no round pressed), where the two differ; disk only, naming after a patch the windows whose
    key round must run again."""
    moved = {}
    for window, entry in kept.items():
        then = {keys.lower() for _, keys, _ in entry['keys']} - {'mb4'}
        now = {keys.lower() for _, keys, _ in presses_for(found.get(window, []), bound)}
        if now and then != now:
            moved[window] = (sorted(then - now), sorted(now - then))
    return moved


def store_window_keys(pid: int, found: dict[str, str | list[tuple[str, str, str]]]) -> None:
    """Adds a round of keys inside windows to the window keys report, per window with the
    state it was measured on; a window that did not open keeps what an earlier round found."""
    _, player = records.player(pid)
    stand = {'measured': time.strftime('%Y-%m-%d %H:%M'), 'exe': offsets.build_key(), 'player': player}
    report = json.loads(pathlib.Path(WINDOW_KEYS).read_text(encoding='utf-8')) if os.path.exists(WINDOW_KEYS) else {}
    declared = guimap.windows()
    report = {window: entry for window, entry in report.items() if window in declared}
    for window, keys in found.items():
        if isinstance(keys, str):
            continue
        report[window] = {**stand, 'keys': keys}
    pathlib.Path(WINDOW_KEYS).write_text(json.dumps(report, ensure_ascii=False, indent=1, sort_keys=True),
                                         encoding='utf-8')
    print(f'written: {WINDOW_KEYS}, {len(found)} windows from this round')
