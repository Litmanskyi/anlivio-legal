# anlivio-legal

The Privacy Policy and Terms of Use of the Anlivio apps, as a static site served on GitHub Pages at
**https://legal.anlivio.com**. No runtime framework and no JavaScript: a Python standard-library script
turns `content/` into plain HTML in `dist/`.

Apps today: atlume, backtalk, greekverse, iaso, oops, rondo.

## URL convention

| URL | Page |
|---|---|
| `/` | index of apps |
| `/<app>/` | the two documents of one app |
| `/<app>/privacy/` | Privacy Policy |
| `/<app>/terms/` | Terms of Use |

Always with a trailing slash. The old URLs `https://<app>.anlivio.com/privacy` and `/terms` are meant to
redirect (301) to these; see `redirects/` and `docs/SETUP.md`.

## Structure

```
content/<app>/privacy.html     body of the document (HTML fragment, no <html>/<body>)
content/<app>/terms.html
content/<app>/meta.json        app name, developer, contact, "last updated" dates, lede, summary cards
content/<app>/privacy.sha256   fingerprint of the legal text (see "Parity" below)
content/<app>/terms.sha256
templates/page.html            the one shared page template
assets/legal.css               the one shared stylesheet (one Anlivio look for every app; responsive, light/dark, print)
assets/icons/, anlivio-logo.png, favicon-32x32.png, apple-touch-icon.png
                               copied by tools/assets.py from the Pantheon checkout (committed)
tools/assets.py                copies those files; set PANTHEON_BACKEND, default: pantheon_backend next to this repo
build.py                       content/ + template + assets -> dist/ (stdlib only); also writes redirects/
tools/verify.py                every check (stdlib only)
tools/migrate.py               ONE-TIME migration from the apps' React pages (needs Node); already done
tools/migrate/                 the Node part of that migration (own package.json; not needed to build)
redirects/                     generated, NOT applied: nginx snippet, Cloudflare rules, JSON
docs/                          ADDING-AN-APP, UPDATING-A-DOCUMENT, SETUP, APP-INTEGRATION
.github/workflows/pages.yml    verify on every push and PR; deploy dist/ from main
```

`dist/` is generated and not committed.

## Build and preview locally

```bash
python3 build.py                         # writes dist/ and redirects/
python3 -m http.server 8000 --directory dist
# open http://localhost:8000/
```

Needs only Python 3.9 or newer. `build.py` runs `tools/assets.py` itself when `assets/icons/` is missing.

All apps share one design (system fonts, indigo accent, light and dark, print). Only the app name and
icon change; an app without an icon file in `assets/icons/` gets a generated monogram.

## Verify

```bash
python3 tools/verify.py --build          # build, then every check
python3 tools/verify.py --parity         # legal text unchanged versus the fingerprints
python3 tools/verify.py --redirects      # redirect artifacts cover every old URL
python3 tools/verify.py --offline        # no external requests; CSS is responsive, dark, printable
python3 tools/verify.py --public         # no local paths, private identity, internal infra words or IPs
```

It can be run from any folder (use the path to `tools/verify.py`). The checks: every app has both documents and its
`meta.json` fields; no external network references; internal links resolve inside `dist/`; the sitemap
lists every page; every page has a title, canonical link and `lang`; `CNAME` is correct.

### Parity (why legal text cannot change by accident)

`content/<app>/*.sha256` holds the SHA-256 of two things of the document as the old page rendered it
(made once by `tools/migrate.py`): its whitespace-normalised visible text, and the list of its link
targets (`href` values) in document order. `verify.py` recomputes it from both the content file and the
built page. Changing a word, a date, a link target or an e-mail address (visible text or `mailto:`
target) makes the check fail until the fingerprint is updated on purpose: see
`docs/UPDATING-A-DOCUMENT.md`. It does not cover styling, bold or other markup. The single definition
is `tools/legaltext.py`.

## Deployment

Pushing to `main` runs `.github/workflows/pages.yml`: it builds, runs `tools/verify.py`, and deploys
`dist/` with the official `actions/configure-pages`, `actions/upload-pages-artifact` and
`actions/deploy-pages`. Pull requests run the checks only. The one-time GitHub and Cloudflare setup is
in `docs/SETUP.md`.

## More

- `docs/ADDING-AN-APP.md`: add a new app
- `docs/UPDATING-A-DOCUMENT.md`: change a document and its date
- `docs/SETUP.md`: manual steps for the Producer, redirect cut-over and rollback
- `docs/APP-INTEGRATION.md`: where an app references its legal URLs
