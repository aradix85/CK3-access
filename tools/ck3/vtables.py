"""Hands the vtables of the widget classes to the channel of the running game and says how many.

Usage:  python -m tools.ck3.vtables <pid>
"""
import sys

from product.engine import vtablemap


def main() -> None:
    base, found = vtablemap.configure(int(sys.argv[1]))
    print(f'module base 0x{base:x}, {len(found)} vtables of {len(set(found.values()))} classes handed to the channel')


if __name__ == '__main__':
    main()
