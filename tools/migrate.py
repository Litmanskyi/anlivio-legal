#!/usr/bin/env python3
"""One-time migration: existing React legal pages -> content/<app>/*.

Run by absolute path from any directory:

    python3 tools/migrate.py [--source DIR]     (source defaults to $PANTHEON_BACKEND, else
                                                 <repo>/../pantheon_backend)

What it does (idempotent: running it again rewrites identical files):
  1. installs tools/migrate/node_modules with npm when missing (npm install);
  2. runs tools/migrate/render.mjs, which renders every app's own Privacy / TermsOfUse page
     with react-dom/server, straight from the app's source;
  3. checks that the new HTML has exactly the same text and link targets as the page the app
     renders today (one definition: tools/legaltext.py);
  4. writes content/<app>/{privacy,terms}.html, meta.json and {privacy,terms}.sha256.

The .sha256 files are the fingerprints of the OLD rendered text (see tools/legaltext.py).
tools/verify.py --parity later fails when the built pages stop matching them.
Needs Node 18+ and npm. The built site never needs either.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from legaltext import CONTENT_DIR, DOC_TITLES, DOCS, ROOT, fingerprint, links_of, text_of  # noqa: E402

DEFAULT_SOURCE = Path(os.environ.get("PANTHEON_BACKEND") or ROOT.parent / "pantheon_backend")
MIGRATE_DIR = ROOT / "tools" / "migrate"
OUT_DIR = MIGRATE_DIR / ".build" / "out"

DEVELOPER = "Anton Litmanskyi"

# app slug -> (display name, source folder inside the app: web or ui)
APPS = {
    "atlume": ("Atlume", "web"),
    "backtalk": ("Backtalk", "web"),
    "greekverse": ("Greekverse", "web"),
    "iaso": ("Iaso", "ui"),
    "oops": ("Oops", "web"),
    "rondo": ("Rondo", "web"),
}
DOC_FILES = {"privacy": "Privacy.tsx", "terms": "TermsOfUse.tsx"}

STYLE_ATTR = re.compile(r'\s+style="[^"]*"')
# react-router leftovers on <a> (data-discover="true")
ROUTER_ATTR = re.compile(r'\s+data-discover="[^"]*"')
# The boxed notice wrapper of iaso and unwalked ("Not medical advice.", "Location notice."): the
# only div whose old inline style was the NOTE box (border-radius 10px, padding 14px 16px).
NOTICE_DIV = re.compile(r'<div style="[^"]*border-radius:\s*10px;\s*padding:\s*14px 16px[^"]*">')
INTERNAL_LINK = re.compile(r'href="/(privacy|terms)(#[^"]*)?"')
ROOT_RELATIVE_LINK = re.compile(r'href="/[^"]*"')
CONTACT_RE = re.compile(r"CONTACT\s*=\s*'([^']+)'")
UPDATED_RE = re.compile(r"Last modified:\s*([^<]+)<")


def run(cmd: list[str], cwd: Path) -> None:
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=str(cwd), check=True)


def ensure_node_modules() -> None:
    if (MIGRATE_DIR / "node_modules" / "esbuild").is_dir():
        return
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("npm not found: install Node 18+ to run the one-time migration")
    run([npm, "install", "--no-audit", "--no-fund"], MIGRATE_DIR)


def render_all(source: Path) -> None:
    node = shutil.which("node")
    if node is None:
        raise SystemExit("node not found: install Node 18+ to run the one-time migration")
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True)
    run([node, "render.mjs", str(source), str(OUT_DIR)], MIGRATE_DIR)


def find_contact(source: Path, app: str, folder: str) -> str:
    base = source / app / folder / "src"
    for rel in ("components/LegalPage.tsx", "config.ts", "pages/Privacy.tsx"):
        path = base / rel
        if path.is_file():
            match = CONTACT_RE.search(path.read_text(encoding="utf-8"))
            if match:
                return match.group(1)
    raise SystemExit(f"{app}: no CONTACT constant found in the app source")


def clean(html: str) -> str:
    """Drop inline styles (legal.css styles the pages) and point internal links at the new URLs."""
    html = NOTICE_DIV.sub('<div class="notice">', html)
    html = STYLE_ATTR.sub("", html)
    html = ROUTER_ATTR.sub("", html)
    html = INTERNAL_LINK.sub(lambda m: f'href="../{m.group(1)}/{m.group(2) or ""}"', html)
    leftovers = ROOT_RELATIVE_LINK.findall(html)
    if leftovers:
        raise SystemExit(f"root-relative links would not resolve on the new site: {sorted(set(leftovers))}")
    return html


def explain_diff(a: str, b: str) -> str:
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return f"first difference at char {i}:\n  old: ...{a[max(0, i - 60):i + 60]!r}\n  new: ...{b[max(0, i - 60):i + 60]!r}"


def migrate_app(source: Path, app: str) -> None:
    name, folder = APPS[app]
    contact = find_contact(source, app, folder)
    meta: dict = {"app": app, "name": name, "developer": DEVELOPER, "contact": contact}
    out = CONTENT_DIR / app
    out.mkdir(parents=True, exist_ok=True)

    for doc in DOCS:
        data = json.loads((OUT_DIR / app / f"{doc}.json").read_text(encoding="utf-8"))
        old_html: str = data["old"]
        fragment: str | None = data["fragment"]
        capture = data["capture"]

        old_text = text_of(old_html)
        if DEVELOPER not in old_text:
            raise SystemExit(f"{app}/{doc}: developer name {DEVELOPER!r} not found in the old page text")

        content = clean(fragment if fragment is not None else old_html)
        if text_of(content) != old_text:
            raise SystemExit(f"{app}/{doc}: new HTML text differs from the old page\n" + explain_diff(old_text, text_of(content)))

        if links_of(content) != links_of(old_html):
            raise SystemExit(
                f"{app}/{doc}: new HTML link targets differ from the old page\n"
                f"  old: {links_of(old_html)}\n  new: {links_of(content)}"
            )

        entry: dict = {"title": DOC_TITLES[doc]}
        if capture is not None:
            entry["updated"] = capture["updated"]
            entry["summaries"] = capture["summaries"]
            lede = re.search(r'<div class="lede">(.*?)</div>', content, re.DOTALL)
            entry["lede"] = lede.group(1) if lede else ""
        else:
            found = UPDATED_RE.search(old_html)
            if found is None:
                raise SystemExit(f"{app}/{doc}: no 'Last modified:' date found in the old page")
            entry["updated"] = found.group(1).strip()
        meta[doc] = entry

        (out / f"{doc}.html").write_text(content + "\n", encoding="utf-8")
        (out / f"{doc}.sha256").write_text(fingerprint(old_html) + "\n", encoding="utf-8")
        print(f"migrated {app}/{doc}: updated {entry['updated']!r}")

    (out / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="pantheon_backend checkout")
    args = parser.parse_args()
    if not args.source.is_dir():
        raise SystemExit(f"source folder not found: {args.source}")

    ensure_node_modules()
    render_all(args.source)
    for app in APPS:
        migrate_app(args.source, app)
    print(f"done: {len(APPS)} apps written to {CONTENT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
