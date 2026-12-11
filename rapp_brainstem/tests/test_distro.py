"""One kernel, many distros: identity comes from an optional distro.json."""
import json
import os
from urllib.parse import parse_qs, urlsplit

import pytest

import brainstem as bs

FORM = {
    "url": "https://forms.example.com/Pages/ResponsePage.aspx?id=abc",
    "fields": {"alias": "ra", "os": "ro", "pasted": "rp", "error": "re", "notes": "rn"},
}
DOWNSTREAM = {
    "name": "downstream",
    "repo": "example-org/example-library",
    "support": {"issues": "example-org/example-library", "form": FORM},
    "catalog": {
        "repo": "example-org/example-library",
        "revision": "a" * 40,
        "cdn_commit": "b" * 40,
    },
}


@pytest.fixture
def client():
    return bs.app.test_client()


@pytest.fixture
def offline_report(monkeypatch):
    monkeypatch.setattr(bs, "_tlog_save", lambda: None)
    monkeypatch.setattr(bs, "load_agents", lambda: {})
    monkeypatch.setattr(bs.requests, "post", lambda *a, **k: pytest.fail("Get Help must stay offline"))


def _write(tmp_path, data):
    (tmp_path / "distro.json").write_text(
        data if isinstance(data, str) else json.dumps(data), encoding="utf-8"
    )
    return str(tmp_path)


def test_no_distro_file_is_the_grail(tmp_path):
    assert bs._load_distro(str(tmp_path)) == bs.GRAIL_DISTRO


def test_downstream_distro_overlays_the_grail(tmp_path):
    d = bs._load_distro(_write(tmp_path, DOWNSTREAM))
    assert d["catalog"]["repo"] == "example-org/example-library"
    assert d["support"]["form"] == FORM
    # Fields the downstream does not set keep the Grail's values.
    assert d["trusted_origins"] == bs.GRAIL_DISTRO["trusted_origins"]


@pytest.mark.parametrize("bad", [
    "{not json",
    ["a", "list"],
    {**DOWNSTREAM, "trusted_origins": ["http://example-org.github.io"]},
    {**DOWNSTREAM, "trusted_origins": ["*"]},
    {**DOWNSTREAM, "catalog": {**DOWNSTREAM["catalog"], "revision": "main"}},
    {**DOWNSTREAM, "catalog": {**DOWNSTREAM["catalog"], "repo": "../etc"}},
    {**DOWNSTREAM, "repo": "not a repo"},
    {**DOWNSTREAM, "support": {"issues": "example-org/x", "form": {**FORM, "fields": {"alias": "ra"}}}},
    {**DOWNSTREAM, "support": {"issues": "example-org/x", "form": {**FORM, "url": "javascript:alert(1)"}}},
])
def test_malformed_distro_falls_back_to_the_grail(tmp_path, bad):
    assert bs._load_distro(_write(tmp_path, bad)) == bs.GRAIL_DISTRO


def test_shipped_distro_file_is_valid():
    """A downstream's distro.json must never silently fall back to the Grail."""
    path = os.path.join(bs._BASE_DIR, "distro.json")
    if not os.path.exists(path):
        pytest.skip("no distro.json: this checkout is the Grail")
    with open(path, encoding="utf-8-sig") as f:
        assert bs._valid_distro({**bs.GRAIL_DISTRO, **json.load(f)})
    assert bs.DISTRO["name"] != "grail"


def test_distro_route_exposes_identity_for_the_ui(client):
    data = client.get("/distro").get_json()
    assert data["catalog"] == bs.DISTRO["catalog"]
    assert data["help"] == ("form" if bs.HELP_FORM else "issue")
    owner, name = bs.DISTRO["repo"].split("/")
    assert data["install_url"] == f"https://{owner.lower()}.github.io/{name}/install.sh"


def test_shipped_soul_names_the_home_repo(monkeypatch, tmp_path):
    soul = tmp_path / "soul.md"
    soul.write_text("curl https://raw.githubusercontent.com/{{BRAINSTEM_REPO}}/main/x.sh", encoding="utf-8")
    monkeypatch.setattr(bs, "SOUL_PATH", str(soul))
    monkeypatch.setattr(bs, "_soul_cache", None)
    assert bs.load_soul() == f"curl https://raw.githubusercontent.com/{bs.DISTRO['repo']}/main/x.sh"


@pytest.mark.parametrize("origin", bs.TRUSTED_ORIGINS)
def test_public_health_allows_trusted_pages_without_secret(client, monkeypatch, origin):
    def unexpected_secret_load():
        raise AssertionError("public health must not load the LAN secret")

    monkeypatch.setattr(bs, "_load_or_create_secret", unexpected_secret_load)
    r = client.get(
        "/health/public",
        headers={"Origin": origin, "Sec-Fetch-Site": "cross-site"},
        environ_overrides={"REMOTE_ADDR": "127.0.0.1"},
    )
    assert r.status_code == 200
    assert r.get_json() == {"status": "ok", "version": bs.VERSION}
    assert r.headers.get("Access-Control-Allow-Origin") == origin


def test_public_health_does_not_let_untrusted_origin_read(client):
    r = client.get(
        "/health/public",
        headers={"Origin": "https://attacker.example", "Sec-Fetch-Site": "cross-site"},
        environ_overrides={"REMOTE_ADDR": "127.0.0.1"},
    )
    assert r.headers.get("Access-Control-Allow-Origin") is None
    assert set(r.get_json()) == {"status", "version"}


def test_help_form_distro_prefills_a_short_scrubbed_link(client, monkeypatch, offline_report):
    monkeypatch.setattr(bs, "HELP_FORM", FORM)
    monkeypatch.setattr(bs, "_flight_log", [{
        "ts": "2026-01-01T00:00:00Z", "type": "x.error", "level": "error",
        "data": {"github_token": "SECRET_TOKEN_VALUE", "email": "person@example.com",
                 "remote": "192.168.1.20", "blob": "E" * 20000},
    }])
    data = client.post("/diagnostics/report", json={"description": "it broke"}).get_json()

    assert data["issue_url"].startswith(f"https://github.com/{bs.SUPPORT_REPO}/issues/new?")
    url = data["help_url"]
    assert url.startswith(FORM["url"] + "&")
    assert len(url) <= bs.HELP_FORM_URL_BUDGET
    assert "+" not in urlsplit(url).query  # Forms renders "+" literally
    fields = parse_qs(urlsplit(url).query)
    assert fields["ro"][0] in ('"Windows"', '"macOS"', '"Linux"')
    text = "\n".join(v for vals in fields.values() for v in vals)
    assert bs.VERSION in text
    for leaked in ("SECRET_TOKEN_VALUE", "person@example.com", "192.168.1.20"):
        assert leaked not in text

    redirect = client.post("/diagnostics/report", data={"client_events": "[]"})
    assert redirect.status_code == 303
    assert redirect.headers["Location"].startswith(FORM["url"] + "&")


def test_issue_distro_has_no_help_url(client, monkeypatch, offline_report):
    monkeypatch.setattr(bs, "HELP_FORM", None)
    data = client.post("/diagnostics/report", json={}).get_json()
    assert "help_url" not in data
    redirect = client.post("/diagnostics/report", data={"client_events": "[]"})
    assert redirect.headers["Location"].startswith(f"https://github.com/{bs.SUPPORT_REPO}/issues/new?")


def test_help_form_link_trims_huge_diagnostics_to_fit(monkeypatch):
    monkeypatch.setattr(bs, "HELP_FORM", FORM)
    url = bs._help_form_url(alias="someone", pasted="p", error_text="E" * 20000, notes="N" * 20000)
    assert len(url) <= bs.HELP_FORM_URL_BUDGET
    assert "trimmed" in url


def _tree(root, files):
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return str(root)


def test_sync_carries_the_kernel_but_keeps_identity_and_every_soul(tmp_path):
    import distro_parity as dp
    h = lambda c: c * 64
    src = _tree(tmp_path / "grail", {
        "rapp_brainstem/brainstem.py": "new kernel",
        "rapp_brainstem/tests/soul_defaults.sha256": f"# header\n{h('a')}  # grail\n",
        "tests/gen_soul_hashes.sh": "gen",
    })
    dst = _tree(tmp_path / "downstream", {
        "rapp_brainstem/brainstem.py": "old kernel",
        "rapp_brainstem/stale_agent.py": "removed upstream",
        "rapp_brainstem/distro.json": "{}",
        "rapp_brainstem/tests/soul_defaults.sha256": f"# header\n{h('b')}  # downstream\n",
        "tests/gen_soul_hashes.sh": "gen",
    })
    assert dp.check(src, dst)
    assert dp.sync(src, dst)
    assert dp.check(src, dst) == []
    assert (tmp_path / "downstream/rapp_brainstem/brainstem.py").read_text() == "new kernel"
    assert not (tmp_path / "downstream/rapp_brainstem/stale_agent.py").exists()
    assert (tmp_path / "downstream/rapp_brainstem/distro.json").read_text() == "{}"
    manifest = (tmp_path / "downstream/rapp_brainstem/tests/soul_defaults.sha256").read_text()
    assert h("a") in manifest and h("b") in manifest


def test_start_ps1_keeps_its_byte_order_mark():
    # Windows PowerShell 5.1 reads a BOM-less script as the ANSI code page.
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "start.ps1")
    with open(path, "rb") as f:
        assert f.read(3) == b"\xef\xbb\xbf"
