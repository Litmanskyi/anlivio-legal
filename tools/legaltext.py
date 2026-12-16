"""Shared helpers for the migration and the verifier (Python standard library only).

The legal-text fingerprint is defined in ONE place, here:

    fingerprint(html) = sha256 of text_of(html), then one line per href in links_of(html)
                        (document order), encoded as UTF-8

text_of() keeps the text nodes only (no tags, attributes or comments), puts one space at
every tag boundary and collapses all whitespace, so formatting changes never matter and any
change to the wording or a date does. links_of() adds the link targets (a changed mailto:
address or URL changes the fingerprint); the old "/privacy" and the new "../privacy/" count
as the same target. Styling, bold and other markup are NOT covered.
"""

from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content"
DIST_DIR = ROOT / "dist"

SITE = "https://legal.anlivio.com"
DOCS = ("privacy", "terms")
DOC_TITLES = {"privacy": "Privacy Policy", "terms": "Terms of Use"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hrefs: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def _collect_href(self, attrs: list) -> None:
        for name, value in attrs:
            if name == "href" and value is not None:
                self.hrefs.append(_canonical_href(value))

    def handle_starttag(self, tag: str, attrs: list) -> None:
        self.parts.append(" ")
        self._collect_href(attrs)

    def handle_endtag(self, tag: str) -> None:
        self.parts.append(" ")

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        self.parts.append(" ")
        self._collect_href(attrs)


# The apps linked to their other document as "/privacy" or "/terms"; on this site the same link is
# "../privacy/" or "../terms/". Both spell the same target, so both get one canonical form.
_INTERNAL_DOC_LINK = re.compile(r"^(?:/|\.\./)(privacy|terms)/?(#.*)?$")


def _canonical_href(href: str) -> str:
    match = _INTERNAL_DOC_LINK.match(href.strip())
    if match is None:
        return href.strip()
    return f"doc:{match.group(1)}{match.group(2) or ''}"


def text_of(html: str) -> str:
    """Whitespace-normalised text of an HTML fragment."""
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return " ".join("".join(parser.parts).split())


def links_of(html: str) -> list[str]:
    """Link targets (href values) in document order; internal document links in canonical form."""
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return parser.hrefs


def fingerprint(html: str) -> str:
    """sha256 over the visible text, then one line per link target in document order."""
    payload = "\n".join([text_of(html), *links_of(html)])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def main_inner(page_html: str) -> str:
    """The inside of the page's <main> element (the legal document itself)."""
    match = re.search(r"<main\b[^>]*>(.*)</main>", page_html, re.DOTALL)
    if match is None:
        raise ValueError("page has no <main> element")
    return match.group(1)


def app_slugs() -> list[str]:
    """Apps are the folders of content/ that hold a meta.json."""
    if not CONTENT_DIR.is_dir():
        return []
    return sorted(p.name for p in CONTENT_DIR.iterdir() if (p / "meta.json").is_file())
