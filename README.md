# Toolhack AI website

Static AI tools hub for the Toolhack AI channel, served by GitHub Pages from `main` (root):
https://dilshan1dilip.github.io/toolhack-ai-site/

- `data/tools.json` – tool list, written by the Toolhack AI pipeline after each upload (don't hand-edit unless fixing data)
- `scripts/build.py` – generates every page (standard library only): home, `/tools/`, `/tools/<slug>/`,
  `/tools/category/<cat>/`, `/about/`, `/terms/`, `/privacy.html`, `404.html`, `sitemap.xml`, `robots.txt`
- `assets/` – stylesheet, logo, favicon, share image
- `.github/workflows/build.yml` – rebuilds and commits the pages when data or templates change, and every hour
  (video links appear once each video's go-live time passes)

Each tool page links onward: related tools (same category and shared tags first, then the newest), previous/next
tool, its category and the full directory. `feed.xml` is an Atom feed of the newest tools.
Outbound links: only `http(s)` URLs are rendered; a tool flagged `"affiliate": true` in `data/tools.json` gets
`rel="sponsored nofollow"`, an "Affiliate link" note beside the button and the disclosure box. Nothing else is needed
when an affiliate programme is approved later.

`/privacy.html` and the home page are the Google OAuth app's branding URLs: keep both paths.
Generated HTML is committed; edit `scripts/build.py`, not the HTML.

## Search engines

- **Google:** add the property `https://dilshan1dilip.github.io/toolhack-ai-site/` in Search Console (URL prefix),
  choose the "HTML tag" method, and save the code as the repo variable `GOOGLE_SITE_VERIFICATION`
  (Settings → Secrets and variables → Actions → Variables). Run **Build site**, click Verify, then submit `sitemap.xml`.
  `BING_SITE_VERIFICATION` works the same way for Bing Webmaster Tools.
- **IndexNow:** after each build that changes pages, `scripts/indexnow.py` tells Bing and other IndexNow engines
  which URLs changed. The key in `scripts/build.py` is public by design and matches `<key>.txt` at the site root.
- **Tool pages:** "<Tool> Review" titles, a dated `Article` block, `key_points` and `faq` from `data/tools.json`
  when present (`FAQPage` data is added with them).

## Moving to a custom domain later

The site stays on `dilshan1dilip.github.io/toolhack-ai-site` until there's a domain worth owning (AdSense needs one).
Switching is a settings change, not a rebuild of the generator:

1. Buy the domain, then verify it for GitHub Pages (GitHub → Settings → Pages → verified domains: add the `TXT` record it shows).
2. DNS for `www.<domain>`: `CNAME` → `dilshan1dilip.github.io`. Apex `<domain>`: `A` 185.199.108.153, .109.153,
   .110.153, .111.153 (and `AAAA` 2606:50c0:8000::153, 8001::153, 8002::153, 8003::153).
3. Repo → Settings → Secrets and variables → Actions → Variables: `SITE_BASE` = `https://www.<domain>`.
4. Repo → Settings → Pages → Custom domain: `www.<domain>` (this commits a `CNAME` file), wait for the DNS check,
   then tick **Enforce HTTPS** once the certificate is issued.
5. Run **Build site** (workflow_dispatch) so links, canonical URLs, sitemap and JSON-LD use the new base.
6. Google Auth Platform → Branding: home `https://www.<domain>/`, privacy `https://www.<domain>/privacy.html`,
   authorised domain `<domain>` (verify it in Search Console first). The pipeline's existing YouTube token keeps working.
7. Update the site URL in YouTube Studio → Links, the Facebook Page links, and the pipeline's link-checker User-Agent
   (`toolhack/links.py`). GitHub redirects the old github.io URLs to the custom domain.
