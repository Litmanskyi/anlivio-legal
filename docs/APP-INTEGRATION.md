# Using these legal URLs in an app

URL scheme: `https://legal.anlivio.com/<app>/privacy/` and `https://legal.anlivio.com/<app>/terms/`
(always with the trailing slash).

Places in an app that reference its legal URLs:

- In-app Settings (or paywall) links to the Privacy Policy and Terms of Use.
- App Store Connect: the **Privacy Policy URL** field.
- App Store Connect: the **Terms of Use / EULA** field, or the link in the listing description.
- Store review notes and the app's marketing site footer.

Shipped app builds keep the URL they were built with. The old per-app URLs
(`https://<app>.anlivio.com/privacy` and `/terms`) keep working through the redirects described in
`redirects/` and `docs/SETUP.md`, so change a reference only when the next build or listing update
happens anyway. The App Store Connect URL fields apply immediately and need no new build.
