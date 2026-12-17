"""The product is the lean route: the reader loads every module of `product\\` and nothing else, and the product imports nothing but itself, the standard library, and numpy and PIL for the map and the fonts.

Every import statement counts, also one inside a function: until 11 December 2026 the reader
imported the harvest, the recogniser and the window map inside the function that reads a live window.
"""
import ast
import pathlib
import sys

PROJECT = pathlib.Path(__file__).resolve().parent.parent
READER = 'product.reader.__main__'      # what python -m product.reader runs
# The packages of the product from the bottom up: a module uses its own package, the packages below it,
# and the module beside them, `paths`.
LAYERS = ['disk', 'voice', 'engine', 'derivation', 'model', 'map', 'reading', 'reader']
# What the product may name from outside itself and the standard library: the province map, read by
# `mapdata`, and the width of a letter, by `fonts`, until the C++ version reads them without.
INSTALLED = {'numpy', 'PIL'}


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
    """(the modules of the package that `start` can load, what it names from outside the package)."""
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


def product_modules(root: pathlib.Path) -> set[str]:
    """Every module in the product folder and its packages, the package files aside."""
    return {'.'.join(path.relative_to(root).with_suffix('').parts) for path in (root / 'product').rglob('*.py')
            if path.stem != '__init__'}


def layer(module: str) -> int:
    """Where a module of the product stands in `LAYERS`, -1 for one beside the packages."""
    parts = module.split('.')
    return LAYERS.index(parts[1]) if len(parts) == 3 else -1


def test_an_import_inside_a_function_counts(tmp_path: pathlib.Path) -> None:
    (tmp_path / 'pack').mkdir()
    (tmp_path / 'pack' / 'first.py').write_text('import os\n\n\ndef late() -> None:\n    from pack import second\n',
                                                encoding='utf-8')
    (tmp_path / 'pack' / 'second.py').write_text('from pack.third import NAME\n', encoding='utf-8')
    (tmp_path / 'pack' / 'third.py').write_text('import numpy\nNAME = 1\n', encoding='utf-8')
    assert route(tmp_path, 'pack.first') == ({'pack.first', 'pack.second', 'pack.third'}, {'os', 'numpy'})


def test_the_reader_loads_the_product_and_nothing_else() -> None:
    own, _ = route(PROJECT, READER)
    assert own == product_modules(PROJECT)


def test_every_package_of_the_product_has_its_layer() -> None:
    packages = {path.parent.name for path in (PROJECT / 'product').glob('*/__init__.py')}
    assert packages == set(LAYERS)


def test_a_package_uses_only_itself_and_the_packages_below() -> None:
    upward = [f'{module} uses {name}' for module in sorted(product_modules(PROJECT))
              for name in sorted(imported(PROJECT, module)) if name.startswith('product.') and layer(name) > layer(module)]
    assert upward == []


def test_the_product_imports_no_measuring_tool() -> None:
    _, outside = route(PROJECT, READER)
    assert 'tools' not in outside


def test_only_the_reader_runs_by_hand_in_the_product() -> None:
    """A main run by hand is a measuring tool and stands in `tools\\`; the reader is the one a player
    starts."""
    mains = sorted(module for module in product_modules(PROJECT)
                   if any(isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'"
                          for node in ast.parse(_file(PROJECT, module).read_text(encoding='utf-8')).body))
    assert mains == [READER]


def test_the_product_needs_nothing_installed_but_what_reads_the_map() -> None:
    _, outside = route(PROJECT, READER)
    assert outside <= sys.stdlib_module_names | INSTALLED
