"""
Tests for the memory view: the owner can read exactly what is stored and remove
one entry, and the welcome reflects what is already on the device.
Hermetic: storage is redirected to a temp directory; no network.

    python3 -m pytest tests/test_memory_view.py -v
"""
import json
import os

import pytest

import brainstem as bs
import local_storage


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(local_storage, "_DATA_DIR", str(tmp_path))
    manager = local_storage.AzureFileStorageManager()
    manager.write_json({
        "a1": {"message": "Prefers short answers", "theme": "preference",
               "date": "2026-11-01", "time": "09:00:00"},
        "b2": {"message": "Quarter target is 40 demos", "theme": "fact",
               "date": "2026-11-20", "time": "14:30:00"},
        "not-a-memory": "stray value from a hand edit",
    })
    return manager


def _index():
    return open(os.path.join(bs._BASE_DIR, "index.html"), encoding="utf-8").read()


def test_memory_list_is_newest_first_and_skips_foreign_values(store):
    r = bs.app.test_client().get("/memory")
    assert r.status_code == 200
    body = r.get_json()
    assert body["count"] == 2
    assert [m["id"] for m in body["memories"]] == ["b2", "a1"]
    assert body["memories"][0] == {
        "id": "b2", "content": "Quarter target is 40 demos", "kind": "fact",
        "date": "2026-11-20", "time": "14:30:00"}
    assert body["location"].endswith(os.path.join("shared_memories", "memory.json"))


def test_memory_list_is_empty_on_a_fresh_install(tmp_path, monkeypatch):
    monkeypatch.setattr(local_storage, "_DATA_DIR", str(tmp_path))
    body = bs.app.test_client().get("/memory").get_json()
    assert body["count"] == 0 and body["memories"] == []


def test_memory_list_tolerates_a_non_object_file(store):
    store.write_json(["not", "an", "object"])
    body = bs.app.test_client().get("/memory").get_json()
    assert body["count"] == 0


def test_memory_delete_removes_only_that_entry(store):
    c = bs.app.test_client()
    r = c.delete("/memory/a1")
    assert r.status_code == 200 and r.get_json()["count"] == 1
    data = store.read_json()
    assert "a1" not in data and "b2" in data
    assert data["not-a-memory"] == "stray value from a hand edit"


def test_memory_delete_unknown_id_is_404_and_changes_nothing(store):
    before = store.read_json()
    c = bs.app.test_client()
    assert c.delete("/memory/nope").status_code == 404
    # A stray non-memory value is not removable through this route.
    assert c.delete("/memory/not-a-memory").status_code == 404
    assert store.read_json() == before


def test_memory_delete_on_fresh_install_is_404_and_creates_no_file(tmp_path, monkeypatch):
    monkeypatch.setattr(local_storage, "_DATA_DIR", str(tmp_path))
    assert bs.app.test_client().delete("/memory/a1").status_code == 404
    assert not os.path.exists(
        os.path.join(str(tmp_path), "shared_memories", "memory.json"))


def test_memory_delete_refuses_to_overwrite_a_non_object_file(store):
    store.write_json(["not", "an", "object"])
    assert bs.app.test_client().delete("/memory/a1").status_code == 500
    assert store.read_json() == ["not", "an", "object"]


def test_memory_routes_reject_cross_site_requests(store):
    c = bs.app.test_client()
    headers = {"Origin": "https://evil.example"}
    assert c.get("/memory", headers=headers).status_code == 403
    assert c.delete("/memory/a1", headers=headers).status_code == 403
    assert "a1" in store.read_json()


def test_removed_memory_is_gone_from_the_next_turn_context(store):
    bs.app.test_client().delete("/memory/b2")
    from agents.context_memory_agent import ContextMemoryAgent
    context = ContextMemoryAgent().system_context()
    assert "Prefers short answers" in context
    assert "Quarter target" not in context


def test_memory_panel_renders_stored_text_as_text_nodes_only():
    index = _index()
    panel = index[index.index("async function loadMemoryList"):
                  index.index("// ── Welcome that reflects what is already here ──")]
    assert "innerHTML" not in panel
    assert "text: m.content" in panel
    assert "method: 'DELETE'" in panel


def test_welcome_shows_counts_but_never_stored_text():
    index = _index()
    welcome = index[index.index("async function refreshWelcome"):
                    index.index("// ── Registry Panel (browse + add agents")]
    assert ".count" in welcome
    assert ".memories" not in welcome and "innerHTML" not in welcome


def test_welcome_copy_is_identical_before_and_after_clear_chat():
    index = _index()
    assert index.count('<h2 id="welcome-title">Your RAPP Brainstem is running on this machine.</h2>') == 2
    assert index.count('id="welcome-lead"') == 2
    assert "I am your local assistant" not in index
