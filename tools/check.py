"""Recomputes the checkable numbers of the documents and reports what drifted, after the checks of
the documents and the code.

Usage:  python -m tools.check [--all]

The claims live in reports/claims.json, each with its counting rule, since a number without one
is a memory and not a measurement.
"""
import glob
import json
import os
import pathlib
import re
import subprocess
import sys
from collections.abc import Callable
from typing import NotRequired, TypedDict

from product import paths
from product.voice import terminal
from tools import codechecks, docchecks, gamemeasures, measures


class Claim(TypedDict):
    """One entry of `reports\\claims.json`: a number, and the measure that recomputes it."""
    name: str
    measure: str
    arguments: NotRequired[list[str | bool]]
    claimed: int
    counting_rule: str
    quoted_in: NotRequired[list[str]]
    falls_only: NotRequired[bool]       # a counter of what breaks a rule: it may only fall, to zero


# Each takes its own arguments, from the claim's `arguments`.
MEASURES: dict[str, Callable[..., object]] = {
            'bytes': measures.bytes_of, 'lines': measures.lines_of, 'files': measures.files_in,
            'json_field': measures.json_field, 'json_keys': measures.json_keys,
            'type_names': gamemeasures.type_names_in_exe, 'widget_vtables': gamemeasures.widget_vtables,
            'repo_files': codechecks.repo_files,
            'mod_windows': gamemeasures.mod_windows, 'harvest_total': measures.harvest_total,
            'gui_merged': gamemeasures.gui_merged, 'gui_templates': gamemeasures.gui_templates,
            'gui_windows': gamemeasures.gui_windows, 'gui_dlc': gamemeasures.gui_dlc,
                    'database_entries': gamemeasures.database_entries, 'cultures_numbered': gamemeasures.cultures_numbered, 'map_layer': gamemeasures.map_layer,
            'shortcuts': gamemeasures.shortcuts, 'shortcut_words': gamemeasures.shortcut_words,
            'unseen_texts': gamemeasures.unseen_texts, 'long_files': codechecks.long_files, 'long_docstrings': codechecks.long_docstrings}


def quoted_numbers(claims: list[Claim], measured: dict[str, object]) -> tuple[list[str], int, int]:
    """Claims a document repeats, checked against the file that repeats them, a quoting file
    outside the repository allowed to be absent; returns (problems, quotes checked, quotes not
    on this disk)."""
    problems: list[str] = []
    seen, absent = 0, 0
    for claim in claims:
        for name in claim.get('quoted_in', ()):
            path = os.path.join(paths.PROJECT, name)
            if not os.path.exists(path):
                if codechecks.ignored(name):
                    absent += 1
                    continue
                problems.append('{} quotes {}, which does not exist'.format(claim['name'], name))
                continue
            seen += 1
            value = str(measured[claim['name']])
            text = pathlib.Path(path).read_text(encoding='utf-8')
            if not re.search(rf'(?<![\d.]){re.escape(value)}(?![\d])', text):
                problems.append('{} says {}, and {} does not'.format(claim['name'], value, name))
    return problems, seen, absent


def raised(claims: list[Claim]) -> list[str]:
    """The counters that may only fall and stand higher than in the last commit of `reports\\claims.json`."""
    shown = subprocess.run(['git', 'show', 'HEAD:reports/claims.json'], cwd=paths.PROJECT, capture_output=True,
                           encoding='utf-8', check=True).stdout
    before = {claim['name']: claim['claimed'] for claim in json.loads(shown)}
    return [f"{claim['name']} is claimed as {claim['claimed']} and was {before[claim['name']]} at the last commit"
            for claim in claims if claim.get('falls_only') and claim['claimed'] > before.get(claim['name'], claim['claimed'])]


def stale_reports() -> list[str]:
    """A report drawn from the harvest that describes another harvest than the one on disk: the
    pairing and the missing windows."""
    from tools.ck3 import missing, pairingreport
    if not glob.glob(os.path.join(paths.HARVEST, '*.json')):
        return []
    on_disk = pairingreport.harvested_at()
    problems = []
    for report, tool in ((pairingreport.REPORT, 'tools.ck3.pairingreport'), (missing.REPORT, 'tools.ck3.missing')):
        described = (json.loads(pathlib.Path(report).read_text(encoding='utf-8')).get('harvest')
                     if os.path.exists(report) else None)
        if described != on_disk:
            problems.append(f'reports\\{os.path.basename(report)} describes the harvest of {described}, '
                            f'and the one on disk is of {on_disk}; run python -m {tool}')
    return problems


def main(all_of_them: bool) -> int:
    """The checks that need nothing but this repository first, then the claims, which stop at the
    first input this machine lacks: the game, the Documents folder, a built DLL, a harvest."""
    seen, missing = docchecks.document_paths()
    for doc, number, part in missing:
        print(f'GONE    {doc} line {int(number)} names {part}')
    print(f'{int(seen - len(missing))} of the {int(seen)} project paths named in the documents exist.')

    wrong, claimed = docchecks.channel_names()
    for problem in wrong:
        print(f'STALE   {problem}')
    print(f'{int(claimed - len(wrong))} of the {int(claimed)} channel commands named in the documents exist.')

    runs, started = docchecks.script_runs()
    for problem in runs:
        print(f'RUN     {problem}')
    print(f"{int(started - len([r for r in runs if 'does not exist' in r]))} of the {int(started)} script starts named in documents and code are modules that exist.")

    stale = stale_reports()
    for problem in stale:
        print(f'STALE   {problem}')

    long = docchecks.changelog_size()
    for problem in long:
        print(f'LONG    {problem}')

    claims: list[Claim] = json.loads(pathlib.Path(os.path.join(paths.PROJECT, 'reports', 'claims.json')).read_text(encoding='utf-8'))
    drifted = []
    measured: dict[str, object] = {}
    for claim in claims:
        try:
            measured[claim['name']] = value = MEASURES[claim['measure']](*claim.get('arguments', []))
        except FileNotFoundError as lacking:
            print(f"STOPPED {claim['name']} needs {lacking.filename}, which this machine lacks, so the numbers "
                  'from here on are not measured (README, 7.4).')
            return 1
        matches = str(value) == str(claim['claimed'])
        if all_of_them or not matches:
            print('{} {}: the document says {}, measured {}'.format('   ' if matches else 'DRIFTED', claim['name'],
                     claim['claimed'], value))
            if not matches:
                print('        counting rule: {}'.format(claim['counting_rule']))
            if claim.get('falls_only') and int(str(value)) > claim['claimed']:
                print('        it may only fall: make the code keep the rule rather than raise the number')
        if not matches:
            drifted.append(claim['name'])
    print()
    if drifted:
        print(f'{len(drifted)} of the {len(claims)} numbers no longer match the disk.')
    else:
        print(f'All {len(claims)} numbers match the disk.')

    quotes, counted, absent = quoted_numbers(claims, measured)
    for problem in quotes:
        print(f'QUOTED  {problem}')
    print(f"{int(counted - len(quotes))} of the {int(counted)} numbers a document quotes are still the measured ones.{'' if not absent else f' {int(absent)} more are quoted only in documents that are not in this repository, so they cannot be checked here.'}")
    rose = raised(claims)
    for problem in rose:
        print(f'RAISED  {problem}; it may only fall')
    return 1 if drifted or missing or wrong or quotes or runs or stale or long or rose else 0


if __name__ == '__main__':
    terminal.utf8()
    sys.exit(main('--all' in sys.argv))
