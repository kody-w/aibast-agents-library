import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_pages_index_is_published_by_the_library_api():
    sys.path.insert(0, str(ROOT / "tools"))
    from build_site_index import pages_doc
    import json
    assert json.loads((ROOT / "api/v1/pages.json").read_text(encoding="utf-8")) == pages_doc()


def test_header_pages_load_site_search():
    for page in ["index.html", "academy.html", "start.html", "docs/rapp-guide.html"]:
        assert "site-search.js" in (ROOT / page).read_text(encoding="utf-8"), page
