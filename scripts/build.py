#!/usr/bin/env python3
"""Build the Toolhack AI static site from data/tools.json. Standard library only.

Writes (all at the repo root, served by GitHub Pages):
  index.html                     home: latest tools + what the channel is (and the pipeline note Google OAuth needs)
  tools/index.html               AI tools directory with a small client-side search
  tools/<slug>/index.html        one page per tool
  tools/category/<cat>/index.html
  about/, terms/, privacy.html (URL kept for Google OAuth branding), 404.html, sitemap.xml, robots.txt, feed.xml

Run: python scripts/build.py            (SITE_BASE / BUILD_NOW env vars override the base URL and "now")
Video links appear only once a video's go-live time has passed, so the scheduled site build reveals them.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import shutil
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
BASE = os.environ.get("SITE_BASE", "https://dilshan1dilip.github.io/toolhack-ai-site").rstrip("/")
P = urlparse(BASE).path.rstrip("/")          # "/toolhack-ai-site" on GitHub Pages, "" on a custom domain
NOW = (dt.datetime.fromisoformat(os.environ["BUILD_NOW"]) if os.environ.get("BUILD_NOW")
       else dt.datetime.now(dt.timezone.utc))
SITE = "Toolhack AI"
YT = "https://www.youtube.com/@toolhackaihq"
FB = "https://www.facebook.com/ToolhackAIHQ"
YT_SUB = YT + "?sub_confirmation=1"     # opens the subscribe prompt
EMAIL = "dilshan1dilip@gmail.com"
# Search engine hooks. GOOGLE_SITE_VERIFICATION / BING_SITE_VERIFICATION are repo variables holding the code from
# Search Console / Bing Webmaster Tools ("HTML tag" method); empty = no tag. INDEXNOW_KEY is public by design: it
# matches <key>.txt at the site root and lets scripts/indexnow.py tell Bing and other engines which pages changed.
GOOGLE_VERIFY = os.environ.get("GOOGLE_SITE_VERIFICATION", "").strip()
BING_VERIFY = os.environ.get("BING_SITE_VERIFICATION", "").strip()
INDEXNOW_KEY = "3f7d0b30ba448eb0952ff5d06fbc1daf"

CATEGORIES = {
    "ai-video": ("AI Video Tools", "AI video generators and editors: text to video, auto edits, avatars and clips."),
    "voice": ("AI Voice & Speech Tools", "Text to speech, voice agents, dubbing and transcription tools."),
    "writing": ("AI Writing Tools", "AI writers and editors for copy, docs, email and content."),
    "image": ("AI Image & Design Tools", "AI image generators, photo editors and design assistants."),
    "productivity": ("AI Productivity Tools", "AI assistants and workflow tools that save time at work."),
    "coding": ("AI Coding Tools", "AI code assistants, agents and developer tools."),
    "business": ("AI Business & Marketing Tools", "AI for marketing, sales, support and running a business."),
    "chatbot": ("AI Chatbots & Assistants", "AI chatbots, agents and assistants for everyday work."),
    "other": ("More AI Tools", "New AI tools that don't fit one box."),
}

e = html.escape


def cat_name(c: str) -> str:
    return CATEGORIES.get(c, CATEGORIES["other"])[0]


def parse_time(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    try:
        t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def videos(t: dict) -> dict:
    """Live video links (and the next go-live time, if a video is still scheduled)."""
    out = {"youtube": None, "facebook": None, "soon": None}
    yt, fb = t.get("youtube") or {}, t.get("facebook") or {}
    for key, v, url in (("youtube", yt, "https://www.youtube.com/shorts/{}"),
                        ("facebook", fb, "https://www.facebook.com/reel/{}")):
        if not v.get("id"):
            continue
        at = parse_time(v.get("publish_at"))
        if at is None or at <= NOW:
            out[key] = url.format(v["id"])
        elif out["soon"] is None or at < out["soon"]:
            out["soon"] = at
    return out


def live_date(t: dict) -> str:
    """Date the tool went (or goes) live, never later than today (sitemaps shouldn't hold future dates)."""
    at = parse_time((t.get("youtube") or {}).get("publish_at"))
    day = at.date().isoformat() if at else (t.get("added") or NOW.date().isoformat())
    return min(day, NOW.date().isoformat())


def clip(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def safe_url(u: str | None) -> str | None:
    """Only plain http(s) links are ever rendered (no javascript:, data: or malformed addresses)."""
    try:
        parts = urlparse((u or "").strip())
    except ValueError:
        return None
    return u.strip() if parts.scheme in ("http", "https") and "." in parts.netloc else None


def out_link(t: dict) -> tuple[str | None, str]:
    """(url, rel) for a tool's outbound link. Affiliate/referral links are always rel="sponsored nofollow"
    (Google's and the FTC's requirement for paid links); editorial links to an official site stay followed."""
    url = safe_url(t.get("url"))
    return url, ("sponsored nofollow noopener" if t.get("affiliate") else "noopener")


def _tokens(t: dict) -> set[str]:
    stop = {"ai", "tool", "tools", "for", "the", "and", "with", "to", "of", "a", "review", "how", "use", "new",
            "best", "alternative", "tutorial", "hacks", "toolhack", "beginners"}
    own = set(" ".join([t.get("name", "")]).lower().split())
    words = set(" ".join(t.get("tags", [])).lower().replace("-", " ").split())
    return words - stop - own


def related_tools(t: dict, tools: list[dict], n: int = 3) -> list[dict]:
    """Up to n other tools: same category and shared tag words first, then the newest, so the section is never
    empty once there are other tools. `tools` is newest first."""
    mine = _tokens(t)
    scored = []
    for i, r in enumerate(tools):
        if r["slug"] == t["slug"]:
            continue
        score = (3 if r.get("category", "other") == t.get("category", "other") else 0) + min(len(mine & _tokens(r)), 4)
        scored.append((-score, i, r))
    return [r for _, _, r in sorted(scored, key=lambda x: x[:2])[:n]]


def cat_chips(tools: list[dict], current: str | None = None) -> str:
    """Category links with tool counts, biggest first (the current category is left out)."""
    counts: dict[str, int] = {}
    for t in tools:
        counts[t.get("category", "other")] = counts.get(t.get("category", "other"), 0) + 1
    order = sorted(counts, key=lambda c: (-counts[c], cat_name(c)))
    return "".join(f'<a class="chip cat" href="{P}/tools/category/{e(c)}/">{e(cat_name(c))} <span class="n">{counts[c]}</span></a>'
                   for c in order if c != current)


# ---------------------------------------------------------------- layout

def page(path: str, title: str, desc: str, body: str, *, nav: str = "", og_type: str = "website",
         image: str | None = None, jsonld: list | None = None, noindex: bool = False) -> str:
    url = f"{BASE}{path}"
    image = image or f"{BASE}/assets/og.jpg"
    ld = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")}</script>'
                 for x in (jsonld or []))
    verify = "".join(f'<meta name="{n}" content="{e(v)}">\n' for n, v in
                     (("google-site-verification", GOOGLE_VERIFY), ("msvalidate.01", BING_VERIFY)) if v)
    links = [("Home", "/", "home"), ("AI Tools", "/tools/", "tools"), ("About", "/about/", "about")]
    navhtml = "".join(f'<a href="{P}{h}"{" aria-current=page" if k == nav else ""}>{n}</a>' for n, h, k in links)
    navhtml += f'<a href="{YT}" rel="noopener">YouTube</a><a href="{FB}" rel="noopener">Facebook</a>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(url)}">
{verify}{'<meta name="robots" content="noindex">' if noindex else '<meta name="robots" content="index, follow, max-image-preview:large">'}
<meta property="og:site_name" content="{SITE}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url)}">
<meta property="og:image" content="{e(image)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#070b16">
<link rel="icon" type="image/png" href="{P}/assets/favicon.png">
<link rel="apple-touch-icon" href="{P}/assets/apple-touch-icon.png">
<link rel="stylesheet" href="{P}/assets/style.css">
<link rel="alternate" type="application/atom+xml" title="Toolhack AI – new AI tools" href="{P}/feed.xml">
{ld}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap">
<a class="brand" href="{P}/"><img src="{P}/assets/logo.png" alt="" width="34" height="34">Toolhack AI</a>
<nav class="nav" aria-label="Main">{navhtml}</nav>
</div></header>
<main id="main">
{body}
</main>
<footer class="foot"><div class="wrap">
<nav aria-label="Site"><a href="{P}/tools/">AI Tools</a><a href="{P}/about/">About &amp; Contact</a><a href="{P}/privacy.html">Privacy Policy</a><a href="{P}/terms/">Terms &amp; Disclaimer</a><a href="{YT}" rel="noopener">YouTube</a><a href="{FB}" rel="noopener">Facebook</a></nav>
<div>© {NOW.year} Toolhack AI. Independent reviews; not affiliated with the tools listed. Some links may be affiliate links, always marked on the page.</div>
</div></footer>
</body>
</html>
"""


def card(t: dict) -> str:
    v = videos(t)
    status = ('<span class="chip live">Video live</span>' if v["youtube"] or v["facebook"]
              else '<span class="chip soon">Video soon</span>' if v["soon"] else "")
    words = " ".join([t["name"], t.get("summary", ""), cat_name(t.get("category", "")), " ".join(t.get("tags", []))])
    return f"""<article class="card" data-cat="{e(t.get('category', 'other'))}" data-q="{e(words.lower())}">
<h3><a href="{P}/tools/{e(t['slug'])}/">{e(t['name'])}</a></h3>
<p>{e(clip(t.get('summary', ''), 150))}</p>
<div class="meta"><a class="chip cat" href="{P}/tools/category/{e(t.get('category', 'other'))}/">{e(cat_name(t.get('category', '')))}</a>{status}</div>
</article>"""


def crumbs_ld(items: list[tuple[str, str]]) -> dict:
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": f"{BASE}{h}"}
                                for i, (n, h) in enumerate(items, 1)]}


# ---------------------------------------------------------------- pages

def home(tools: list[dict]) -> str:
    latest = "".join(card(t) for t in tools[:6]) or '<p class="empty">The first tools are on their way.</p>'
    chips = cat_chips(tools)
    body = f"""<div class="hero"><div class="wrap">
<h1>One new <span class="grad">AI tool</span> every day, tested in 60 seconds</h1>
<p class="lead">Toolhack AI finds useful new AI tools and shows what each one does, who it's for, and its limits.
Every tool here has a short original write-up, a checked link to the official site, and the matching Short.</p>
<div class="btns"><a class="btn primary" href="{P}/tools/">Browse AI tools</a><a class="btn" href="{YT_SUB}" rel="noopener">Subscribe on YouTube</a><a class="btn" href="{FB}" rel="noopener">Follow on Facebook</a></div>
</div></div>
<div class="wrap">
<section><h2>Latest AI tools</h2><div class="grid">{latest}</div>
{f'<p><a href="{P}/tools/">See all {len(tools)} tools →</a></p>' if len(tools) > 6 else ''}</section>
{f'<section><h2>Browse by category</h2><div class="meta">{chips}</div></section>' if chips else ''}
<section class="prose"><h2>How we pick and check tools</h2>
<p>Each day the channel looks at newly launched AI tools, picks one worth a look, and explains it in a short video
covering what it does, a practical use case, and an honest limitation. Before anything is published, the link to the
tool's official site is checked to make sure it works, and tracking codes are removed.</p>
<h2>Toolhack AI Pipeline</h2>
<p>The channel is produced by "Toolhack AI Pipeline", a private publishing tool used only by the channel owner to
upload and schedule videos on the owner's own YouTube channel and Facebook Page, and to read that channel's own
analytics. It is not offered to other users. See the <a href="{P}/privacy.html">privacy policy</a>.</p>
</section></div>"""
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": SITE, "url": f"{BASE}/",
           "description": "Daily AI tool discoveries, workflows and reviews."},
          {"@context": "https://schema.org", "@type": "Organization", "name": SITE, "url": f"{BASE}/",
           "logo": f"{BASE}/assets/logo.png", "sameAs": [YT, FB]}]
    return page("/", "Toolhack AI – Daily AI Tools, Workflows & Reviews",
                "One new AI tool every day: what it does, who it's for, honest limits and a checked official link. "
                "AI productivity, voice, video, coding and more.", body, nav="home", jsonld=ld)


SEARCH_JS = """<script>
(function(){var q=document.getElementById('q'),cards=[].slice.call(document.querySelectorAll('.card')),
none=document.getElementById('none');if(!q)return;q.addEventListener('input',function(){var v=q.value.trim().toLowerCase(),
n=0;cards.forEach(function(c){var ok=!v||c.getAttribute('data-q').indexOf(v)>-1;c.hidden=!ok;if(ok)n++;});
none.hidden=n>0;var k=document.getElementById('count');if(k)k.textContent=v?(n+' of '+cards.length+' tools match'):(cards.length+' tools, newest first.');});})();
</script>"""


def directory(tools: list[dict]) -> str:
    chips = cat_chips(tools)
    grid = "".join(card(t) for t in tools) or '<p class="empty">The first tools are on their way.</p>'
    body = f"""<div class="wrap">
<p class="crumbs"><a href="{P}/">Home</a> › AI Tools</p>
<h1 style="margin:10px 0 6px">AI Tools Directory</h1>
<p class="lead">Every AI tool featured on Toolhack AI, newest first, with a short summary, its best use and a checked
official link.</p>
<div class="tools-bar"><input id="q" type="search" placeholder="Search tools, e.g. voice, video, coding" aria-label="Search AI tools"></div>
<div class="meta" style="margin-bottom:16px">{chips}</div>
<p id="count" class="small" aria-live="polite">{len(tools)} tools, newest first.</p>
<div class="grid">{grid}</div>
<p id="none" class="empty" hidden>No tools match that search yet. Try a broader word, or pick a category above.</p>
</div>{SEARCH_JS}"""
    ld = [crumbs_ld([("Home", "/"), ("AI Tools", "/tools/")]),
          {"@context": "https://schema.org", "@type": "ItemList", "name": "AI tools on Toolhack AI",
           "itemListElement": [{"@type": "ListItem", "position": i, "url": f"{BASE}/tools/{t['slug']}/",
                                "name": t["name"]} for i, t in enumerate(tools, 1)]}]
    return page("/tools/", "AI Tools Directory – New AI Tools Reviewed | Toolhack AI",
                f"Browse {len(tools)} new AI tools with short original summaries, best use cases, honest limits and "
                "verified official links.", body, nav="tools", jsonld=ld)


def category(c: str, tools: list[dict], everything: list[dict]) -> str:
    name, blurb = CATEGORIES.get(c, CATEGORIES["other"])
    grid = "".join(card(t) for t in tools)
    others = cat_chips(everything, current=c)
    more = "".join(card(t) for t in [t for t in everything if t.get("category", "other") != c][:3])
    body = f"""<div class="wrap">
<p class="crumbs"><a href="{P}/">Home</a> › <a href="{P}/tools/">AI Tools</a> › {e(name)}</p>
<h1 style="margin:10px 0 6px">{e(name)}</h1>
<p class="lead">{e(blurb)}</p>
<div class="grid">{grid}</div>
{f'<section><h2>Other categories</h2><div class="meta">{others}</div></section>' if others else ''}
{f'<section><h2>Latest from other categories</h2><div class="grid">{more}</div></section>' if more else ''}
<p style="margin-top:20px"><a href="{P}/tools/">← All {len(everything)} AI tools</a></p>
</div>"""
    path = f"/tools/category/{c}/"
    ld = [crumbs_ld([("Home", "/"), ("AI Tools", "/tools/"), (name, path)])]
    return page(path, f"New {name} ({NOW.year}), Reviewed – Toolhack AI",
                f"{blurb} {len(tools)} new {'tool' if len(tools) == 1 else 'tools'} reviewed in 60 seconds: what each "
                "does, best use, limits and a checked official link.",
                body, nav="tools", jsonld=ld)


def tool_page(t: dict, related: list[dict], newer: dict | None = None, older: dict | None = None,
              total: int = 0) -> str:
    v = videos(t)
    c = t.get("category", "other")
    path = f"/tools/{t['slug']}/"
    url, rel = out_link(t)
    checked = f', checked {e(t["link_checked"])}' if t.get("link_checked") else ""
    note = (f'Affiliate link to the official site{checked}. <a href="{P}/terms/#affiliate">What this means</a>.'
            if t.get("affiliate") else f'Official site{checked}.')
    link = (f'<p><a class="btn primary" href="{e(url)}" rel="{rel}" target="_blank">Visit {e(t["name"])} →</a></p>'
            f'<p class="small">{note}</p>'
            if url else '<p class="small">Official link coming soon.</p>')
    disclose = ('<div class="box disclose"><strong>Affiliate link.</strong> If you sign up through this link, Toolhack AI '
                'may earn a commission at no extra cost to you. It never changes what we say about a tool.</div>'
                if t.get("affiliate") and url else "")
    watch = []
    if v["youtube"]:
        vid = t["youtube"]["id"]
        watch.append(f'<a class="video" href="{v["youtube"]}" rel="noopener"><img src="https://i.ytimg.com/vi/{e(vid)}/hqdefault.jpg" '
                     f'alt="{e(t["name"])} video thumbnail" loading="lazy" width="480" height="360"><span>▶ Watch the Short</span></a>')
    links = []
    if v["youtube"]:
        links.append(f'<a href="{v["youtube"]}" rel="noopener">YouTube Short</a>')
    if v["facebook"]:
        links.append(f'<a href="{v["facebook"]}" rel="noopener">Facebook Reel</a>')
    if links:
        watch.append(f'<p class="small">Watch: {" · ".join(links)}</p>')
    elif v["soon"]:
        watch.append(f'<p class="small">The video goes live {v["soon"].strftime("%-d %B %Y, %H:%M")} UTC on '
                     f'<a href="{YT}" rel="noopener">YouTube</a> and <a href="{FB}" rel="noopener">Facebook</a>.</p>')
    tags = "".join(f'<span class="chip">{e(x)}</span>' for x in t.get("tags", []))
    rel_html = "".join(card(r) for r in related)
    pager = ""
    if newer or older:
        cell = lambda r, label, cls: (f'<a class="{cls}" href="{P}/tools/{e(r["slug"])}/"><span>{label}</span>'
                                      f'<strong>{e(r["name"])}</strong></a>' if r else '<span></span>')
        pager = (f'<nav class="pager" aria-label="More tools">{cell(older, "← Previous tool", "prev")}'
                 f'{cell(newer, "Next tool →", "next")}</nav>')
    points = [x for x in (t.get("key_points") or []) if isinstance(x, str) and x.strip()][:5]
    points_html = ('<div class="box"><h2>Key points</h2><ul class="points">'
                   + "".join(f"<li>{e(x)}</li>" for x in points) + "</ul></div>") if points else ""
    faq = [(q.get("q", "").strip(), q.get("a", "").strip()) for q in (t.get("faq") or []) if isinstance(q, dict)]
    faq = [(q, a) for q, a in faq if q and a][:4]
    faq_html = ('<section class="faq"><h2>' + e(t["name"]) + ' FAQ</h2>'
                + "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in faq) + "</section>") if faq else ""
    when = live_date(t)
    reviewed = dt.date.fromisoformat(when).strftime("%-d %B %Y")
    body = f"""<div class="wrap">
<p class="crumbs"><a href="{P}/">Home</a> › <a href="{P}/tools/">AI Tools</a> › <a href="{P}/tools/category/{e(c)}/">{e(cat_name(c))}</a> › {e(t['name'])}</p>
<div class="tool-head"><h1>{e(t['name'])} review</h1>
<p class="sub">{e(t.get('title') or '')}</p>
<p class="small">Reviewed by Toolhack AI on <time datetime="{when}">{reviewed}</time></p>
<div class="meta"><a class="chip cat" href="{P}/tools/category/{e(c)}/">{e(cat_name(c))}</a>{tags}</div></div>
<div class="cols" style="margin-top:20px">
<div class="facts">
<div class="box"><h2>What it does</h2><p>{e(t.get('summary', ''))}</p></div>
{f'<div class="box"><h2>Best for</h2><p>{e(t["use_case"])}</p></div>' if t.get('use_case') else ''}
{points_html}
{f'<div class="box"><h2>Keep in mind</h2><p>{e(t["limitation"])}</p></div>' if t.get('limitation') else ''}
</div>
<aside class="facts">
<div class="box"><h2>Try it</h2>{link}</div>
{disclose}
{f'<div class="box"><h2>Watch</h2>{"".join(watch)}</div>' if watch else ''}
<div class="box"><h2>Follow Toolhack AI</h2><p class="small">One new AI tool every day in under a minute.</p>
<div class="btns"><a class="btn primary" href="{YT_SUB}" rel="noopener">Subscribe on YouTube</a><a class="btn" href="{FB}" rel="noopener">Follow on Facebook</a></div></div>
</aside>
</div>
{faq_html}
{f'<section><h2>Related AI tools</h2><div class="grid">{rel_html}</div></section>' if rel_html else ''}
{pager}
<p><a href="{P}/tools/category/{e(c)}/">More {e(cat_name(c))} →</a> · <a href="{P}/tools/">{f"All {total} AI tools" if total else "All AI tools"} →</a></p>
<p class="small">Summary written by Toolhack AI. Tool names and trademarks belong to their owners; Toolhack AI is not
affiliated with {e(t['name'])}.</p>
</div>"""
    ld = [crumbs_ld([("Home", "/"), ("AI Tools", "/tools/"), (cat_name(c), f"/tools/category/{c}/"), (t["name"], path)])]
    image = None
    if v["youtube"]:
        image = f"https://i.ytimg.com/vi/{t['youtube']['id']}/hqdefault.jpg"
        ld.append({"@context": "https://schema.org", "@type": "VideoObject",
                   "name": t.get("title") or t["name"], "description": clip(t.get("summary", ""), 300),
                   "thumbnailUrl": [image], "uploadDate": (t["youtube"].get("publish_at") or live_date(t)),
                   "contentUrl": v["youtube"], "embedUrl": f"https://www.youtube.com/embed/{t['youtube']['id']}"})
    summary = t.get("summary", "")
    lead = summary if summary.lower().startswith(t["name"].lower()) else f"{t['name']}: {summary}"
    desc = clip(f"{lead} Best use, limits and the official link.", 158) if len(lead) < 110 else clip(lead, 158)
    headline = f"{t['name']} Review: What It Does, Best Use & Limits"
    ld.append({"@context": "https://schema.org", "@type": "Article", "headline": clip(headline, 110),
               "description": clip(summary, 300), "datePublished": when, "dateModified": when,
               "mainEntityOfPage": f"{BASE}{path}", "image": [image or f"{BASE}/assets/og.jpg"],
               "author": {"@type": "Organization", "name": SITE, "url": f"{BASE}/"},
               "publisher": {"@type": "Organization", "name": SITE,
                             "logo": {"@type": "ImageObject", "url": f"{BASE}/assets/logo.png"}},
               "about": {"@type": "SoftwareApplication", "name": t["name"], "applicationCategory": cat_name(c),
                         **({"url": url} if url and not t.get("affiliate") else {})}})
    if faq:
        ld.append({"@context": "https://schema.org", "@type": "FAQPage",
                   "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                                  for q, a in faq]})
    title = f"{headline} | Toolhack AI"
    if len(title) > 70:
        title = f"{t['name']} Review: What It Does & Limits | Toolhack AI"
    return page(path, title[:95], desc, body, nav="tools", og_type="article", image=image, jsonld=ld)


def about() -> str:
    body = f"""<div class="wrap prose">
<p class="crumbs"><a href="{P}/">Home</a> › About</p>
<h1>About Toolhack AI</h1>
<p>Toolhack AI is an independent short-video channel about new AI tools. Each day it features one tool and explains,
in about a minute, what it does, a practical way to use it, and an honest limitation, so you can decide quickly
whether it's worth your time.</p>
<h2>What you'll find here</h2>
<ul><li>A directory of every featured AI tool, with an original summary, best use case and limitations.</li>
<li>A checked link to each tool's official website.</li>
<li>Links to the matching YouTube Short and Facebook Reel once they are live.</li></ul>
<h2>Independence and affiliate links</h2>
<p>Toolhack AI isn't paid to feature tools. Some tools offer referral programs; where a link is an affiliate link it is
clearly marked on the page, and it never changes what we say. See <a href="{P}/terms/">Terms &amp; Disclaimer</a>.</p>
<h2>How videos are made</h2>
<p>Scripts are drafted with AI assistance and checked against a quality and policy review before publishing; tool
links are verified to work. Mistakes can still happen: please tell us and we'll fix them.</p>
<h2 id="contact">Contact</h2>
<p>Corrections, tool suggestions or questions: <a href="mailto:{EMAIL}">{EMAIL}</a></p>
<p>Follow: <a href="{YT_SUB}" rel="noopener">YouTube @toolhackaihq</a> · <a href="{FB}" rel="noopener">Facebook @ToolhackAIHQ</a></p>
</div>"""
    return page("/about/", "About & Contact – Toolhack AI",
                "Toolhack AI is an independent channel featuring one new AI tool a day. How tools are picked, "
                "affiliate policy and how to contact us.", body, nav="about",
                jsonld=[crumbs_ld([("Home", "/"), ("About", "/about/")])])


def terms() -> str:
    body = f"""<div class="wrap prose">
<p class="crumbs"><a href="{P}/">Home</a> › Terms &amp; Disclaimer</p>
<h1>Terms &amp; Disclaimer</h1>
<p><em>Last updated: 13 December 2026</em></p>
<h2>Use of this site</h2>
<p>This website and the Toolhack AI videos are provided for general information. You may read, share and link to
pages freely. Please don't copy whole pages to republish them as your own.</p>
<h2>No professional advice</h2>
<p>Summaries reflect our view at the time of writing. AI tools change quickly: features, prices and terms may differ
by the time you read this. Check the tool's official site before you rely on it, and don't treat anything here as
legal, financial or professional advice.</p>
<h2>Third-party tools and links</h2>
<p>Toolhack AI is not affiliated with, endorsed by or responsible for the tools listed. Links go to sites we don't
control; their own terms and privacy policies apply. Tool names, logos and trademarks belong to their owners.</p>
<h2 id="affiliate">Affiliate disclosure</h2>
<p>Some links may be affiliate or referral links. If you sign up or buy through one, Toolhack AI may earn a commission
at no extra cost to you. Affiliate links are marked on each tool page and in video descriptions. Commissions never
decide which tools we feature or what we say about them.</p>
<h2>Accuracy and corrections</h2>
<p>We check links before publishing and aim to be accurate, but we can't guarantee every detail is complete or
current. Spotted an error? Email <a href="mailto:{EMAIL}">{EMAIL}</a> and we'll correct it.</p>
<h2>Liability</h2>
<p>To the extent the law allows, Toolhack AI isn't liable for losses arising from use of this site, the videos, or
the third-party tools they describe.</p>
<h2>Changes</h2>
<p>We may update these terms; the date above shows the latest version. See also the <a href="{P}/privacy.html">privacy
policy</a>.</p>
</div>"""
    return page("/terms/", "Terms & Disclaimer – Toolhack AI",
                "Terms of use, disclaimer and affiliate disclosure for the Toolhack AI website and videos.", body,
                jsonld=[crumbs_ld([("Home", "/"), ("Terms & Disclaimer", "/terms/")])])


def privacy() -> str:
    """URL /privacy.html is registered as the Google OAuth app's privacy policy: keep it at this path."""
    body = f"""<div class="wrap prose">
<p class="crumbs"><a href="{P}/">Home</a> › Privacy Policy</p>
<h1>Privacy Policy</h1>
<p><em>Last updated: 13 December 2026</em></p>
<h2>This website</h2>
<p>This site is a static website hosted on GitHub Pages. It doesn't use cookies, analytics, ads or sign-in, and it
doesn't collect personal information. GitHub, as the host, may log technical data such as IP addresses for security;
see the <a href="https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement">GitHub
Privacy Statement</a>. Tool pages show video thumbnails loaded from YouTube's image server (i.ytimg.com), and links
take you to other sites with their own privacy policies.</p>
<p>If advertising (for example Google AdSense) or analytics are added later, this policy will be updated first to
explain the cookies used, including that third-party vendors such as Google may use cookies to serve ads based on
prior visits, and how to opt out.</p>
<h2>Toolhack AI Pipeline</h2>
<p>This policy also covers "Toolhack AI Pipeline" (the "app"), a private tool that publishes videos for the Toolhack AI
channel. The app is used only by the channel owner. It does not let anyone else sign in, and it is not offered to
the public.</p>
<h2>What the app accesses</h2>
<ul>
  <li><strong>YouTube (Google) account of the channel owner</strong>, through the YouTube Data API and YouTube Analytics
    API: uploading and scheduling videos, posting comments on the owner's own videos, reading the owner's own videos,
    and reading the channel's own analytics and revenue reports.</li>
  <li><strong>The owner's Facebook Page</strong>, through the Meta Graph API: publishing Reels to that Page.</li>
</ul>
<p>The app does not access, collect or store data about viewers or other YouTube or Facebook users.</p>
<h2>How the data is used and stored</h2>
<ul>
  <li>Access tokens are stored as encrypted secrets in a private GitHub repository and are used only to publish the
    owner's videos and read the owner's own channel statistics.</li>
  <li>Channel statistics (views, likes, estimated revenue) are kept in a private workbook for the owner's planning.</li>
  <li>No data is sold, shared with third parties, or used for advertising.</li>
</ul>
<h2>Google API Services</h2>
<p>The app's use of information received from Google APIs adheres to the
<a href="https://developers.google.com/terms/api-services-user-data-policy">Google API Services User Data Policy</a>,
including the Limited Use requirements. The app uses YouTube API Services; see the
<a href="https://www.youtube.com/t/terms">YouTube Terms of Service</a> and the
<a href="https://policies.google.com/privacy">Google Privacy Policy</a>.</p>
<h2>Revoking access and deleting data</h2>
<p>Google access can be revoked at any time at
<a href="https://myaccount.google.com/permissions">myaccount.google.com/permissions</a> and Facebook access in
Facebook Settings → Business integrations. When access is revoked, the stored tokens stop working and are deleted
from the repository's secrets.</p>
<h2>Contact</h2>
<p>Questions about this policy: <a href="mailto:{EMAIL}">{EMAIL}</a></p>
</div>"""
    return page("/privacy.html", "Privacy Policy – Toolhack AI",
                "Privacy policy for the Toolhack AI website and the Toolhack AI Pipeline publishing app.", body,
                jsonld=[crumbs_ld([("Home", "/"), ("Privacy Policy", "/privacy.html")])])


def not_found() -> str:
    body = f"""<div class="wrap prose"><h1>Page not found</h1>
<p>That page doesn't exist (or the tool moved). Try the <a href="{P}/tools/">AI tools directory</a> or the
<a href="{P}/">home page</a>.</p></div>"""
    return page("/404.html", "Page not found – Toolhack AI", "This page doesn't exist.", body, noindex=True)


# ---------------------------------------------------------------- build

def load() -> list[dict]:
    p = ROOT / "data" / "tools.json"
    data = json.loads(p.read_text()) if p.exists() else {"tools": []}
    tools = []
    for t in data.get("tools", []):
        if not t.get("slug") or not t.get("name") or "/" in t["slug"] or t["slug"].startswith("."):
            continue
        tools.append(t)
    tools.sort(key=lambda t: ((t.get("youtube") or {}).get("publish_at") or t.get("added") or ""), reverse=True)
    return tools


def feed(tools: list[dict]) -> str:
    """Atom feed of the newest tools (feed readers and aggregators bring repeat visits for free)."""
    def stamp(t: dict) -> str:
        at = parse_time((t.get("youtube") or {}).get("publish_at"))
        at = min(at, NOW) if at else None
        return at.strftime("%Y-%m-%dT%H:%M:%SZ") if at else f"{live_date(t)}T00:00:00Z"
    items = "".join(
        f"<entry><title>{e(t['name'])}</title><link href=\"{e(BASE)}/tools/{e(t['slug'])}/\"/>"
        f"<id>{e(BASE)}/tools/{e(t['slug'])}/</id><updated>{stamp(t)}</updated>"
        f"<summary>{e(clip(t.get('summary', ''), 300))}</summary></entry>" for t in tools[:30])
    updated = max((stamp(t) for t in tools), default=NOW.strftime("%Y-%m-%dT%H:%M:%SZ"))
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">'
            f"<title>Toolhack AI – new AI tools</title><link href=\"{e(BASE)}/\"/>"
            f"<link rel=\"self\" href=\"{e(BASE)}/feed.xml\"/><id>{e(BASE)}/</id><updated>{updated}</updated>"
            f"<author><name>Toolhack AI</name></author>{items}</feed>\n")


def write(rel: str, text: str) -> None:
    out = ROOT / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)


def build() -> int:
    tools = load()
    shutil.rmtree(ROOT / "tools", ignore_errors=True)        # tools/ is fully generated
    write("index.html", home(tools))
    write("tools/index.html", directory(tools))
    by_cat: dict[str, list[dict]] = {}
    for t in tools:
        by_cat.setdefault(t.get("category", "other"), []).append(t)
    for c, items in by_cat.items():
        write(f"tools/category/{c}/index.html", category(c, items, tools))
    for i, t in enumerate(tools):  # newest first: the "next" tool is the newer one
        newer = tools[i - 1] if i > 0 else None
        older = tools[i + 1] if i + 1 < len(tools) else None
        write(f"tools/{t['slug']}/index.html", tool_page(t, related_tools(t, tools), newer, older, len(tools)))
    write("about/index.html", about())
    write("terms/index.html", terms())
    write("privacy.html", privacy())
    write("404.html", not_found())
    write(".nojekyll", "")
    write(f"{INDEXNOW_KEY}.txt", INDEXNOW_KEY)
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n")
    newest = max((live_date(t) for t in tools), default=NOW.date().isoformat())
    urls = [("/", newest), ("/tools/", newest), ("/about/", "2026-12-13"), ("/terms/", "2026-12-13"),
            ("/privacy.html", "2026-12-13")]
    urls += [(f"/tools/category/{c}/", max(live_date(t) for t in items)) for c, items in sorted(by_cat.items())]
    urls += [(f"/tools/{t['slug']}/", live_date(t)) for t in tools]
    sm = "".join(f"<url><loc>{e(BASE + u)}</loc><lastmod>{d}</lastmod></url>" for u, d in urls)
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/'
                         f'sitemap/0.9">{sm}</urlset>\n')
    write("feed.xml", feed(tools))
    print(f"Built {len(tools)} tool pages, {len(by_cat)} categories, {len(urls)} URLs in the sitemap.")
    return len(tools)


if __name__ == "__main__":
    build()
