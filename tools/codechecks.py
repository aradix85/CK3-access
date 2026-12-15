"""The checks of the code: which files are code and which the repository holds, what loading a
script does, and the two counters of her rules for code.
"""
import ast
import fnmatch
import glob
import os
import pathlib
import re

from product import paths
from tools import measures

_ignore_lines: list[str] | None = None


def ignored(relative: str) -> bool:
    """Does `.gitignore` exclude this path, as `git init` asks it, the file read once?"""
    global _ignore_lines
    if _ignore_lines is None:
        _ignore_lines = []
        with open(os.path.join(paths.PROJECT, '.gitignore'), encoding='utf-8') as file:
            for line in file:
                line = line.split('#')[0].strip().rstrip('/')
                if line:
                    _ignore_lines.append(line)
    parts = relative.replace('\\', '/').split('/')
    branches = ['/'.join(parts[:i + 1]) for i in range(len(parts))]
    return any(fnmatch.fnmatch(branch, line) for line in _ignore_lines for branch in branches)


def repo_files() -> int:
    """Counts what a `git init` would take into the repo: everything .gitignore does not exclude."""
    count = 0
    for map_, _, files in os.walk(paths.PROJECT):
        if '.git' in map_.split(os.sep):
            continue
        for name in files:
            if not ignored(os.path.relpath(os.path.join(map_, name), paths.PROJECT)):
                count += 1
    return count


LONGEST = 400           # lines in one file of code: one group of functions (README, how the code is written)
# Where a sentence ends inside a paragraph: a full stop, question or exclamation mark, then space and
# what starts a sentence.
SENTENCE_END = re.compile(r'[.!?]["\')`*]*\s+[A-Z`"(\'*]')


def code_files() -> list[str]:
    """Every file of code the repository holds: the Python of the product, the tools and the tests, and the C++ of the DLL."""
    found = scripts() + sorted(glob.glob(os.path.join(paths.PROJECT, 'dll', '*.cpp')) + glob.glob(os.path.join(paths.PROJECT, 'dll', '*.h')))
    return [path for path in found if not ignored(os.path.relpath(path, paths.PROJECT))]


def long_files() -> int:
    """How many files of code are longer than `LONGEST` lines."""
    return sum(1 for path in code_files() if measures.lines_of(path) > LONGEST)


def long_docstrings() -> int:
    """How many docstrings of the Python code have a first paragraph of more than one sentence."""
    count = 0
    for path in code_files():
        if path.endswith('.py'):
            for node in ast.walk(ast.parse(pathlib.Path(path).read_text(encoding='utf-8'))):
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    first = re.split(r'\n\s*\n', ast.get_docstring(node) or '', maxsplit=1)[0]
                    count += bool(SENTENCE_END.search(' '.join(first.split())))
    return count


DEFINES = (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign,
           ast.AnnAssign)


def python_in(*folders: str) -> list[str]:
    """Every Python file under these folders of the project."""
    return sorted(path for folder in folders
                  for path in glob.glob(os.path.join(paths.PROJECT, folder, '**', '*.py'), recursive=True))


def scripts() -> list[str]:
    """Every Python file of the product, the tools and the tests."""
    return python_in('product', 'tools', 'tests')


def loading_work(files: list[str]) -> list[str]:
    """Every statement at the top level of these files that does work as the file is loaded, where
    only definitions belong.

    A check that only loaded each script put the launcher file of 1.19 back on 3 October 2026."""
    found: list[str] = []
    for path in files:
        tree = ast.parse(pathlib.Path(path).read_text(encoding='utf-8'))
        for at, node in enumerate(tree.body):
            docstring = (at == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
                         and isinstance(node.value.value, str))
            guard = isinstance(node, ast.If) and ast.unparse(node.test) in ("__name__ == '__main__'",
                                                                             'TYPE_CHECKING')
            if not (isinstance(node, DEFINES) or docstring or guard):
                line = ast.unparse(node).splitlines()[0]
                found.append(f'{os.path.relpath(path, paths.PROJECT)} line {node.lineno} works when loaded: {line[:70]}')
    return found
