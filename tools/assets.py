#!/usr/bin/env python3
"""Copy the logo, app icons and favicons from the Pantheon checkout into assets/.

    python3 tools/assets.py

Python standard library only; works from any directory (paths come from this file's location).
The Pantheon checkout is $PANTHEON_BACKEND, or "pantheon_backend" next to this repository.

Writes (idempotent: running it again rewrites the same files):

    assets/anlivio-logo.png            wordmark (re-exported to 240 px wide when over 15 KB)
    assets/favicon-32x32.png           favicon
    assets/apple-touch-icon.png        touch icon
    assets/icons/<slug>.webp           app icons (256 px sources, copied as they are)
    assets/icons/unwalked.png          unwalked icon (reduced to 128 px with sips when available)

Prints the byte size of every file. Exits 1 when a source file is missing. Apps without an icon
file get a generated monogram in build.py, so nothing is written for them.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
PANTHEON = Path(os.environ.get("PANTHEON_BACKEND") or ROOT.parent / "pantheon_backend")

LOGO_LIMIT = 15 * 1024
ICON_LIMIT = 15 * 1024
LOGO_WIDTH = 240
UNWALKED_SIZE = 128

BRAND_SOURCE = "anlivio/resources"
ICON_SOURCE = "anlivio/ui/public/icons"
WEBP_ICON_APPS = ("atlume", "backtalk", "greekverse", "iaso", "oops", "rondo")

# (source relative to the Pantheon checkout, destination relative to assets/)
COPIES = (
    (f"{BRAND_SOURCE}/logo-white.png", "anlivio-logo.png"),
    (f"{BRAND_SOURCE}/favicon/favicon-32x32.png", "favicon-32x32.png"),
    (f"{BRAND_SOURCE}/favicon/apple-touch-icon.png", "apple-touch-icon.png"),
    *((f"{ICON_SOURCE}/{slug}.webp", f"icons/{slug}.webp") for slug in WEBP_ICON_APPS),
    ("unwalked/ui/public/app-icon.png", "icons/unwalked.png"),
)


def shrink(path: Path, longest_side: int) -> None:
    """Reduce an image in place with macOS sips; leave it as copied when sips is not there."""
    sips = shutil.which("sips")
    if sips is None:
        print(f"note: sips not found, {path.name} stays at its source size")
        return
    result = subprocess.run(
        [sips, "-Z", str(longest_side), str(path)], capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        print(f"note: sips could not resize {path.name}: {result.stderr.strip()}")


def main() -> int:
    if not PANTHEON.is_dir():
        print(f"error: Pantheon checkout not found at {PANTHEON} (set PANTHEON_BACKEND)")
        return 1

    missing = [rel for rel, _ in COPIES if not (PANTHEON / rel).is_file()]
    if missing:
        for rel in missing:
            print(f"error: source file missing: {rel}")
        return 1

    for rel, dest_rel in COPIES:
        dest = ASSETS / dest_rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PANTHEON / rel, dest)
        if dest_rel == "anlivio-logo.png" and dest.stat().st_size > LOGO_LIMIT:
            shrink(dest, LOGO_WIDTH)
        elif dest_rel == "icons/unwalked.png":
            shrink(dest, UNWALKED_SIZE)
        size = dest.stat().st_size
        limit = ICON_LIMIT if dest_rel.startswith("icons/") else LOGO_LIMIT
        flag = "  (over 15 KB)" if size > limit and dest_rel != "apple-touch-icon.png" else ""
        print(f"{dest_rel}: {size} bytes{flag}")
    print(f"copied {len(COPIES)} files into {ASSETS.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
