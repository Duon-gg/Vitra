from __future__ import annotations

import customtkinter as ctk

from ui import settings


def test_settings_window_initialization():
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

        # Cleanly destroy
        win.destroy()
    finally:
        root.destroy()


def test_settings_version_matches_project_metadata() -> None:
    assert settings.APP_VERSION == "3.0.0"
