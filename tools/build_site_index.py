#!/usr/bin/env python3
"""The site pages index: one line per public page plus the release ledger.

tools/build_library_api.py publishes it as api/v1/pages.json (with a
versioned copy); the site search box (docs/site-search.js) reads it with
api/v1/search.json. No backend. After changing a page or docs/RELEASES.md:

    python3 tools/build_library_api.py
"""
from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "aibast-site-pages/1.0"
LEDGER_URL = "https://github.com/microsoft/aibast-agents-library/blob/main/docs/RELEASES.md"
PAGE_GLOBS = ("*.html", "docs/*.html")
SKIP = {"library.html", "qr.html"}  # redirect and utility pages


def text(fragment: str) -> str:
    fragment = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def page_entry(path: Path) -> dict | None:
    src = path.read_text(encoding="utf-8", errors="replace")
    if re.search(r'http-equiv=["\']refresh', src, re.I):
        return None
    title = re.search(r"<title[^>]*>(.*?)</title>", src, re.S | re.I)
    desc = re.search(r'<meta\s+name=["\']description["\']\s+content=["\']([^"\']*)', src, re.I)
    heads = []
    for h in re.findall(r"<h[12][^>]*>(.*?)</h[12]>", src, re.S | re.I):
        t = text(h)
        if t and t not in heads:
            heads.append(t[:120])
    if not title:
        return None
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "title": text(title.group(1)),
        "description": html.unescape(desc.group(1)).strip() if desc else "",
        "headings": heads[:25],
    }


def anchor(heading: str) -> str:
    slug = re.sub(r"[^\w\- ]", "", heading.lower()).strip()
    return re.sub(r" ", "-", slug)


def releases() -> list[dict]:
    ledger = (ROOT / "docs/RELEASES.md").read_text(encoding="utf-8")
    out = []
    for line in ledger.splitlines():
        m = re.match(r"^## (\d{4}-\d{2}-\d{2}) — (.+)$", line)
        if m:
            out.append({"date": m.group(1), "title": m.group(2).strip(),
                        "url": f"{LEDGER_URL}#{anchor(line[3:])}"})
    return out


def pages_doc() -> dict:
    pages = []
    for pattern in PAGE_GLOBS:
        for path in sorted(ROOT.glob(pattern)):
            if path.name in SKIP:
                continue
            entry = page_entry(path)
            if entry:
                pages.append(entry)
    rel = releases()
    return {
        "schema": SCHEMA,
        "release": rel[0] if rel else None,
        "changelog": LEDGER_URL,
        "releases": rel,
        "pages": pages,
    }
