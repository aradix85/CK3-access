"""The reader loads no measuring tool: what it can import is the lean route, and the lean route
is what goes into the DLL.

Until 11 December 2026 the reader imported the click round inside the function that reads a live
window, and with it the harvest, the recogniser, the window map and the character model. So every
import statement counts here, also one inside a function, and the route is the whole chain of
them from `reader.py` down.
"""
import ast
import pathlib
import sys

PROJECT = pathlib.Path(__file__).resolve().parent.parent
READER = 'tools.ck3.reader'
# What the reader may load. A module that joins this list joins what is rebuilt in C++.
LEAN = {'tools.gamewindow', 'tools.paths', 'tools.nvda.speech',
        'tools.ck3.channel', 'tools.ck3.click', 'tools.ck3.concepts', 'tools.ck3.database', 'tools.ck3.derive',
        'tools.ck3.guimap',
        'tools.ck3.hud', 'tools.ck3.hotkeys', 'tools.ck3.livewindow', 'tools.ck3.memory', 'tools.ck3.notices',
        'tools.ck3.onscreen', 'tools.ck3.pairing',
        'tools.ck3.reader', 'tools.ck3.reading', 'tools.ck3.screens', 'tools.ck3.tooltip', 'tools.ck3.vtablemap',
        'tools.ck3.widgettree'}


def _file(root: pathlib.Path, module: str) -> pathlib.Path:
    return root / (module.replace('.', '/') + '.py')


def imported(root: pathlib.Path, module: str) -> set[str]:
    """Every module one file names in an import statement, wherever in the file it stands."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(_file(root, module).read_text(encoding='utf-8'))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                inner = f'{node.module}.{alias.name}'
                found.add(inner if _file(root, inner).exists() else node.module)
    return found


def route(root: pathlib.Path, start: str) -> tuple[set[str], set[str]]:
    """(the modules of the project that `start` can load, what it names from outside the project)."""
    package = start.split('.')[0]
    own: set[str] = set()
    outside: set[str] = set()
    todo = [start]
    while todo:
        module = todo.pop()
        if module in own:
            continue
        own.add(module)
        for name in imported(root, module):
            if name.split('.')[0] != package:
                outside.add(name.split('.')[0])
            elif _file(root, name).exists():
                todo.append(name)
    return own, outside


def test_an_import_inside_a_function_counts(tmp_path: pathlib.Path) -> None:
    (tmp_path / 'pack').mkdir()
    (tmp_path / 'pack' / 'first.py').write_text('import os\n\n\ndef late() -> None:\n    from pack import second\n',
                                                encoding='utf-8')
    (tmp_path / 'pack' / 'second.py').write_text('from pack.third import NAME\n', encoding='utf-8')
    (tmp_path / 'pack' / 'third.py').write_text('import numpy\nNAME = 1\n', encoding='utf-8')
    assert route(tmp_path, 'pack.first') == ({'pack.first', 'pack.second', 'pack.third'}, {'os', 'numpy'})


def test_the_reader_loads_the_lean_route_and_nothing_else() -> None:
    own, _ = route(PROJECT, READER)
    assert own == LEAN


def test_the_lean_route_needs_nothing_installed() -> None:
    _, outside = route(PROJECT, READER)
    assert outside <= sys.stdlib_module_names
