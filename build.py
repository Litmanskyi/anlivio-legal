#!/usr/bin/env python3
"""Build the legal site: content/ + templates/page.html + assets/ -> dist/.

    python3 build.py

Python standard library only. It also regenerates the (never applied) redirect artifacts in
redirects/. Output layout:

    dist/index.html                    index of apps
    dist/<app>/index.html              the two documents of one app
    dist/<app>/privacy/index.html      Privacy Policy
    dist/<app>/terms/index.html        Terms of Use
    dist/404.html  dist/CNAME  dist/.nojekyll  dist/robots.txt  dist/sitemap.xml
    dist/assets/                       legal.css, logo, favicons, icons/ (copied from assets/)

Icons, logo and favicons come from tools/assets.py, which this script runs when assets/ lacks them.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))

from legaltext import DOC_TITLES, DOCS, SITE, app_slugs  # noqa: E402

CONTENT_DIR = ROOT / "content"
DIST_DIR = ROOT / "dist"
REDIRECTS_DIR = ROOT / "redirects"
TEMPLATE = ROOT / "templates" / "page.html"
ASSETS_DIR = ROOT / "assets"
ICONS_DIR = ASSETS_DIR / "icons"
DOMAIN = "legal.anlivio.com"
SITE_CONTACT = "anliviocorp@gmail.com"
OLD_HOST = "{app}.anlivio.com"


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def fill(template: str, values: dict[str, str]) -> str:
    """Replace {{key}} placeholders in a single pass (so inserted text is never re-scanned)."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], template)


@lru_cache(maxsize=None)
def _digest(rel: str) -> str:
    """First 8 hex characters of the sha256 of assets/<rel>."""
    source = ASSETS_DIR / rel
    if not source.is_file():
        raise SystemExit(f"missing file: assets/{rel} (run tools/assets.py)")
    return hashlib.sha256(source.read_bytes()).hexdigest()[:8]


def url(rel: str, root: str) -> str:
    """URL of assets/<rel> relative to the site root, with its ?v= digest."""
    return f"{root}assets/{rel}?v={_digest(rel)}"


def load_apps() -> list[dict]:
    apps = []
    for slug in app_slugs():
        meta = json.loads((CONTENT_DIR / slug / "meta.json").read_text(encoding="utf-8"))
        meta["slug"] = slug
        meta["html"] = {doc: (CONTENT_DIR / slug / f"{doc}.html").read_text(encoding="utf-8") for doc in DOCS}
        apps.append(meta)
    if not apps:
        raise SystemExit("content/ has no apps: run tools/migrate.py first")
    return apps


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def page(template: str, *, title: str, description: str, canonical: str, root: str, body: str,
         page_kind: str, appbar: str = "", footer_nav: str = "", current_home: str = "",
         robots: str = "index,follow", main_class: str = "page-main") -> str:
    return fill(
        template,
        {
            "title": esc(title),
            "description": esc(description),
            "canonical": esc(canonical),
            "robots": robots,
            "root": root,
            "css_url": url("legal.css", root),
            "favicon_url": url("favicon-32x32.png", root),
            "touch_icon_url": url("apple-touch-icon.png", root),
            "logo_url": url("anlivio-logo.png", root),
            "home": root or "./",
            "page_kind": page_kind,
            "appbar": appbar,
            "footer_nav": footer_nav,
            "current_home": current_home,
            "main_class": main_class,
            "body": body,
        },
    )


# --- small building blocks -----------------------------------------------------------------------

SVG_OPEN = ('<svg class="glyph" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">')
GLYPHS = {
    "privacy": '<path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/>',
    "terms": '<path d="M7 3h7l4 4v14H7z"/><path d="M14 3v4h4M9.5 12h5M9.5 16h5"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
}
CURRENT = ' aria-current="page"'


def glyph(name: str) -> str:
    return f"{SVG_OPEN}{GLYPHS[name]}</svg>"


def icon_file(slug: str) -> str | None:
    """File name (in assets/icons/) of the app's icon, or None when the app has no icon file."""
    for suffix in (".webp", ".png"):
        if (ICONS_DIR / f"{slug}{suffix}").is_file():
            return f"{slug}{suffix}"
    return None


def app_icon(app: dict, root: str) -> str:
    """The app's icon image, or a generated monogram when there is no icon file. Size: CSS --icon."""
    file = icon_file(app["slug"])
    if file is None:
        initial = esc((app["name"].strip() or "?")[0].upper())
        return f'<span class="app-icon app-icon-mono" aria-hidden="true">{initial}</span>'
    return f'<img class="app-icon" src="{url(f"icons/{file}", root)}" alt="" decoding="async">'


def crumb_nav(items: list[tuple[str | None, str]]) -> str:
    """Breadcrumb trail; the item without a link is the current page."""
    parts = []
    for href, label in items:
        if href is None:
            parts.append(f'<li><span aria-current="page">{esc(label)}</span></li>')
        else:
            parts.append(f'<li><a href="{href}">{esc(label)}</a></li>')
    return f'<nav class="crumbs" aria-label="Breadcrumb"><ol>{"".join(parts)}</ol></nav>'


def appbar_html(crumbs: str, identity: str = "", switch: str = "", print_url: str = "") -> str:
    row = f'<div class="appbar-row">{identity}{switch}</div>' if identity else ""
    printed = f'<p class="print-url">{esc(print_url)}</p>' if print_url else ""
    return f'<div class="appbar"><div class="appbar-inner">{crumbs}{row}{printed}</div></div>'


def footer_nav_html(home: str, root: str, slug: str | None = None, current_doc: str | None = None,
                    all_apps_current: bool = False) -> str:
    """Footer links: All apps, the current app's two documents, the contact e-mail."""
    items = [f'<li><a href="{home}"{CURRENT if all_apps_current else ""}>All apps</a></li>']
    if slug:
        for doc in DOCS:
            mark = CURRENT if doc == current_doc else ""
            items.append(f'<li><a href="{root}{slug}/{doc}/"{mark}>{DOC_TITLES[doc]}</a></li>')
    items.append(f'<li><a href="mailto:{SITE_CONTACT}">{SITE_CONTACT}</a></li>')
    return f'<ul>{"".join(items)}</ul>'


def ensure_assets() -> None:
    """Run tools/assets.py when the copied icons, logo or favicons are not there yet."""
    needed = [ICONS_DIR, ASSETS_DIR / "anlivio-logo.png", ASSETS_DIR / "favicon-32x32.png",
              ASSETS_DIR / "apple-touch-icon.png"]
    if all(p.exists() for p in needed):
        return
    print("assets/ is incomplete: running tools/assets.py ...", flush=True)
    result = subprocess.run([sys.executable, str(ROOT / "tools" / "assets.py")], cwd=str(ROOT))
    if result.returncode != 0:
        raise SystemExit(f"tools/assets.py failed with exit code {result.returncode}")


def build_site(apps: list[dict], template: str) -> list[str]:
    """Write dist/ and return the list of page URL paths (for the sitemap)."""
    urls = ["/"]

    # index of apps
    items = []
    for app in apps:
        s = app["slug"]
        items.append(
            f'<li class="app-card"><div class="app-card-head">{app_icon(app, "")}'
            f'<h2><a href="{s}/">{esc(app["name"])}</a></h2></div>'
            f'<div class="app-card-docs"><a class="doc-chip" href="{s}/privacy/">{glyph("privacy")}Privacy Policy</a>'
            f'<a class="doc-chip" href="{s}/terms/">{glyph("terms")}Terms of Use</a></div></li>'
        )
    body = (
        '<div class="page">\n<div class="hero">\n'
        '<p class="hero-badge"><span class="hero-dot" aria-hidden="true"></span>Anlivio Legal</p>\n'
        '<h1>Legal <span class="grad-text">documents</span></h1>\n'
        '<p class="hero-lede">Privacy Policy and Terms of Use of the apps made by Anlivio. Choose an app.</p>\n'
        f'</div>\n<ul class="app-grid">\n{chr(10).join(items)}\n</ul>\n</div>'
    )
    write(DIST_DIR / "index.html", page(
        template, title="Anlivio Legal | Privacy Policy and Terms of Use",
        description="Privacy Policy and Terms of Use of the Anlivio apps.",
        canonical=f"{SITE}/", root="", body=body, page_kind="is-index", current_home=CURRENT,
        footer_nav=footer_nav_html("./", "", all_apps_current=True)))

    for app in apps:
        s, name = app["slug"], app["name"]

        # app page
        urls.append(f"/{s}/")
        cards = "".join(
            f'<li><a class="doc-card" href="{doc}/"><span class="doc-glyph">{glyph(doc)}</span>'
            f'<span class="doc-card-text"><span class="doc-card-title">{DOC_TITLES[doc]}</span>'
            f'<span class="doc-card-date">Last modified: {esc(app[doc]["updated"])}</span></span>'
            f'<span class="doc-arrow">{glyph("arrow")}</span></a></li>'
            for doc in DOCS
        )
        body = (
            f'<div class="page">\n<div class="app-hero">{app_icon(app, "../")}<div class="app-hero-text">'
            f'<h1>{esc(name)}</h1>\n'
            f"<p>Legal documents for {esc(name)}, an app by {esc(app['developer'])}.</p></div></div>\n"
            f'<ul class="doc-cards">{cards}</ul>\n</div>'
        )
        write(DIST_DIR / s / "index.html", page(
            template, title=f"{name} | Anlivio Legal",
            description=f"Privacy Policy and Terms of Use of {name}.",
            canonical=f"{SITE}/{s}/", root="../", body=body, page_kind="is-app",
            appbar=appbar_html(crumb_nav([("../", "All apps"), (None, name)])),
            footer_nav=footer_nav_html("../", "../", slug=s)))

        # documents: <main> holds exactly the fragment
        for doc in DOCS:
            urls.append(f"/{s}/{doc}/")
            identity = (
                f'<a class="appbar-id" href="../">{app_icon(app, "../../")}'
                f'<span class="appbar-name"><strong>{esc(name)}</strong>'
                f'<small>by {esc(app["developer"])}</small></span></a>'
            )
            switch = '<nav class="doc-switch" aria-label="Documents">' + "".join(
                f'<a href="../{d}/"{CURRENT if d == doc else ""}>{DOC_TITLES[d]}</a>' for d in DOCS
            ) + "</nav>"
            write(DIST_DIR / s / doc / "index.html", page(
                template, title=f"{DOC_TITLES[doc]} | {name} | Anlivio Legal",
                description=f"{DOC_TITLES[doc]} of {name}, an app by {app['developer']}. Last modified {app[doc]['updated']}.",
                canonical=f"{SITE}/{s}/{doc}/", root="../../", body=app["html"][doc].strip(),
                main_class="doc", page_kind="is-doc",
                appbar=appbar_html(
                    crumb_nav([("../../", "All apps"), ("../", name), (None, DOC_TITLES[doc])]),
                    identity, switch, f"{SITE}/{s}/{doc}/"),
                footer_nav=footer_nav_html("../../", "../../", slug=s, current_doc=doc)))

    # 404 (served for any unknown URL, so every link here is root-absolute)
    body = (
        '<div class="page notfound">\n<p class="nf-code" aria-hidden="true">404</p>\n<h1>Page not found</h1>\n'
        "<p>This page does not exist. Find the document you are looking for in the "
        '<a href="/">list of apps</a>.</p>\n<p><a class="btn" href="/">All apps</a></p>\n</div>'
    )
    write(DIST_DIR / "404.html", page(
        template, title="Page not found | Anlivio Legal", description="Page not found.",
        canonical=f"{SITE}/404.html", root="/", body=body, robots="noindex", page_kind="is-notfound",
        footer_nav=footer_nav_html("/", "/")))
    return urls


def write_static(urls: list[str]) -> None:
    write(DIST_DIR / "CNAME", DOMAIN + "\n")
    write(DIST_DIR / ".nojekyll", "")
    write(DIST_DIR / "robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
    entries = "".join(f"  <url><loc>{SITE}{u}</loc></url>\n" for u in urls)
    write(DIST_DIR / "sitemap.xml",
          '<?xml version="1.0" encoding="UTF-8"?>\n'
          f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{entries}</urlset>\n')
    # the stylesheet, logo, favicons and icons
    shutil.copytree(ASSETS_DIR, DIST_DIR / "assets", dirs_exist_ok=True)


# --- redirect artifacts: generated, never applied -------------------------------------------------

def redirect_rows(apps: list[dict]) -> list[dict]:
    rows = []
    for app in apps:
        for doc in DOCS:
            rows.append({
                "app": app["slug"],
                "doc": doc,
                "from": f"https://{OLD_HOST.format(app=app['slug'])}/{doc}",
                "to": f"{SITE}/{app['slug']}/{doc}/",
                "status": 301,
            })
    return rows


def write_redirects(apps: list[dict]) -> None:
    rows = redirect_rows(apps)
    write(REDIRECTS_DIR / "redirects.json", json.dumps(
        {"generatedBy": "build.py", "applied": False, "target": SITE, "redirects": rows}, indent=2) + "\n")

    nginx = [
        "# GENERATED by build.py from content/. NOT APPLIED to any host.",
        "# For each app, paste its two location blocks into the `listen 443 ssl` server block whose",
        "# server_name is that app's host, above the existing `location /`. (The port-80 block of",
        "# the same host redirects to HTTPS first, so blocks pasted there would never be reached.)",
        "# The old rondo blocks are in the nginx config of the old site host. 301 = permanent.",
        "# Old URLs keep working in shipped app binaries because of these redirects.",
        "",
    ]
    for app in apps:
        s = app["slug"]
        nginx.append(f"# ---- {OLD_HOST.format(app=s)} ----")
        for doc in DOCS:
            target = f"{SITE}/{s}/{doc}/"
            nginx.append(f"location = /{doc} {{ return 301 {target}; }}")
            nginx.append(f"location = /{doc}/ {{ return 301 {target}; }}")
        nginx.append("")
    write(REDIRECTS_DIR / "nginx.conf.snippet", "\n".join(nginx))

    md = [
        "# Cloudflare Single Redirect rules (generated, NOT applied)",
        "",
        "Generated by `build.py`. Create these in the Cloudflare dashboard for the `anlivio.com` zone:",
        "Rules > Redirect Rules > Create rule > Single Redirects. Use them instead of (or together with)",
        "the nginx snippet, depending on where you cut over (see `docs/SETUP.md`).",
        "",
        "## Rule limit",
        "",
        "The Free plan allows only a small number of Single Redirect rules per zone (10 when this was",
        "written; check the current Cloudflare limits page). 12 static rules (6 apps x 2 documents) do",
        "not fit, so Option A below uses one dynamic rule per app (6 rules). Option B lists the 12",
        "static rules for plans with a higher limit.",
        "",
        "## Option A: 6 rules, one per app (fits the Free plan)",
        "",
        "Type: Dynamic, status 301, preserve query string off. The URL is built from the path, so",
        "`/privacy` becomes `<root>/<app>/privacy/`.",
        "",
        "| Rule name | When incoming requests match (custom filter expression) | Then: dynamic redirect expression | Status |",
        "|---|---|---|---|",
    ]
    for app in apps:
        s = app["slug"]
        md.append(
            f'| legal-{s} | `(http.host eq "{OLD_HOST.format(app=s)}" and http.request.uri.path in {{"/privacy" "/terms"}})` '
            f'| `concat("{SITE}/{s}", http.request.uri.path, "/")` | 301 |'
        )
    md += [
        "",
        "Paths with a trailing slash (`/privacy/`) are not matched by Option A; nginx on the origin",
        "or the 12-rule option covers them if any app links that form.",
        "",
        "## Option B: 12 static rules",
        "",
        "Type: Static, status 301.",
        "",
        "| # | From (exact URL) | To | Status |",
        "|---|---|---|---|",
    ]
    for i, row in enumerate(rows, 1):
        md.append(f"| {i} | `{row['from']}` | `{row['to']}` | 301 |")
    md += [
        "",
        "Expression for each static rule: `(http.host eq \"<host>\" and http.request.uri.path eq \"/<doc>\")`.",
        "",
    ]
    write(REDIRECTS_DIR / "cloudflare-redirect-rules.md", "\n".join(md))


def main() -> int:
    ensure_assets()
    apps = load_apps()
    template = TEMPLATE.read_text(encoding="utf-8")
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    urls = build_site(apps, template)
    write_static(urls)
    write_redirects(apps)
    print(f"built {len(apps)} apps, {len(urls)} pages -> {DIST_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
