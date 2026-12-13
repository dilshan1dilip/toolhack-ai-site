# Toolhack AI website

Static AI tools hub for the Toolhack AI channel, served by GitHub Pages from `main` (root):
https://dilshan1dilip.github.io/toolhack-ai-site/

- `data/tools.json` – tool list, written by the Toolhack AI pipeline after each upload (don't hand-edit unless fixing data)
- `scripts/build.py` – generates every page (standard library only): home, `/tools/`, `/tools/<slug>/`,
  `/tools/category/<cat>/`, `/about/`, `/terms/`, `/privacy.html`, `404.html`, `sitemap.xml`, `robots.txt`
- `assets/` – stylesheet, logo, favicon, share image
- `.github/workflows/build.yml` – rebuilds and commits the pages when data or templates change, and every 3 hours
  (video links appear once each video's go-live time passes)

`/privacy.html` and the home page are the Google OAuth app's branding URLs: keep both paths.
Generated HTML is committed; edit `scripts/build.py`, not the HTML.
