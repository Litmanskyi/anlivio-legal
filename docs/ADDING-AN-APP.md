# Adding a new app

You need the app's slug (lowercase, letters and digits, e.g. `newapp`), its display name and the final
HTML of its Privacy Policy and Terms of Use.

1. Copy an existing folder as a starting point:
   `cp -r content/rondo content/newapp`
2. Edit `content/newapp/meta.json`. All of these are required:
   ```json
   {
     "app": "newapp",
     "name": "Newapp",
     "developer": "Anton Litmanskyi",
     "contact": "anliviocorp@gmail.com",
     "privacy": { "title": "Privacy Policy", "updated": "1 January 2027" },
     "terms":   { "title": "Terms of Use",   "updated": "1 January 2027" }
   }
   ```
   `lede` and `summaries` inside `privacy` / `terms` are optional notes (the text itself lives in the
   HTML files). The `updated` dates must also appear in the document text.
3. Replace `content/newapp/privacy.html` and `terms.html` with the app's documents. They are HTML
   fragments (no `<html>`, `<head>` or `<body>`). Keep one `<h1>`, use `<h2>` for sections, give each
   section an `id` if the document has a table of contents, and link the two documents to each other
   with `../terms/` and `../privacy/`. No inline styles, scripts or external images.
4. Compute the fingerprints (this is a deliberate act, see `docs/UPDATING-A-DOCUMENT.md`):
   ```bash
   python3 tools/fingerprint.py newapp
   ```
   This rewrites `content/newapp/privacy.sha256` and `terms.sha256`.
5. Build and verify:
   ```bash
   python3 build.py
   python3 tools/verify.py --build
   ```
   `build.py` discovers the app from `content/newapp/meta.json`; nothing else needs registering.
   It also regenerates `redirects/`, which now include `https://newapp.anlivio.com/privacy` and `/terms`.
   (Only needed if the app really has a `newapp.anlivio.com` site that must redirect.)
6. Preview: `python3 -m http.server 8000 --directory dist`, open `http://localhost:8000/newapp/privacy/`.
7. Commit `content/newapp/` and the regenerated `redirects/`, then push to `main`. The workflow checks
   and deploys. Point the app and App Store Connect at
   `https://legal.anlivio.com/newapp/privacy/` and `/terms/` (see `docs/APP-INTEGRATION.md` for the places).

Note: `tools/verify.py` lists the 7 original apps as required. A new app only adds to them.
