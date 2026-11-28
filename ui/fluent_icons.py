"""Native Tk rendering of the bundled Lucide paths sampled by Morphicons."""

import json
from functools import lru_cache
from pathlib import Path

import customtkinter as ctk
from PIL import Image, ImageDraw

_PATHS = json.loads((Path(__file__).resolve().parents[1] / "assets/ui-icons.json").read_text("utf-8"))


@lru_cache(maxsize=128)
def _mask(name: str, size: int) -> Image.Image:
    resolution = max(96, size * 2)
    scale = resolution / 24
    width = round(1.75 * scale)
    image = Image.new("L", (resolution, resolution))
    draw = ImageDraw.Draw(image)
    for path in _PATHS[name]:
        points = [(x * scale, y * scale) for x, y in zip(path[::2], path[1::2], strict=True)]
        draw.line(points, fill=255, width=width, joint="curve")
        radius = (width - 1) / 2
        for x, y in (points[0], points[-1]):
            draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=255)
    return image.resize((size, size), Image.Resampling.LANCZOS)


@lru_cache(maxsize=128)
def glyph(name: str, color: str, size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), color)
    image.putalpha(_mask(name, size))
    return image


def icon(name: str, size: int = 24, *, on_accent: bool = False) -> ctk.CTkImage:
    light, dark = ("white", "white") if on_accent else ("#172337", "#EBF2FC")
    return ctk.CTkImage(glyph(name, light, size*3), glyph(name, dark, size*3), size=(size, size))
