#!/usr/bin/env python3
"""Update the legal-text fingerprints of one or more apps, on purpose.

    python3 tools/fingerprint.py <app> [<app> ...]
    python3 tools/fingerprint.py --all

Run it ONLY after you changed a document deliberately (new app, or a real wording change with
its "last updated" date bumped). It rewrites content/<app>/privacy.sha256 and terms.sha256 from
the current content/<app>/*.html, so `tools/verify.py --parity` accepts the new text.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from legaltext import CONTENT_DIR, DOCS, app_slugs, fingerprint  # noqa: E402


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    slugs = app_slugs() if argv == ["--all"] else argv
    for slug in slugs:
        folder = CONTENT_DIR / slug
        if not folder.is_dir():
            print(f"no such app: {slug}")
            return 1
        for doc in DOCS:
            html_file = folder / f"{doc}.html"
            if not html_file.is_file():
                print(f"missing {html_file}")
                return 1
            digest = fingerprint(html_file.read_text(encoding="utf-8"))
            (folder / f"{doc}.sha256").write_text(digest + "\n", encoding="utf-8")
            print(f"{slug}/{doc}: {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
