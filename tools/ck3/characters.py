"""Reads the character database of the running game, and characters from it, the player by default.

Usage:  python -m tools.ck3.characters <pid> [<number> ...]
"""
import sys

from product.model import anchor, records
from product.voice import terminal


def main() -> None:
    pid = int(sys.argv[1])
    db = anchor.database(pid)
    starts, filled = records.block_table(db)
    print(f'database at {db:x}, {len(starts)} blocks, {int(filled)} of {len(starts) * records.BLOCK} slots filled')
    for number in [int(a) for a in sys.argv[2:]] or [records.player(pid)[0]]:
        print(f'{int(number)} -> {records.character(pid, number)}')


if __name__ == '__main__':
    terminal.utf8()
    main()
