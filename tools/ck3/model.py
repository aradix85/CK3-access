"""The character record laid out from the command line: check the stored derivation, or derive it
again against a save.

Usage:
    python -m tools.ck3.model <pid>                 check the stored derivation
    python -m tools.ck3.model <pid> <save>          derive again against that save
    python -m tools.ck3.model <pid> --player <save> derive where the player is kept

The save has to be written from the loaded state, for the fields of `answerkey.RECOMPUTED_ON_LOAD`.
"""
import os
import sys

from product.derivation import offsets
from product.engine import vtablemap
from product.model import records
from product.voice import terminal
from tools.ck3 import savegame
from tools.ck3.answerkey import WANTED, answer_key
from tools.ck3.modelcheck import check
from tools.ck3.modelderive import build, derive_player

USAGE = ('usage: python -m tools.ck3.model <pid>, or <pid> <save> to derive again, '
         'or <pid> --player <save> to derive where the player is kept')


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(USAGE)
    pid = int(sys.argv[1])
    vtablemap.configure(pid)
    fields = offsets.stored()
    if fields is None:
        raise SystemExit('no stored derivation for this build of the game: derive it first with '
                         'python -m tools.ck3.showfields <pid>')
    offsets.configure_channel(fields)

    if len(sys.argv) > 3 and sys.argv[2] == '--player':
        path = savegame.named(sys.argv[3])
        number = savegame.player(savegame.unpack(path))
        spots = derive_player(pid, int(number))
        print(f"{os.path.basename(path)} says its player is {number}; {len(spots)} places in the module hold it: {', '.join(f'+{spot:x}' for spot in spots)}")
        handle, name = records.player(pid)
        print(f'reading it back gives {int(handle)}, {name}')
        return

    if len(sys.argv) > 2:
        path = savegame.named(sys.argv[2])
        print(f'deriving against {os.path.basename(path)}')
        rows = answer_key(path)
        spread = sorted(rows)[::max(1, len(rows) // 80)][:80]
        model = build(pid, {h: rows[h] for h in spread}, against=os.path.basename(path))
        print('{}\n'.format(model['derived_on']))
        print('name at +0x{:03x}'.format(model['name']['offset']))
        for field, _, _ in WANTED:
            if field in model['fields']:
                print(f"   {field!s:<24} record +0x{model['fields'][field]:03x}            {model['evidence'][field]}")
            elif field in model['indirect']:
                place = model['indirect'][field]
                print(f"   {field!s:<24} record +0x{place['pointer']:03x} -> +0x{place['offset']:03x} {place['form']!s:<8} {model['evidence'][field]}")
            else:
                print(f"   {field!s:<24} {model['evidence'][field]}")
        print()

    if records.stored() is None:
        raise SystemExit('there is no derivation for this build; give a save to derive against')
    defects = check(pid)
    for defect in defects:
        print(f'DEFECT: {defect}')
    print('the stored derivation %s' % (f'has {len(defects)} defects' if defects
                                        else 'holds against the running game'))


if __name__ == '__main__':
    terminal.utf8()
    main()
