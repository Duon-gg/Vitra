"""Lightweight audio feedback helpers using native Windows sound APIs."""

from __future__ import annotations

import logging
from typing import Any

from utils import config

LOGGER = logging.getLogger("vitra.sound")

try:
    import winsound
except ImportError:  # pragma: no cover - non-Windows platforms
    winsound = None  # type: ignore[assignment]


def play_sound_alias(alias: str = "SystemAsterisk") -> bool:
    """Play a standard Windows sound alias asynchronously without blocking."""
    if winsound is None:
        return False
    if not config.config.get("sound_enabled", True):
        return False
    try:
        flags: Any = winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT
        winsound.PlaySound(alias, flags)
        return True
    except Exception:
        LOGGER.debug("Audio feedback failed for alias %s", alias, exc_info=True)
        return False


def play_success_sound() -> bool:
    """Play a subtle confirmation chime when translation finishes."""
    return play_sound_alias("SystemAsterisk")


def play_notify_sound() -> bool:
    """Play a notification chime when OCR or special action completes."""
    return play_sound_alias("SystemDefault")
