"""Prints the field offsets the start derives or rechecks on the running game.

Usage:  python -m tools.ck3.showfields <pid>
"""
import sys

from product import derive


def _start_block() -> None:
    fields, _, why = derive.fields_for(int(sys.argv[1]))
    print(why)
    for name in ('parent', 'children', 'count', 'position', 'size', 'name', 'text', 'scale',
                 'alpha', 'flag'):
        value = fields.get(name)
        print(f'{name!s:<9} +0x{value:03X}' if isinstance(value, int)
              else f'{name!s:<9} not derived in this game state')


if __name__ == '__main__':
    _start_block()
