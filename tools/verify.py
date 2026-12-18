#!/usr/bin/env python3
"""Verify the legal site (Python standard library only).

Works from any directory; every path is resolved from this file's location:

    python3 tools/verify.py [--build] [--parity] [--redirects] [--offline] [--public]

    --build       run build.py first, then every check
    --parity      only the content-parity check (built text vs content/<app>/*.sha256)
    --redirects   only the redirect-artifact check
    --offline     only the offline / CSS check (no external requests, responsive, dark mode)
    --public      only the public-safety check (no local paths, private identity, internal
                  infrastructure words or IP addresses in any text file of the repo or dist/)
    (no flag)     every check against the existing dist/

If content/ is missing this runs tools/migrate.py; if dist/ or redirects/ is missing it runs
build.py, so each group works on a fresh checkout. Exit code 0 = all checks passed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from legaltext import (  # noqa: E402
    CONTENT_DIR,
    DIST_DIR,
    DOCS,
    ROOT,
    SITE,
    app_slugs,
    fingerprint,
    main_inner,
    text_of,
)

REQUIRED_APPS = ("atlume", "backtalk", "greekverse", "iaso", "oops", "rondo")
REDIRECTS_DIR = ROOT / "redirects"
PAGE_KINDS = {"is-index", "is-app", "is-doc", "is-notfound"}
SITE_HOST = urlsplit(SITE).netloc

failures: list[str] = []


def fail(group: str, message: str) -> None:
    failures.append(f"[{group}] {message}")


# --- helpers --------------------------------------------------------------------------------------

class PageInfo(HTMLParser):
    """What the checks need to know about one HTML page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.title = ""
        self._in_title = False
        self.canonical = ""
        self.viewport = ""
        self.description = ""
        self.ids: set[str] = set()
        self.tags: set[str] = set()
        self.classes: set[str] = set()
        self.anchors: list[str] = []  # <a href>
        self.local_refs: list[str] = []  # <link href> other than canonical
        self.resources: list[str] = []  # src, srcset, action ... : things a browser would fetch
        self.scripts = 0
        self.srcs: list[str] = []  # <img src>: files that must exist in dist/

    def handle_starttag(self, tag: str, attrs: list) -> None:
        a = {k: (v or "") for k, v in attrs}
        self.tags.add(tag)
        if "src" in a:
            self.srcs.append(a["src"])
        if "id" in a:
            self.ids.add(a["id"])
        for cls in a.get("class", "").split():
            self.classes.add(cls)
        if tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "title":
            self._in_title = True
        elif tag == "script":
            self.scripts += 1
        elif tag == "meta":
            name = a.get("name", "").lower()
            if name == "viewport":
                self.viewport = a.get("content", "")
            elif name == "description":
                self.description = a.get("content", "")
            if a.get("http-equiv", "").lower() == "refresh":
                self.resources.append(a.get("content", ""))
        elif tag == "link":
            if "canonical" in a.get("rel", "").lower().split():
                self.canonical = a.get("href", "")
            elif "href" in a:
                self.local_refs.append(a["href"])
        elif tag == "a" and "href" in a:
            self.anchors.append(a["href"])
        for attr in ("src", "srcset", "poster", "action", "data"):
            if attr in a:
                self.resources.append(a[attr])

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data


_page_cache: dict[Path, PageInfo] = {}


def parse_page(path: Path) -> PageInfo:
    if path not in _page_cache:
        info = PageInfo()
        info.feed(path.read_text(encoding="utf-8"))
        info.close()
        _page_cache[path] = info
    return _page_cache[path]


def html_files() -> list[Path]:
    return sorted(DIST_DIR.rglob("*.html"))


def url_of(path: Path) -> str:
    rel = path.relative_to(DIST_DIR).as_posix()
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    return "/" + rel


def dist_target(url_path: str) -> Path | None:
    """The file in dist/ that serves a URL path, or None when there is none."""
    rel = url_path.lstrip("/")
    candidate = DIST_DIR / rel
    if url_path.endswith("/") or rel == "":
        candidate = candidate / "index.html"
        return candidate if candidate.is_file() else None
    if candidate.is_file():
        return candidate
    if (candidate / "index.html").is_file():
        return candidate / "index.html"
    return None


def run_script(script: Path) -> None:
    print(f"running {script.relative_to(ROOT)} ...", flush=True)
    result = subprocess.run([sys.executable, str(script)], cwd=str(ROOT))
    if result.returncode != 0:
        raise SystemExit(f"{script.name} failed with exit code {result.returncode}")


def ensure_ready(force_build: bool) -> None:
    migrated = False
    if not app_slugs():
        run_script(ROOT / "tools" / "migrate.py")
        migrated = True
    need_build = (
        force_build
        or migrated
        or not (DIST_DIR / "index.html").is_file()
        or not (REDIRECTS_DIR / "redirects.json").is_file()
    )
    if force_build and not (ROOT / "assets" / "icons").is_dir():
        run_script(ROOT / "tools" / "assets.py")
    if need_build:
        run_script(ROOT / "build.py")


# --- checks ---------------------------------------------------------------------------------------

def check_structure(apps: list[str]) -> None:
    group = "structure"
    for slug in REQUIRED_APPS:
        if slug not in apps:
            fail(group, f"app {slug} is missing from content/")

    for slug in apps:
        meta_path = CONTENT_DIR / slug / "meta.json"
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            fail(group, f"{slug}: meta.json unreadable: {err}")
            continue
        for key in ("name", "developer", "contact"):
            if not str(meta.get(key, "")).strip():
                fail(group, f"{slug}: meta.json field '{key}' is missing or empty")
        for doc in DOCS:
            if not str(meta.get(doc, {}).get("updated", "")).strip():
                fail(group, f"{slug}: meta.json field '{doc}.updated' is missing or empty")
            if not (CONTENT_DIR / slug / f"{doc}.html").is_file():
                fail(group, f"{slug}: content/{slug}/{doc}.html is missing")
            if not (CONTENT_DIR / slug / f"{doc}.sha256").is_file():
                fail(group, f"{slug}: content/{slug}/{doc}.sha256 is missing")
            if not (DIST_DIR / slug / doc / "index.html").is_file():
                fail(group, f"dist/{slug}/{doc}/index.html is missing")
        if not (DIST_DIR / slug / "index.html").is_file():
            fail(group, f"dist/{slug}/index.html is missing")

    for name in ("index.html", "404.html", "CNAME", ".nojekyll", "robots.txt", "sitemap.xml", "assets/legal.css",
                 "assets/anlivio-logo.png", "assets/favicon-32x32.png", "assets/apple-touch-icon.png"):
        if not (DIST_DIR / name).is_file():
            fail(group, f"dist/{name} is missing")

    cname = DIST_DIR / "CNAME"
    if cname.is_file() and cname.read_text(encoding="utf-8").strip() != SITE_HOST:
        fail(group, f"dist/CNAME must contain exactly {SITE_HOST}")

    robots = DIST_DIR / "robots.txt"
    if robots.is_file() and f"Sitemap: {SITE}/sitemap.xml" not in robots.read_text(encoding="utf-8"):
        fail(group, "robots.txt does not point at the sitemap")

    sitemap = DIST_DIR / "sitemap.xml"
    if sitemap.is_file():
        try:
            tree = ET.parse(sitemap)
            listed = {(el.text or "").strip() for el in tree.iter() if el.tag.endswith("loc")}
        except ET.ParseError as err:
            fail(group, f"sitemap.xml is not valid XML: {err}")
            listed = set()
        expected = {f"{SITE}/"}
        for slug in apps:
            expected.add(f"{SITE}/{slug}/")
            expected.update(f"{SITE}/{slug}/{doc}/" for doc in DOCS)
        for url in sorted(expected - listed):
            fail(group, f"sitemap.xml does not list {url}")

    for path in html_files():
        info = parse_page(path)
        url = url_of(path)
        if not info.lang.strip():
            fail(group, f"{url}: <html> has no lang attribute")
        if not info.title.strip():
            fail(group, f"{url}: no <title>")
        if not info.canonical:
            fail(group, f"{url}: no canonical link")
        elif url != "/404.html" and info.canonical != f"{SITE}{url}":
            fail(group, f"{url}: canonical is {info.canonical}, expected {SITE}{url}")
        if not info.description.strip():
            fail(group, f"{url}: no meta description")
        for tag in ("header", "main", "footer"):
            if tag not in info.tags:
                fail(group, f"{url}: no <{tag}> landmark")
        if "skip-link" not in info.classes:
            fail(group, f"{url}: no skip link")
        if not info.classes & PAGE_KINDS:
            fail(group, f"{url}: <body> has no page-kind class ({', '.join(sorted(PAGE_KINDS))})")
        if "nav" not in info.tags or "site-nav" not in info.classes or "footer-nav" not in info.classes:
            fail(group, f"{url}: header or footer navigation is missing")
        if url.count("/") == 3 and url.endswith(("/privacy/", "/terms/")):  # a document page
            for needed in ("doc-switch", "crumbs", "appbar"):
                if needed not in info.classes:
                    fail(group, f"{url}: document page has no .{needed}")


def check_links() -> None:
    group = "links"
    for path in html_files():
        info = parse_page(path)
        page_url = url_of(path)
        refs = ([("a", h) for h in info.anchors] + [("link", h) for h in info.local_refs]
                + [("img", h) for h in info.srcs])
        for kind, href in refs:
            if href.startswith(("mailto:", "tel:")):
                continue
            full = urljoin(SITE + page_url, href)
            parts = urlsplit(full)
            if parts.netloc != SITE_HOST:
                if kind in ("link", "img"):
                    fail(group, f"{page_url}: <{kind}> {href!r} points outside the site")
                continue  # an outbound anchor, e.g. a policy of a third party: allowed
            target = dist_target(parts.path)
            if target is None:
                fail(group, f"{page_url}: link {href!r} does not resolve inside dist/")
                continue
            if kind in ("link", "img") and parts.path.startswith("/assets/"):
                want = "v=" + hashlib.sha256(target.read_bytes()).hexdigest()[:8]
                if parts.query != want:
                    fail(group, f"{page_url}: <{kind}> {href!r} must carry ?{want} (first 8 hex of its sha256)")
            if parts.fragment and target.suffix == ".html":
                if parts.fragment not in parse_page(target).ids:
                    fail(group, f"{page_url}: link {href!r} points at a missing anchor")


def check_parity(apps: list[str]) -> None:
    group = "parity"
    for slug in apps:
        try:
            meta = json.loads((CONTENT_DIR / slug / "meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            fail(group, f"{slug}: meta.json unreadable")
            continue
        for doc in DOCS:
            sha_file = CONTENT_DIR / slug / f"{doc}.sha256"
            html_file = CONTENT_DIR / slug / f"{doc}.html"
            built_file = DIST_DIR / slug / doc / "index.html"
            if not sha_file.is_file() or not html_file.is_file() or not built_file.is_file():
                fail(group, f"{slug}/{doc}: fingerprint, content or built page is missing")
                continue
            expected = sha_file.read_text(encoding="utf-8").strip()
            if fingerprint(html_file.read_text(encoding="utf-8")) != expected:
                fail(group, f"{slug}/{doc}: content/{slug}/{doc}.html text no longer matches {sha_file.name}")
            try:
                inner = main_inner(built_file.read_text(encoding="utf-8"))
            except ValueError as err:
                fail(group, f"{slug}/{doc}: {err}")
                continue
            if fingerprint(inner) != expected:
                fail(group, f"{slug}/{doc}: built page text differs from the fingerprint of the old page")
            updated = str(meta.get(doc, {}).get("updated", ""))
            if updated and updated not in text_of(inner):
                fail(group, f"{slug}/{doc}: date {updated!r} from meta.json is not shown on the page")


def check_redirects(apps: list[str]) -> None:
    group = "redirects"
    json_file = REDIRECTS_DIR / "redirects.json"
    nginx_file = REDIRECTS_DIR / "nginx.conf.snippet"
    cf_file = REDIRECTS_DIR / "cloudflare-redirect-rules.md"
    for f in (json_file, nginx_file, cf_file):
        if not f.is_file():
            fail(group, f"redirects/{f.name} is missing")
    if failures and any(m.startswith("[redirects]") for m in failures):
        return

    data = json.loads(json_file.read_text(encoding="utf-8"))
    rows = data.get("redirects", [])
    if data.get("applied") is not False:
        fail(group, "redirects.json must say applied: false (nothing is applied by this repo)")
    if len(rows) != len(apps) * len(DOCS):
        fail(group, f"expected {len(apps) * len(DOCS)} redirects, found {len(rows)}")

    nginx = nginx_file.read_text(encoding="utf-8")
    cloudflare = cf_file.read_text(encoding="utf-8")
    if "NOT APPLIED" not in nginx:
        fail(group, "nginx.conf.snippet must be marked NOT APPLIED")

    seen = set()
    for row in rows:
        app, doc = row.get("app"), row.get("doc")
        seen.add((app, doc))
        want_from = f"https://{app}.anlivio.com/{doc}"
        want_to = f"{SITE}/{app}/{doc}/"
        if row.get("from") != want_from:
            fail(group, f"{app}/{doc}: from is {row.get('from')!r}, expected {want_from!r}")
        if row.get("to") != want_to:
            fail(group, f"{app}/{doc}: to is {row.get('to')!r}, expected {want_to!r}")
        if row.get("status") != 301:
            fail(group, f"{app}/{doc}: status must be 301")
        if dist_target(f"/{app}/{doc}/") is None:
            fail(group, f"{app}/{doc}: redirect target is not built in dist/")
        if f"return 301 {want_to};" not in nginx:
            fail(group, f"{app}/{doc}: nginx snippet has no 301 to {want_to}")
        if want_to not in cloudflare or f"{app}.anlivio.com" not in cloudflare:
            fail(group, f"{app}/{doc}: Cloudflare rules do not cover {want_from}")
    for app in apps:
        for doc in DOCS:
            if (app, doc) not in seen:
                fail(group, f"{app}/{doc}: no redirect entry")


EXTERNAL = re.compile(r"^\s*(https?:)?//", re.IGNORECASE)
FIXED_WIDTH = re.compile(r"(?<![\w-])width\s*:\s*([\d.]+)\s*(px|vw|%)?", re.IGNORECASE)


def check_offline() -> None:
    group = "offline"
    for path in html_files():
        info = parse_page(path)
        url = url_of(path)
        for value in info.resources + info.local_refs:
            if EXTERNAL.match(value):
                fail(group, f"{url}: external request {value!r}")
        if info.scripts:
            fail(group, f"{url}: contains a <script> (the site needs no JavaScript)")
        if "width=device-width" not in info.viewport:
            fail(group, f"{url}: viewport meta tag with width=device-width is missing")

    css_file = DIST_DIR / "assets" / "legal.css"
    if not css_file.is_file():
        fail(group, "dist/assets/legal.css is missing")
        return
    css = css_file.read_text(encoding="utf-8")
    if re.search(r"@import|url\(|https?:|//", css.replace("/*", "").replace("*/", "")):
        fail(group, "legal.css makes or mentions an external request (@import, url(), http:, //)")
    for match in FIXED_WIDTH.finditer(css):
        number, unit = float(match.group(1)), (match.group(2) or "").lower()
        if unit == "px":
            fail(group, f"legal.css has a fixed width: {match.group(0).strip()}")
        elif unit in ("%", "vw") and number > 100:
            fail(group, f"legal.css has a width over 100%: {match.group(0).strip()}")
    for needle, why in (
        ("prefers-color-scheme: dark", "dark mode"),
        ("@media print", "print styles"),
        ("@media (min-width", "responsive breakpoints"),
        (".skip-link", "skip link"),
        ("prefers-reduced-motion", "reduced-motion rules"),
        (":focus-visible", "visible focus style"),
    ):
        if needle not in css:
            fail(group, f"legal.css has no {why} ({needle})")


def _join(*parts: str) -> str:
    """Build a pattern from pieces so this file does not contain the forbidden words itself."""
    return "".join(parts)


# (label, compiled pattern). Case-insensitive. The public contact address is not listed here.
PUBLIC_FORBIDDEN = (
    ("local path", re.compile(_join("/Us", "ers/"), re.IGNORECASE)),
    ("private identity", re.compile(_join("ali", "tmanskyi"), re.IGNORECASE)),
    ("private e-mail", re.compile(_join("litmanskyi", "@gm", "ail.com"), re.IGNORECASE)),
    ("IPv4 address", re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])")),
    ("internal infrastructure word", re.compile(_join("dop", "pler"), re.IGNORECASE)),
    ("internal infrastructure word", re.compile(_join("light", "sail"), re.IGNORECASE)),
)
PUBLIC_SKIP_DIRS = {".git", "node_modules", ".build", "__pycache__"}
PUBLIC_BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".woff", ".woff2", ".ttf", ".pdf", ".pyc", ".zip"}


def check_public() -> None:
    """No private paths, identity, internal infrastructure words or REFERENCES.md in the repo."""
    group = "public"
    if (ROOT / "docs" / "REFERENCES.md").exists():
        fail(group, "docs/REFERENCES.md must not exist (internal checklist)")
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT)
        if any(part in PUBLIC_SKIP_DIRS for part in rel.parts) or not path.is_file():
            continue
        if path.suffix.lower() in PUBLIC_BINARY_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binary or unreadable: not a text file
        for number, line in enumerate(text.splitlines(), start=1):
            for label, pattern in PUBLIC_FORBIDDEN:
                if pattern.search(line):
                    fail(group, f"{rel.as_posix()}:{number}: {label}")


# --- main -----------------------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--build", action="store_true", help="run build.py first, then every check")
    parser.add_argument("--parity", action="store_true", help="only the content-parity check")
    parser.add_argument("--redirects", action="store_true", help="only the redirect-artifact check")
    parser.add_argument("--offline", action="store_true", help="only the offline and CSS check")
    parser.add_argument("--public", action="store_true", help="only the public-safety check")
    args = parser.parse_args()

    if args.public and not (args.build or args.parity or args.redirects or args.offline):
        check_public()
        if failures:
            print(f"FAILED: {len(failures)} problem(s)")
            for message in failures:
                print("  " + message)
            return 1
        print("OK: public")
        return 0

    ensure_ready(force_build=args.build)
    apps = app_slugs()

    only = args.parity or args.redirects or args.offline or args.public
    run_all = args.build or not only
    groups: list[str] = []
    if run_all:
        check_structure(apps)
        check_links()
        groups += ["structure", "links"]
    if run_all or args.parity:
        check_parity(apps)
        groups.append("parity")
    if run_all or args.redirects:
        check_redirects(apps)
        groups.append("redirects")
    if run_all or args.offline:
        check_offline()
        groups.append("offline")
    if run_all or args.public:
        check_public()
        groups.append("public")

    if failures:
        print(f"FAILED: {len(failures)} problem(s)")
        for message in failures:
            print("  " + message)
        return 1
    print(f"OK: {', '.join(groups)} ({len(apps)} apps, {len(html_files())} pages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
