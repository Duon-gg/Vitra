from unittest.mock import Mock

import pytest

from ui.floating_hud import FloatingHUD
from ui.hud_position import cursor_region, place_hud, union_rects


@pytest.mark.parametrize("left,top", [(0, 0), (1200, 0), (0, 716), (1200, 716)])
def test_four_screen_corners(left, top):
    selection = (left, top, left+160, top+50)
    x, y = place_hud(selection, (0, 0, 1366, 768), 520, 360, 1)
    assert 0 <= x <= 846 and 0 <= y <= 408
    assert x == min(left, 846)
    assert y == (top+58 if top == 0 else top-368)


def test_multiline_selection():
    region = union_rects([(120, 80, 400, 100), (90, 100, 420, 120), (30, 50, 30, 50)])
    assert region == (90, 80, 420, 120)
    assert place_hud(region, (0, 0, 1366, 768), 520, 360, 1) == (90, 128)


def test_cursor_fallback_on_secondary_monitor_at_150_percent():
    assert union_rects([]) is None
    region = cursor_region((-1200, 500), 1.5)
    assert region == (-1425, 485, -975, 515)
    assert place_hud(region, (-1920, 0, 0, 1032), 780, 540, 1.5) == (-963, 485)


def test_impossible_fit_minimizes_intersection():
    assert place_hud((12, 12, 390, 300), (0, 0, 400, 300), 200, 200, 1) == (0, 0)


def test_longer_result_keeps_reserved_origin_on_secondary_monitor():
    hud = FloatingHUD(Mock())
    window = Mock()
    hud.window = window
    hud._work = (-1920, 0, 0, 1032)
    hud._scale = 1.5
    hud._region = (-1600, 800, -1200, 850)
    window.winfo_reqwidth.return_value = 650
    window.winfo_reqheight.side_effect = [180, 450]
    hud._size_and_place()
    hud._size_and_place()
    first, second = [call.args[0] for call in window.geometry.call_args_list]
    assert first == "650x180+-1600+248"
    assert second == "650x450+-1600+248"
