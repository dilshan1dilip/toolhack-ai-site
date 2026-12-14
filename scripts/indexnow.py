#!/usr/bin/env python3
"""Tell IndexNow (Bing, Yandex, Seznam, Naver and others) which pages changed, so they are crawled within minutes
instead of days. Free, no account: the key in build.py matches <key>.txt on the site, which proves ownership.

Usage: python scripts/indexnow.py CHANGED_FILES.txt   (one repo-relative path per line, as written by the workflow)
Only real pages are submitted; failures never fail the build.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import BASE, INDEXNOW_KEY  # noqa: E402

SKIP = {"404.html", "sitemap.xml", "feed.xml", "robots.txt", ".nojekyll"}


def urls(paths: list[str]) -> list[str]:
    out = []
    for p in paths:
        p = p.strip()
        if not p or p in SKIP or not p.endswith(".html"):
            continue
        if p == "index.html":
            u = f"{BASE}/"
        elif p.endswith("/index.html"):
            u = f"{BASE}/{p[:-len('index.html')]}"
        else:
            u = f"{BASE}/{p}"
        if u not in out:
            out.append(u)
    return out[:500]


def main() -> int:
    changed = Path(sys.argv[1]).read_text().splitlines() if len(sys.argv) > 1 and Path(sys.argv[1]).exists() else []
    todo = urls(changed)
    if not todo:
        print("IndexNow: no changed pages to submit.")
        return 0
    body = {"host": urlparse(BASE).netloc, "key": INDEXNOW_KEY,
            "keyLocation": f"{BASE}/{INDEXNOW_KEY}.txt", "urlList": todo}
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            print(f"IndexNow: submitted {len(todo)} page(s), HTTP {r.status}.")
    except Exception as e:  # never fail the build over a ping
        print(f"IndexNow: not submitted ({type(e).__name__}: {str(e)[:120]}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
