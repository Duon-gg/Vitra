from __future__ import annotations

import customtkinter as ctk

from ui import settings


def test_settings_window_initialization(monkeypatch):
    import time

    monkeypatch.setattr(settings.cloudflare, "daily_neurons", lambda day: 8750)
    account = "a" * 32
    monkeypatch.setattr(settings.cloudflare, "credentials", lambda: (account, "secret-test-token"))
    root = ctk.CTk()
    root.withdraw()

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
        labels = [w for w in items if isinstance(w, ctk.CTkLabel)]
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
        root.destroy()


def test_settings_version_matches_project_metadata() -> None:
    assert settings.APP_VERSION == "3.0.0"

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
