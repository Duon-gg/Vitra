"""Generate high-resolution modern brand icons and multi-resolution ICO for Vitra."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


def create_vitra_logo(size: int = 1024) -> Image.Image:
    """Render a super-sampled, modern prism-V logo for Vitra."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    # Rounded squircle background
    pad = int(size * 0.06)
    radius = int(size * 0.22)
    bg_box = (pad, pad, size - pad, size - pad)

    # Dark slate gradient background
    bg_img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bg_draw = ImageDraw.Draw(bg_img)
    bg_draw.rounded_rectangle(bg_box, radius=radius, fill=(15, 23, 42, 255))

    # Inner subtle border glow
    border_img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    border_draw = ImageDraw.Draw(border_img)
    border_draw.rounded_rectangle(bg_box, radius=radius, outline=(56, 189, 248, 70), width=int(size * 0.015))

    # Center coords for geometric "V" Prism
    cx, cy = size / 2, size / 2 + size * 0.02
    vw = size * 0.36
    vh = size * 0.38
    thick = size * 0.13

    # Left Wing (Electric Cyan / Sky Blue gradient facet)
    # Points: top-left, bottom vertex, bottom vertex inner, top-left inner
    p_tl_out = (cx - vw, cy - vh)
    p_bot_out = (cx, cy + vh)
    p_bot_in = (cx, cy + vh - thick * 1.5)
    p_tl_in = (cx - vw + thick, cy - vh)

    # Right Wing (Royal Violet / Indigo facet)
    p_tr_out = (cx + vw, cy - vh)
    p_tr_in = (cx + vw - thick, cy - vh)

    # Draw left wing on its layer
    left_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    left_draw = ImageDraw.Draw(left_layer)
    left_draw.polygon([p_tl_out, p_bot_out, p_bot_in, p_tl_in], fill=(14, 165, 233, 245))

    # Highlight streak along left outer edge
    left_draw.line([p_tl_out, p_bot_out], fill=(56, 189, 248, 255), width=int(size * 0.022))

    # Draw right wing on its layer
    right_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    right_draw = ImageDraw.Draw(right_layer)
    right_draw.polygon([p_tr_out, p_bot_out, p_bot_in, p_tr_in], fill=(99, 102, 241, 240))

    # Highlight streak along right outer edge
    right_draw.line([p_tr_out, p_bot_out], fill=(168, 85, 247, 255), width=int(size * 0.022))

    # Center Prism Overlap Diamond / Shield (creates depth / folding ribbon effect)
    center_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    center_draw = ImageDraw.Draw(center_layer)
    # Triangular center point intersection
    p_mid_top = (cx, cy - vh * 0.1)
    center_draw.polygon([p_mid_top, (cx - thick * 0.9, cy + vh * 0.35), p_bot_out, (cx + thick * 0.9, cy + vh * 0.35)], fill=(37, 99, 235, 230))
    center_draw.line([p_mid_top, p_bot_out], fill=(224, 242, 254, 240), width=int(size * 0.016))

    # Ambient subtle glow behind V
    glow_layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow_layer)
    glow_draw.ellipse((cx - vw * 0.7, cy - vh * 0.5, cx + vw * 0.7, cy + vh * 0.7), fill=(56, 189, 248, 45))
    glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=int(size * 0.08)))

    # Composite all layers
    img = Image.alpha_composite(img, bg_img)
    img = Image.alpha_composite(img, border_img)
    img = Image.alpha_composite(img, glow_layer)
    img = Image.alpha_composite(img, left_layer)
    img = Image.alpha_composite(img, right_layer)
    img = Image.alpha_composite(img, center_layer)

    return img


def generate_all_icons(project_root: Path) -> None:
    print("[1/4] Rendering master 1024x1024 Vitra logo...")
    master = create_vitra_logo(1024)

    assets_dir = project_root / "assets"
    assets_dir.mkdir(exist_ok=True)

    # High-res PNGs
    print("[2/4] Saving high-resolution assets...")
    master_512 = master.resize((512, 512), Image.Resampling.LANCZOS)
    master_512.save(assets_dir / "icon-v3.png", format="PNG")
    master_512.save(assets_dir / "icon-v2.png", format="PNG")  # Keep backwards compatible

    # Multi-resolution Windows ICO
    print("[3/4] Generating multi-resolution icon-v3.ico...")
    ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(
        assets_dir / "icon-v3.ico",
        format="ICO",
        sizes=ico_sizes,
    )
    master.save(
        assets_dir / "icon-v2.ico",
        format="ICO",
        sizes=ico_sizes,
    )

    # Browser extension icons
    print("[4/4] Updating browser extension icons...")
    ext_icons_dir = project_root / "browser_extension" / "icons"
    ext_icons_dir.mkdir(parents=True, exist_ok=True)
    for sz in (16, 32, 48, 128):
        icon_resized = master.resize((sz, sz), Image.Resampling.LANCZOS)
        icon_resized.save(ext_icons_dir / f"icon{sz}.png", format="PNG")

    print("All icons successfully generated and saved!")


if __name__ == "__main__":
    generate_all_icons(Path(__file__).resolve().parent.parent)
