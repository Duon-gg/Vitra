"""Copy necessary Argos offline model packages to distribution bundle."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path


def copy_models(source_dir: Path, target_dir: Path) -> None:
    if not source_dir.exists():
        print(f"[copy_models] Source directory {source_dir} does not exist.")
        return

    target_dir.mkdir(parents=True, exist_ok=True)
    copied = 0
    for pkg in source_dir.iterdir():
        if not pkg.is_dir():
            continue
        pkg_target = target_dir / pkg.name
        pkg_target.mkdir(exist_ok=True)

        for filename in ("metadata.json", "README.md", "sentencepiece.model"):
            file_path = pkg / filename
            if file_path.exists():
                shutil.copy2(file_path, pkg_target / filename)

        model_dir = pkg / "model"
        if model_dir.exists():
            shutil.copytree(model_dir, pkg_target / "model", dirs_exist_ok=True)

        copied += 1
        print(f"[copy_models] Bundled package: {pkg.name}")

    print(f"[copy_models] Copied {copied} model packages to {target_dir}")


def main() -> int:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("models")
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("dist/Vitra/models")
    copy_models(source, target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
