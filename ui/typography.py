"""Vietnamese typefaces bundled alongside the desktop interface."""

import sys
from pathlib import Path

from customtkinter import FontManager

_FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def _register(style: str) -> bool:
    path = _FONT_DIR / f"BeVietnamPro-{style}.ttf"
    return sys.platform == "win32" and FontManager.windows_load_font(str(path), enumerable=True)


BODY = "Be Vietnam Pro" if _register("Regular") else "Segoe UI"
_register("Bold")
HEADING = "Be Vietnam Pro SemiBold" if _register("SemiBold") else "Segoe UI Semibold"
