# Updating a document

Legal text is protected: `tools/verify.py --parity` fails when the text of a document differs from its
stored fingerprint, so a change cannot slip in by accident. Changing a document is three deliberate steps.

1. **Edit the content.** Change `content/<app>/privacy.html` or `terms.html`. Keep the HTML structure
   (headings with `id`s, links `../terms/` and `../privacy/`).
2. **Bump the "last updated" date** in the two places it lives, with the same wording:
   - in the document itself (for example the `Last modified` value near the top of the HTML), and
   - in `content/<app>/meta.json`, field `privacy.updated` or `terms.updated`.
   `verify.py` checks that the date from `meta.json` is shown on the page.
3. **Update the fingerprint deliberately:**
   ```bash
   python3 tools/fingerprint.py <app>
   ```
   Review `git diff content/<app>/` before committing: the `.sha256` change is the sign that the legal
   text changed on purpose.

Then:

```bash
python3 tools/verify.py --build
```

and push to `main`; the workflow checks and deploys.

Rules of thumb

- A pure formatting change (whitespace, class names, attribute order) needs no new fingerprint:
  parity compares text only.
- A new e-mail address, a changed word or a changed date does need one.
- Only change the wording when the Producer has approved it. If the wording changes, tell the users as
  the document says it will (for example by the app's update notes).
- Never edit the `.sha256` files by hand and never re-run `tools/migrate.py` to "fix" a failure: the
  migration is a one-time copy of the old pages and would overwrite your edits.
