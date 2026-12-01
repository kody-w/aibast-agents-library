import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_pages_index_is_current():
    r = subprocess.run([sys.executable, "tools/build_site_index.py", "--check"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_header_pages_load_site_search():
    for page in ["index.html", "academy.html", "start.html", "docs/rapp-guide.html"]:
        assert "site-search.js" in (ROOT / page).read_text(encoding="utf-8"), page
