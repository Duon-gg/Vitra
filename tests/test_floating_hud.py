from __future__ import annotations

from ui.floating_hud import calculate_hud_position


def test_calculate_hud_position_normal() -> None:
    # Cursor at (100, 100), screen (1920, 1080), hud (300, 150)
    x, y = calculate_hud_position(100, 100, 300, 150, 1920, 1080)
    assert x == 100 + 16
    assert y == 100 + 16


def test_calculate_hud_position_flips_on_right_edge() -> None:
    # Cursor near right edge: x = 1800, hud_w = 300
    x, y = calculate_hud_position(1800, 100, 300, 150, 1920, 1080)
    # Target flips to left of cursor: 1800 - 300 - 16 = 1484
    assert x == 1800 - 300 - 16
    assert y == 100 + 16


def test_calculate_hud_position_flips_on_bottom_edge() -> None:
    # Cursor near bottom edge: y = 1000, hud_h = 150
    x, y = calculate_hud_position(100, 1000, 300, 150, 1920, 1080)
    assert x == 100 + 16
    # Target flips above cursor: 1000 - 150 - 16 = 834
    assert y == 1000 - 150 - 16


def test_calculate_hud_position_clamps_to_margins() -> None:
    # Extreme bottom-right corner
    x, y = calculate_hud_position(1915, 1075, 400, 300, 1920, 1080, margin=10)
    assert x <= 1920 - 400 - 10
    assert y <= 1080 - 300 - 10
    assert x >= 10
    assert y >= 10


def test_calculate_hud_position_handles_tiny_screen() -> None:
    x, y = calculate_hud_position(5, 5, 400, 300, 320, 240, margin=10)
    assert x == 10
    assert y == 10
