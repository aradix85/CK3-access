"""A capture is kept only at the size of the drawing area the tree is measured in.

On 7 December 2026 six of 26 captures came back at 1280x800, the top left of the game, while the
tree stood at 1920x1200: the reader then counted everything right of 1280 as off screen.
"""
import pytest
from PIL import Image

from product.engine import onscreen
from tools import windowgrab
from tools.ck3 import windowrecord


def test_a_capture_smaller_than_the_drawing_area_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(onscreen, 'DRAWING_AREA', (1920, 1200))
    monkeypatch.setattr(windowgrab, 'grab', lambda _pid: (Image.new('RGB', (1280, 800)), 1280, 800))
    with pytest.raises(SystemExit, match='1280x800 where the drawing area is 1920x1200'):
        windowrecord.capture(7, 'menatarms_view')
