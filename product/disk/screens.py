"""The screen files: what the product says about a screen, and in which order.

A screen file holds exceptions, never a description of a whole screen: what to read first, what
to keep quiet about, how a repeated row reads. Whatever it does not name is read in the order the
gui files give. A file that falls behind a patch therefore costs detail and never the screen
itself, which is the difference with a mod that replaces the window outright.

It is written in the game's own format and read with the game's own reader, so a tester who mods
already knows it and there is no second parser to keep working. Which references a patch took
away says `tools\\ck3\\screencheck.py`.
"""
import os
import re

from product import paths
from product.disk import guiparse

SCREENS = os.path.join(paths.PROJECT, 'screens')

# A data function as the gui files write it: `EventOption.GetText`, `Character.GetName`.
FUNCTION = re.compile(r'\b([A-Z][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*)')


def read(path: str) -> list[guiparse.Entry]:
    """One screen file, parsed."""
    with open(path, encoding='utf-8') as handle:
        return guiparse.parse(handle.read())


def references(nodes: list[guiparse.Entry]) -> tuple[list[str], set[str], set[str]]:
    """What a screen file points at: its windows, its data functions, its widget names."""
    windows: list[str] = []
    functions: set[str] = set()
    names: set[str] = set()
    for entry in guiparse.walk(nodes):
        value = entry['value']
        if value is None:
            continue
        if entry['key'] == 'window':
            windows.append(value)
        elif entry['key'] == 'read' and not FUNCTION.search(value):
            names.add(value)            # a widget named by its name rather than by what fills it
        functions.update(FUNCTION.findall(value))
    return windows, functions, names


