"""Every public document is named at the top of the README, with one line on what it holds (her
idea, after a FILE_ID.DIZ, 13 December 2026)."""
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_every_public_document_is_in_the_list_at_the_top_of_the_readme() -> None:
    tracked = subprocess.run(['git', 'ls-files', '*.md', 'LICENSE'], cwd=ROOT, capture_output=True, text=True,
                             check=True).stdout.split()
    with open(os.path.join(ROOT, 'README.md'), encoding='utf-8') as handle:
        readme = handle.read()
    listed = readme.split('**The documents of this repository**')[1].split('\n## ')[0]
    assert tracked
    assert [name for name in tracked if f'`{name}`' not in listed] == []
