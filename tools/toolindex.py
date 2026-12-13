"""Writes reports\\toolindex.md: every call a script needs, read from the source.

Why this exists: four calls got the signature wrong on 30 July 2026 - one returning a pair treated
as a single thing, one wanting a dict handed a list, one returning a triple used as a single image,
and a filter that is case sensitive. Each cost a run of tens of seconds plus a game action. This
index is meant to be read before writing, and it keeps itself current: it reads the signature and
the shape of the return value from the source, so it cannot go stale unless the source changes.

Usage: python -m tools.toolindex
"""
import ast
import os
import pathlib
from collections.abc import Iterator

from product import paths

SOURCES = ('product', 'tools')
OUT = os.path.join(paths.REPORTS, 'toolindex.md')
# Reads the maintainer's working notes only, and .gitignore keeps it out of the repository. Listing
# it here would describe a tool a reader of this index does not have.
SKIP = 'docsearch.py'


def first_line(text: str | None) -> str:
    """The first line of a docstring, which `ast.get_docstring` has already cleaned."""
    return text.splitlines()[0].strip() if text else ''


def signature(node: ast.FunctionDef) -> str:
    parts = []
    args = node.args
    required = len(args.args) - len(args.defaults)
    for i, name in enumerate([a.arg for a in args.args]):
        if i < required:
            parts.append(name)
        else:
            parts.append(f'{name}={ast.unparse(args.defaults[i - required])}')
    if args.vararg:
        parts.append('*' + args.vararg.arg)
    elif args.kwonlyargs:
        parts.append('*')
    for keyword, default in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        parts.append(keyword.arg if default is None else f'{keyword.arg}={ast.unparse(default)}')
    if args.kwarg:
        parts.append('**' + args.kwarg.arg)
    return '{}({})'.format(node.name, ', '.join(parts))


def _own(node: ast.AST) -> Iterator[ast.AST]:
    """Every node of this function itself, not of a function or class defined in it."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        yield child
        yield from _own(child)


def return_shape(node: ast.FunctionDef) -> str:
    """The shape of what comes out, because that is what the mistakes were about."""
    own = list(_own(node))
    if any(isinstance(k, (ast.Yield, ast.YieldFrom)) for k in own):
        return 'iterator'
    shapes: list[str] = []
    for k in own:
        if isinstance(k, ast.Return) and k.value is not None:
            if isinstance(k.value, ast.Tuple):
                shapes.append(f'{len(k.value.elts)}-tuple')
            elif isinstance(k.value, (ast.Dict, ast.DictComp)):
                shapes.append('dict')
            elif isinstance(k.value, (ast.List, ast.ListComp)):
                shapes.append('list')
            elif isinstance(k.value, (ast.Set, ast.SetComp)):
                shapes.append('set')
            elif isinstance(k.value, ast.Constant):
                shapes.append(type(k.value.value).__name__)
            else:
                shapes.append('value')
    if not shapes:
        return 'nothing'
    unique: list[str] = []
    for v in shapes:
        if v not in unique:
            unique.append(v)
    return ' of '.join(unique)


def files() -> Iterator[str]:
    for source in SOURCES:
        for map_, _, names in os.walk(os.path.join(paths.PROJECT, source)):
            for name in sorted(names):
                if name.endswith('.py') and name != SKIP:
                    yield os.path.join(map_, name)


def main() -> None:
    lines = ['# Tool index - calls and the shape of what they return', '',
             'Generated from the source by `tools\\toolindex.py`. **Look up the module you are about to',
             'call before writing a script**, and generate it again once you have changed the tools.',
             'The *returns* column is here because that is where the mistakes were: a function that',
             'returns a pair, passed on as one thing, costs a run.', '']

    for path in files():
        tree = ast.parse(pathlib.Path(path).read_text(encoding='utf-8'))
        public = [k for k in tree.body
                  if isinstance(k, ast.FunctionDef) and not k.name.startswith('_')]
        if not public:
            continue
        lines.append('## {}'.format(os.path.relpath(path, paths.PROJECT).replace('/', '\\')))
        target = first_line(ast.get_docstring(tree))
        if target:
            lines.append(f'*{target}*')
        lines.append('')
        lines.append('| call | returns | does |')
        lines.append('|---|---|---|')
        for k in public:
            lines.append('| `{}` | {} | {} |'.format(signature(k), return_shape(k),
                                                      first_line(ast.get_docstring(k)) or '-'))
        lines.append('')

    pathlib.Path(OUT).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'{OUT} written, {int(len(lines) + 1)} lines')


if __name__ == '__main__':
    main()
