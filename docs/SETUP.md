# Setup: steps for the Producer

Everything here is manual and happens outside this repo. Nothing has been applied yet.

## 1. Push the repo

The repo `Litmanskyi/anlivio-legal` exists (remote `git@github.com:Litmanskyi/anlivio-legal.git`) and
is empty. Commit and push the contents to `main`. The first push runs the workflow; its deploy job
will only work after step 2.

## 2. GitHub Pages

1. GitHub: repo **Settings > Pages**.
2. **Build and deployment > Source: GitHub Actions** (not "Deploy from a branch").
3. Re-run the workflow (**Actions > Pages > Run workflow**) if the first run failed because Pages was off.
4. After the first successful deploy, **Custom domain**: enter `legal.anlivio.com` and save. (The
   workflow also publishes `dist/CNAME`, which holds the same name.)
5. Wait for the certificate (the DNS check must pass first, step 3), then tick **Enforce HTTPS**.

## 3. Cloudflare DNS

1. Cloudflare dashboard > zone `anlivio.com` > **DNS > Records > Add record**.
2. Type `CNAME`, name `legal`, target `litmanskyi.github.io`.
3. Proxy status **DNS only (grey cloud)**. GitHub must see the DNS record itself to issue the
   certificate; a proxied (orange) record blocks it.
4. When GitHub says the certificate is ready and **Enforce HTTPS** is ticked, you may turn the proxy on
   (orange cloud) if you want Cloudflare in front. Then set **SSL/TLS > Overview** to **Full**
   (never Flexible: it causes redirect loops with GitHub Pages).
5. Check: `https://legal.anlivio.com/atlume/privacy/` shows the policy, and `.../does-not-exist` shows
   the 404 page.

## 4. Staged redirect cut-over

Do this only after checking every one of the 12 new URLs in a browser, and the text against the old
pages. The old pages stay up until you do this, so you can stop at any stage.

Files: `redirects/nginx.conf.snippet`, `redirects/cloudflare-redirect-rules.md`, `redirects/redirects.json`.

**Stage 1: one app.** Pick a low-risk app (for example `oops` or `greekverse`).
- nginx route: copy that app's two `location` blocks from `redirects/nginx.conf.snippet` into the
  `listen 443 ssl` `server` block for its host in the nginx config of the old site host, above
  `location /`. Not the port-80 block of the same host: it redirects to HTTPS first, so blocks
  pasted there are never reached. The old rondo blocks are in that same file. Validate the config
  (`nginx -t`) and deploy it as usual.
- Or Cloudflare route: add that app's rule from `redirects/cloudflare-redirect-rules.md`.
  Use one route per host, not both.
- Test: `curl -sI https://oops.anlivio.com/privacy` shows `301` and
  `location: https://legal.anlivio.com/oops/privacy/`; same for `/terms`.

**Stage 2: all apps.** Repeat for the other six. Cloudflare Free allows a limited number of
Single Redirect rules, so the file gives 7 per-app rules (see its "Rule limit" section).

**Stage 3: update the references** described in `docs/APP-INTEGRATION.md` (App Store Connect fields first, they
need no build), then the apps' own code with their next releases. Shipped builds keep working via the
redirects.

The old pages in each app's web build can be removed later; that is a separate change in each app repo.

## 5. Rollback

- A redirect is wrong or the new site is down: remove the app's `location` blocks (or disable the
  Cloudflare rule) and redeploy / save. The old pages answer again at once: they were never touched.
- A bad content change: revert the commit on `main`; the workflow redeploys the previous site. (In
  Pages, **Actions > earlier successful run > Re-run** also works.)
- Browsers cache a 301 for a long time. During stage 1 you may prefer a `302` first: change `301` to
  `302` in the snippet or rule, check, then switch to `301`.
- To drop the custom domain: remove it under **Settings > Pages** and delete the `legal` DNS record.
