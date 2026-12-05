from __future__ import annotations

from unittest.mock import Mock

from ui import floating_hud
from ui.floating_hud import FloatingHUD, calculate_hud_position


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

def test_ai_runs_only_on_click_and_displays_result(monkeypatch):
    root = Mock()
    hud = FloatingHUD(root)
    render = Mock()
    monkeypatch.setattr(hud, "_render_window", render)
    hud._copy_btn = Mock()
    hud._style_buttons = {}
    hud._ai_btn = Mock()
    hud._timer_label = Mock()
    hud._title_label = Mock()
    retry = Mock(return_value="AI result")
    hud.show("Offline result", retry=retry)
    root.after.call_args.args[1]()
    retry.assert_not_called()
    monkeypatch.setattr(floating_hud.threading, "Thread", lambda *, target, **_: Mock(start=target))
    usage = Mock(return_value=2.38)
    monkeypatch.setattr(floating_hud.cloudflare, "daily_neurons", usage)
    hud._on_ai_clicked()
    root.after.call_args.args[1]()
    retry.assert_called_once_with()
    usage.assert_called_once()
    quota = render.call_args.kwargs["quota"]
    assert quota.result() == "Hạn mức còn 99,98%"
    render.assert_called_with("AI result", "Bản dịch AI · SEA-LION", None, quota=quota)


def test_ai_failure_keeps_offline_text_and_close_cancels_pending_ui(monkeypatch):
    root = Mock()
    root.after.return_value = "pending"
    hud = FloatingHUD(root)
    hud._current_text = "Offline result"
    hud._copy_btn = Mock()
    hud._style_buttons = {}
    hud._ai_btn = Mock()
    hud._title_label = Mock()
    hud._timer_label = Mock()
    hud._retry = Mock(side_effect=RuntimeError("Hết hạn mức"))
    monkeypatch.setattr(floating_hud.threading, "Thread", lambda *, target, **_: Mock(start=target))
    hud._on_ai_clicked()
    root.after.call_args.args[1]()
    assert hud._current_text == "Offline result"
    assert hud._title_label.config.call_args.kwargs["text"] == "Hết hạn mức"
    hud._on_ai_clicked()
    hud.close()
    root.after_cancel.assert_called_with("pending")
    assert hud._retry is None


def test_hide_future_results_persists_and_suppresses_queued_hud(monkeypatch):
    root = Mock()
    hud = FloatingHUD(root)
    hud.window = Mock()
    save = Mock()
    monkeypatch.setattr(floating_hud.config, "save_config", save)
    render = Mock()
    monkeypatch.setattr(hud, "_render_window", render)
    hud.show("first", ai_result=True)
    queued = root.after.call_args.args[1]
    hud._hide_future_results()
    assert floating_hud.config.config["floating_hud_enabled"] is False
    save.assert_called_once_with()
    hud.window.withdraw.assert_called_once()
    queued()
    usage = Mock()
    monkeypatch.setattr(hud, "_load_quota", usage)
    hud.show("second", ai_result=True)
    usage.assert_called_once_with()
    render.assert_not_called()
    assert root.after.call_count == 1

def test_hud_style_switches_use_the_original_selection(monkeypatch):
    from core import cloudflare, engine
    from main import VitraApplication

    source = "Ở đây ồn vãi."
    translate = Mock(side_effect=["loud af in here", "It's so loud here."])
    monkeypatch.setattr(cloudflare, "translate", translate)
    display = Mock()
    monkeypatch.setattr(floating_hud, "show_hud", display)
    VitraApplication._show_result(source, "it's loud here", engine.Direction.VI_EN,
                                  ai_result=True, style="Chat viết tắt")
    options = display.call_args.kwargs
    assert options["style"] == "Chat viết tắt"
    assert options["style_retry"]("Gang Gang") == "loud af in here"
    assert options["style_retry"]("Tự nhiên") == "It's so loud here."
    assert [c.args for c in translate.call_args_list] == [
        (source, engine.Direction.VI_EN, "Gang Gang"),
        (source, engine.Direction.VI_EN, "Tự nhiên"),
    ]
    VitraApplication._show_result("Hello", "Xin chào", engine.Direction.EN_VI, ai_result=True)
    assert display.call_args.kwargs["style_retry"] is None
