"""Export Vitra's approved book lockup and Windows icons from the transparent master."""

from pathlib import Path

from PIL import Image


def generate_all_icons(project_root: Path) -> None:
    assets = project_root / "assets"
    with Image.open(project_root / "designs/vitra-identity/book/vitra.png") as source:
        logo = source.convert("RGBA")
    logo = logo.crop(logo.getbbox())
    # The approved lockup reserves a clear gutter at 38% between symbol and name.
    split = round(logo.width * 0.38)
    if logo.getchannel("A").crop((split, 0, split + 1, logo.height)).getbbox():
        raise ValueError("Expected transparent gutter between the book and wordmark")
    book = logo.crop((0, 0, split, logo.height))
    book = book.crop(book.getbbox())
    side = max(book.size) + 24
    square = Image.new("RGBA", (side, side))
    square.paste(book, ((side - book.width) // 2, (side - book.height) // 2))
    sizes = [(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
    for version in ("v2", "v3"):
        square.resize((512, 512), Image.Resampling.LANCZOS).save(assets / f"icon-{version}.png")
        square.save(assets / f"icon-{version}.ico", sizes=sizes)
    for size in (16, 32, 48, 128):
        square.resize((size, size), Image.Resampling.LANCZOS).save(
            project_root / f"browser_extension/icons/icon{size}.png"
        )
    logo.save(assets / "vitra-logo.png")
    name = logo.crop((split, 0, logo.width, logo.height))
    light_ink = Image.new("RGBA", name.size, "#F3F7FF")
    light_ink.putalpha(name.getchannel("A"))
    logo.paste(light_ink, (split, 0))
    logo.save(assets / "vitra-logo-dark.png")


if __name__ == "__main__":
    generate_all_icons(Path(__file__).resolve().parents[1])
