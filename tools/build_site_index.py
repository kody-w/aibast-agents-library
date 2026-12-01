#!/usr/bin/env python3
"""Build api/v1/pages.json: one line per public page plus the release ledger.

The site search box (docs/site-search.js) reads this file and
api/v1/search.json. No backend. Run after changing a page or docs/RELEASES.md:

    python3 tools/build_site_index.py           # write
    python3 tools/build_site_index.py --check   # exit 1 if the file is stale
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "api/v1/pages.json"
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


def build() -> bytes:
    pages = []
    for pattern in PAGE_GLOBS:
        for path in sorted(ROOT.glob(pattern)):
            if path.name in SKIP:
                continue
            entry = page_entry(path)
            if entry:
                pages.append(entry)
    rel = releases()
    body = {
        "schema": SCHEMA,
        "release": rel[0] if rel else None,
        "changelog": LEDGER_URL,
        "releases": rel,
        "pages": pages,
    }
    return (json.dumps(body, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    data = build()
    if args.check:
        if not OUT.exists() or OUT.read_bytes() != data:
            print("api/v1/pages.json is stale; run python3 tools/build_site_index.py", file=sys.stderr)
            return 1
        print("api/v1/pages.json is current")
        return 0
    OUT.write_bytes(data)
    body = json.loads(data)
    print(f"wrote api/v1/pages.json: {len(body['pages'])} pages, {len(body['releases'])} releases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
