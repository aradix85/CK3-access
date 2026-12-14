"""Prints per numbering database how many numbers the running game holds, how many of them are keys
the files carry, and the first few.

Usage:  python -m tools.ck3.numbercounts <pid>
"""
import sys

from product.model import numbering
from product.model.numberdb import CLASSES, on_disk
from product.voice import terminal


def main(pid: int) -> None:
    for kind in CLASSES:
        found = numbering.keys(pid, kind)
        known = on_disk(kind)
        print(f'{kind!s:<9} {len(found):4d} numbers in the running game, {int(sum(1 for t in found.values() if t in known)):4d} of them keys the files carry, {len(known):4d} on disk')
        print('          {}'.format(', '.join(f'{int(n)}={found[n]}' for n in sorted(found)[:6])))


if __name__ == '__main__':
    terminal.utf8()
    main(int(sys.argv[1]))
