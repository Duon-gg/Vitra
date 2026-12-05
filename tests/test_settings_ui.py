from __future__ import annotations

import tkinter as tk

import customtkinter as ctk
import pytest

from ui import settings


@pytest.fixture(scope="module")
def desktop_root():
    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()


def test_switch_caption_tracks_clicks_and_shared_config(desktop_root):
    value = tk.BooleanVar(master=desktop_root, value=False)
    switches = [settings._SettingsSwitch(desktop_root, value) for _ in range(2)]
    try:
        assert all(switch._text_label.cget("text") == "Tắt" for switch in switches)
        switches[0].toggle()
        assert value.get()
        assert all(switch._text_label.cget("text") == "Bật" for switch in switches)
        value.set(False)
        assert all(switch._text_label.cget("text") == "Tắt" for switch in switches)
    finally:
        for switch in switches:
            switch.destroy()


def test_settings_window_initialization(monkeypatch, desktop_root):
    import time

    monkeypatch.setattr(settings.cloudflare, "daily_neurons", lambda day: 8750)
    account = "a" * 32
    monkeypatch.setattr(settings.cloudflare, "credentials", lambda: (account, "secret-test-token"))
    root = desktop_root

    saved = False

    def on_save():
        nonlocal saved
        saved = True

    try:
        settings.open_settings_window(root, on_save)
        win = settings.settings_window
        assert win is not None
        assert win.winfo_exists()

        # Check title
        assert "Vitra" in win.title()

        win.withdraw()
        def children(widget):
            for child in widget.winfo_children():
                yield child
                yield from children(child)

        items = list(children(win))
        next(w for w in items if isinstance(w, ctk.CTkButton) and w.cget("text") == "Browser & OCR").invoke()
        root.update()
        items = list(children(win))
        labels = [w for w in items if isinstance(w, (ctk.CTkLabel, tk.Label))]
        assert any("Đã lưu token" in w.cget("text") for w in labels)
        assert any(w.cget("text") == "SEA-LION v4 27B" for w in labels)
        assert any(w.cget("text") == "Argos" for w in labels)
        entries = [w.get() for w in items if isinstance(w, ctk.CTkEntry)]
        assert account in entries
        assert "secret-test-token" not in entries
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            root.update()
            if any("Cảnh báo" in w.cget("text") and "12,50%" in w.cget("text") for w in labels):
                break
            time.sleep(0.01)
        else:
            raise AssertionError("Usage panel did not display the fetched daily quota")

        # Cleanly destroy
        win.destroy()
    finally:
        if settings.settings_window is not None:
            settings.settings_window.destroy()


def test_settings_version_matches_project_metadata() -> None:
    assert settings.APP_VERSION == "3.0.0"


def test_sidebar_fast_clicks_show_only_final_page(monkeypatch, desktop_root):
    from unittest.mock import Mock

    from scripts.check_settings_paint import descendants

    credentials = Mock(return_value=None)
    monkeypatch.setattr(settings.cloudflare, "credentials", credentials)
    monkeypatch.setattr(settings.tray, "read_daily_usage", lambda _: 0)
    settings.open_settings_window(desktop_root, lambda: None)
    win = settings.settings_window
    try:
        desktop_root.update()
        buttons = {w.cget("text"): w for w in descendants(win) if isinstance(w, settings._NavigationButton)}
        pane = next(w for w in descendants(win) if isinstance(w, settings._ScrollPane) and not w.autohide)
        first = pane.active
        for name in ("Browser & OCR", "Hiệu năng", "Từ điển"):
            canvas = buttons[name]._canvas
            canvas.event_generate("<Enter>")
            canvas.event_generate("<ButtonRelease-1>")
            canvas.event_generate("<Leave>")
        desktop_root.update()
        credentials.assert_not_called()
        assert len(pane.items) == 2
        assert any(isinstance(w, tk.Text) for w in descendants(pane.active))
        buttons["Cài đặt chung"].invoke()
        desktop_root.update()
        assert pane.active == first and len(pane.items) == 2
    finally:
        win.destroy()


def test_switch_hover_preserves_row_background(desktop_root):
    row = settings._ActionCard(desktop_root, settings.GENERAL_CARD)
    try:
        switch = settings._SettingsSwitch(row, tk.BooleanVar(master=row))
        row.colors = settings.GENERAL_HOVER
        for crossing in (switch._on_enter, switch._on_leave):
            crossing()
            expected = row._apply_appearance_mode(row.colors)
            assert switch._text_label.cget("background") == expected
            assert switch._canvas.cget("background") == expected
    finally:
        row.destroy()


def test_hover_leaves_dropdown_geometry_stable(monkeypatch, desktop_root):
    from scripts.check_settings_paint import descendants

    monkeypatch.setattr(settings.tray, "read_daily_usage", lambda _: 0)
    settings.open_settings_window(desktop_root, lambda: None)
    win = settings.settings_window
    try:
        next(w for w in descendants(win)
             if isinstance(w, ctk.CTkButton) and w.cget("text") == "Hiệu năng").invoke()
        desktop_root.update()
        menu = next(w for w in descendants(win)
                    if isinstance(w, ctk.CTkOptionMenu) and "float32" in w.cget("values"))
        row = menu.master
        marker = row.children["hover_marker"]
        sizes = []
        tk.Misc.bind(menu, "<Configure>", lambda e: sizes.append((e.width, e.height)), add="+")
        for _ in range(3):
            row.event_generate("<Enter>", detail="NotifyNonlinear")
            row.event_generate("<Leave>", detail="NotifyInferior")
            assert marker.cget("bg") == row._apply_appearance_mode(settings.GENERAL_LINE)
            assert row.colors == settings.GENERAL_CARD
            assert marker.winfo_width() < 8
            row.event_generate("<Leave>", detail="NotifyNonlinear")
            desktop_root.update()
            assert marker.cget("bg") == row._apply_appearance_mode(settings.GENERAL_CARD)
            assert row.colors == settings.GENERAL_CARD
        assert not sizes
    finally:
        win.destroy()

def test_warning_strictly_below_twenty_and_once_per_quota_day(monkeypatch):
    from datetime import UTC, datetime, timedelta
    from unittest.mock import Mock

    from ui import tray

    today = datetime.now(UTC).date()
    notify = Mock()
    monkeypatch.setattr(tray, "notify", notify)
    monkeypatch.setattr(tray, "_quota_warning_day", None)
    monkeypatch.setattr(settings.cloudflare, "daily_neurons", Mock(side_effect=[8000, 8001, 9000, 9000]))
    tray.read_daily_usage(today)
    notify.assert_not_called()
    tray.read_daily_usage(today)
    tray.read_daily_usage(today)
    notify.assert_called_once()
    monkeypatch.setattr(tray, "_quota_warning_day", today - timedelta(days=1))
    tray.read_daily_usage(today)
    assert notify.call_count == 2

def test_save_preserves_unopened_pages(monkeypatch, desktop_root):
    from copy import deepcopy
    from unittest.mock import Mock

    from utils import config

    draft = deepcopy(config.DEFAULT_CONFIG)
    draft.update(browser_bridge_port=4321, ocr_enabled=False, auto_unload_minutes=17,
                 glossary={"A=B": "Nội dung = có dấu"}, theme="system")
    monkeypatch.setattr(config, "config", draft)
    expected = deepcopy(draft)
    write = Mock()
    credentials = Mock()
    monkeypatch.setattr(config, "save_config", write)
    monkeypatch.setattr(config, "set_startup", lambda _: True)
    monkeypatch.setattr(settings.cloudflare, "save_credentials", credentials)
    monkeypatch.setattr(settings.tray, "read_daily_usage", lambda _: 0)
    root = desktop_root
    try:
        settings.open_settings_window(root, lambda: None)
        win = settings.settings_window
        assert win is not None
        def walk(widget):
            for child in widget.winfo_children():
                yield child
                yield from walk(child)
        widgets = list(walk(win))
        entries = [w for w in widgets if isinstance(w, ctk.CTkEntry)]
        assert len(entries) == 1
        entries[0].delete(0, "end")
        entries[0].insert(0, "F8")
        next(w for w in widgets if isinstance(w, ctk.CTkButton) and w.cget("text") == "Lưu cài đặt").invoke()
        write.assert_called_once()
        credentials.assert_not_called()
        assert draft == dict(expected, hotkey="f8")
    finally:
        if settings.settings_window is not None:
            settings.settings_window.destroy()
