"""The checks of the documents: every path and channel command they name exists, every script
start is a module, and the changelog stays short.
"""
import glob
import os
import pathlib
import re

from product import paths
from tools import codechecks

# The dispatch chain names each command once as `is("word")`, or as `strcmp(command, "...")` when
# the command is a fixed phrase such as `keys on`.
CHANNEL_PARSE = re.compile(r'(?:\bstrcmp\(command,\s*|\bis\()"([a-z_]+(?: [a-z_]+)?)"')
# Backticked phrases that look like a command but belong to someone else's vocabulary.
NOT_OURS = {'git': 'a program', 'effect': "the game's own console"}


def _documents() -> list[str]:
    """The markdown in the project root, in `brief\\` and the commands under `.claude\\skills`, of
    which a clone holds only the first."""
    return sorted(glob.glob(os.path.join(paths.PROJECT, '*.md'))
                  + glob.glob(os.path.join(paths.PROJECT, 'brief', '*.md'))
                  + glob.glob(os.path.join(paths.PROJECT, '.claude', 'skills', '*', 'SKILL.md')))


def channel_commands() -> set[str]:
    """Every command the DLL accepts, read out of its dispatch chain."""
    source = pathlib.Path(os.path.join(paths.PROJECT, 'dll', 'channel.cpp')).read_text(encoding='utf-8', errors='replace')
    return set(CHANNEL_PARSE.findall(source))


def channel_names() -> tuple[list[str], int]:
    """Command names the documents claim, checked against the DLL both ways: a backticked phrase of
    two lowercase words, or one with placeholders; returns (problems, claims checked).

    A wider rule gave 223 false alarms against 31 real hits."""
    known = channel_commands()
    claim = re.compile(r'^([a-z_]+)(?: ([a-z_]+)|(?: <[^>]+>(?:\.\.\.)?)+(?: \.\.\.)?)$')
    problems: list[str] = []
    checked = 0
    for path in _documents():
        with open(path, encoding='utf-8') as file:
            for number, line in enumerate(file, 1):
                for piece in re.findall(r'`([^`]+)`', line):
                    piece = piece.replace('\\|', '|').split('|')[0].strip()
                    found = claim.match(piece)
                    if not found or found.group(1) in NOT_OURS:
                        continue
                    checked += 1
                    if found.group(1) not in known and piece not in known:
                        problems.append(f'{os.path.relpath(path, paths.PROJECT)} line {int(number)}: `{piece}` is not a channel command')
    text = ' '.join(pathlib.Path(p).read_text(encoding='utf-8') for p in _documents())
    for command in sorted(known):
        if f'`{command}' not in text:
            problems.append(f'the DLL accepts `{command}` and no document mentions it')
    return problems, checked


def document_paths() -> tuple[int, list[tuple[str, int, str]]]:
    """Every project path a document names, checked against the disk, a bare name with an
    extension of ours anywhere under the project; returns (paths seen, the missing).

    After the rename round of 24 August 2026 the documents pointed at twenty-one files that
    no longer existed."""
    tops = {name.lower() for name in os.listdir(paths.PROJECT)}
    ours = ('.py', '.bat', '.ps1', '.cpp', '.ahk')
    on_disk: set[str] = set()
    for root, _, names in os.walk(paths.PROJECT):
        if '.git' in root or '__pycache__' in root:
            continue
        on_disk.update(name.lower() for name in names)
    docs = _documents()
    missing: list[tuple[str, int, str]] = []
    seen = 0
    for doc in docs:
        fenced = False
        with open(doc, encoding='utf-8') as file:
            for number, line in enumerate(file, 1):
                if line.startswith('```'):
                    fenced = not fenced
                    continue
                parts = ([line.strip().split(' ')[0]] if fenced
                         else [p.strip() for p in line.split('`')[1::2]])
                for part in parts:
                    part = part.rstrip('.,;:').replace('/', os.sep)
                    if any(c in part for c in '<>*|=') or part.startswith('.'):
                        continue
                    if os.sep not in part:
                        if not part.lower().endswith(ours):
                            continue
                        seen += 1
                        if part.lower() not in on_disk:
                            missing.append((os.path.relpath(doc, paths.PROJECT), number, part))
                        continue
                    if part.split(os.sep)[0].lower() not in tops:
                        continue
                    seen += 1
                    if not os.path.exists(os.path.join(paths.PROJECT, part)):
                        missing.append((os.path.relpath(doc, paths.PROJECT), number, part))
    return seen, missing


RUN_MODULE = re.compile(r'python(?: -u)? -m ((?:product|tools)(?:\.\w+)+)')
RUN_FILE = re.compile(r'python(?: -u)? +\S*(?:product|tools)[\\/]\S+\.py')
# A script named by its file with arguments after it, between backticks as states.py <pid> wait once
# stood in the notes: read as a start, and one that no longer works. A name alone is not a start.
RUN_NAME = re.compile(r'`(?:\S*[\\/])?([a-z_]+)\.py [^`]+`')


def script_runs() -> tuple[list[str], int]:
    """How the documents and the scripts say to start a script, checked against the packages: a
    start by path is wrong, and a start by module names one that exists."""
    texts = _documents() + codechecks.python_in('product', 'tools')
    wrong: list[str] = []
    seen = 0
    for path in texts:
        name = os.path.relpath(path, paths.PROJECT)
        with open(path, encoding='utf-8') as file:
            for number, line in enumerate(file, 1):
                for found in RUN_MODULE.finditer(line):
                    if line[found.end():found.end() + 2] == '.<':
                        continue                    # `tools.ck3.<name>` is a placeholder, not a start
                    module = found.group(1)
                    seen += 1
                    where = os.path.join(paths.PROJECT, *module.split('.'))
                    if not (os.path.exists(where + '.py') or os.path.exists(os.path.join(where, '__main__.py'))):
                        wrong.append(f'{name} line {int(number)} starts {module}, which does not exist')
                for run in RUN_FILE.findall(line):
                    wrong.append(f'{name} line {int(number)} starts {run} by its path, which no longer works')
                for script in RUN_NAME.findall(line):
                    wrong.append(f'{name} line {int(number)} starts {script}.py by its file name; write it '
                                 'as python -m <package>.<module>')
    return wrong, seen


CHANGELOG_LINE = 180    # characters in one entry of CHANGELOG.md: one change, said as its outcome
CHANGELOG_DAY = 12      # entries under one date; a day with more is a day not yet summed up


def changelog_size() -> list[str]:
    """Entries of CHANGELOG.md that are too long, lines that are no entry, and days with too many.

    By 22 October 2026 it had 135 entries, the longest 331 characters and one day 51."""
    problems = []
    day: str | None = None
    count = 0
    text = pathlib.Path(os.path.join(paths.PROJECT, 'CHANGELOG.md')).read_text(encoding='utf-8')
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith('## '):
            day, count = line[3:], 0
        elif day is None or not line:
            continue
        elif not line.startswith('- '):
            problems.append(f'CHANGELOG.md line {number} is not a date or a one-line entry')
        else:
            count += 1
            if len(line) > CHANGELOG_LINE:
                problems.append(f'CHANGELOG.md line {number} has {len(line)} characters, more than {CHANGELOG_LINE}')
            if count == CHANGELOG_DAY + 1:
                problems.append(f'CHANGELOG.md has more than {CHANGELOG_DAY} entries under {day}')
    return problems
