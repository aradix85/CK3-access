"""Asks the channel in the running game one command and prints its answer.

Usage:  python -m tools.ck3.ask <command>      for instance: python -m tools.ck3.ask hello
"""
import sys

from product.engine import channel


def main() -> None:
    print(channel.ask(' '.join(sys.argv[1:])), end='')


if __name__ == '__main__':
    main()
