r"""Says which data functions and widget names the screen files point at that the gui files no
longer have, before a player hears a screen go quiet after a patch.

Usage:  python -m tools.ck3.screencheck

It reads `screens\` and the gui files, without the game, and stops with 1 when one is gone.
"""
import glob
import os
import sys

from product.disk import gamewords, guibuild, guimap, screens


def window_contents(node: guibuild.Node, text: list[str], names: set[str]) -> None:
    """Every attribute value below this node, a localisation key with its sentence, whose data
    functions fill the widget, and every widget name."""
    for key, value in node['attrs']:
        if value is None:
            continue
        text += [value, gamewords.localization().get(value, '')]
        if key == 'name':
            names.add(value)
    for child in node['children']:
        window_contents(child, text, names)


def check(folder: str = screens.SCREENS) -> int:
    """Every screen file against the gui files as they are on disk right now."""
    table, local, known, _root = guimap.tables()

    gone = 0
    for path in sorted(glob.glob(os.path.join(folder, '*.screen'))):
        name = os.path.basename(path)
        windows, functions, widgets = screens.references(screens.read(path))

        missing: list[str] = []
        text: list[str] = []
        present: set[str] = set()
        for window in windows:
            if window not in known:
                missing.append('the window ' + window)
                continue
            tree = guimap.window(window, table, local, known)
            window_contents(tree, text, present)
        blob = '\n'.join(text)

        missing += sorted(one for one in functions if one not in blob)
        missing += sorted('the widget ' + one for one in widgets if one not in present)
        for one in missing:
            print(f'{name} points at {one}, and the gui files no longer have it.')
        gone += len(missing)

        print(f'{name}: {len(windows)} windows, {len(functions)} data functions and {len(widgets)} widget names, {len(missing)} of them gone.')
    return gone


def main() -> None:
    gone = check()
    if gone:
        print(f'{int(gone)} references are gone. Those screens read the wrong thing, or nothing.')
    else:
        print('Every screen file still fits the gui files on disk.')
    sys.exit(1 if gone else 0)


if __name__ == '__main__':
    main()
