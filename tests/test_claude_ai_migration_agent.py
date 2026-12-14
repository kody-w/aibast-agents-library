"""The agent.py twin of the migration skill: claude.ai project -> agent.py -> Copilot Studio browser route."""
import hashlib
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT = ROOT / "agents" / "@aibast-agents-library" / "templates" / "claude_ai_to_agent_py_to_copilot_studio_migration_agent.py"


def _load():
    spec = importlib.util.spec_from_file_location("migration_agent_under_test", AGENT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _call(mod, tmp_path, **kw):
    return json.loads(mod.ClaudeAiToCopilotStudioMigrationAgent().perform(root=str(tmp_path), **kw))


def _save(mod, tmp_path, **extra):
    return _call(mod, tmp_path, operation="save_project", name="Tidewater Dispatch Helper", project_id="0199abcdef",
                 instructions="Answer ferry questions. api_key=sk-abc123456789012345678901",
                 starters=["When is the first ferry?"],
                 knowledge=[{"name": "schedule.md", "content": "First ferry 06:15."},
                            {"name": "../schedule.md", "content": "Adult fare 4.50."}], **extra)


def test_save_project_keeps_duplicate_names_and_checks_counts(tmp_path):
    mod = _load()
    out = _save(mod, tmp_path, expected_files=3, expected_has_instructions=True)
    assert not out["ok"] and "3 files" in out["summary"]
    kdir = tmp_path / "tidewater-dispatch-helper-0199ab" / "knowledge"
    assert sorted(p.name for p in kdir.iterdir()) == ["schedule (2).md", "schedule.md"]
    assert _save(mod, tmp_path, expected_files=2, expected_has_instructions=True)["ok"]


def test_chats_are_saved_as_brainstem_chat_files_and_empty_ones_skipped(tmp_path):
    mod = _load()
    _save(mod, tmp_path)
    _call(mod, tmp_path, operation="queue_chats", chats=[{"id": "c1"}, {"id": "c2"}])
    out = _call(mod, tmp_path, operation="save_chat", chat_id="c1", project="tidewater", title="Fares",
                turns=[{"role": "user", "content": "You said: fare?"},
                       {"role": "assistant", "content": "Claude responded: 4.50"}])
    assert out["saved"] and out["to_read"] == 1
    chat = json.loads((tmp_path / "tidewater-dispatch-helper-0199ab" / "chats" / "c1.json").read_text())
    assert chat["turns"] == [{"role": "user", "content": "fare?"}, {"role": "assistant", "content": "4.50"}]
    empty = _call(mod, tmp_path, operation="save_chat", chat_id="c2",
                  turns=[{"role": "user", "content": "Send a message to get started."}])
    assert not empty["saved"] and _call(mod, tmp_path, operation="status")["chats_to_read"] == 0


def test_convert_redacts_keys_and_builds_a_working_agent(tmp_path):
    mod = _load()
    _save(mod, tmp_path)
    out = _call(mod, tmp_path, operation="convert", project="tidewater")
    source = Path(out["agent"]).read_text()
    assert "sk-abc1234" not in source
    spec = importlib.util.spec_from_file_location("tidewater_generated", out["agent"])
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    agent = next(v for k, v in vars(gen).items() if k.endswith("Agent") and k != "BasicAgent")()
    assert "06:15" in agent.perform(query="When is the first ferry?")


def test_browser_steps_need_a_screenshot_and_build_the_tutorial(tmp_path):
    mod = _load()
    _save(mod, tmp_path)
    plan = _call(mod, tmp_path, operation="steps", project="tidewater")
    ids = [s["id"] for s in plan["steps"]]
    assert ids.index("new-solution") < ids.index("create-agent") < ids.index("knowledge-01") < ids.index("test-01")
    assert ids[-1] == "draft" and any("brainstm" in d for d in plan["steps"][ids.index("new-solution")]["do"])
    blocked = _call(mod, tmp_path, operation="record", project="tidewater", step="open-projects", saw="list")
    assert not blocked["ok"] and blocked["summary"].startswith("Stopped")
    shot = tmp_path / "shot.png"
    shot.write_bytes(b"\x89PNG\r\n\x1a\n")
    done = _call(mod, tmp_path, operation="record", project="tidewater", step="open-projects",
                 screenshot=str(shot), saw="Projects page lists 2 projects")
    assert done["ok"] and done["next"]["id"] == "open-project"
    out = _call(mod, tmp_path, operation="tutorial", project="tidewater")
    page = Path(out["tutorial"]).read_text()
    assert out["screenshots"] == 1 and 'src="screenshots/01-open-projects.png"' in page
    assert page.count("<section class=step") == len(ids)


def test_brainstem_import_needs_a_yes_and_sends_the_checksum(tmp_path):
    mod = _load()
    _save(mod, tmp_path)
    _call(mod, tmp_path, operation="convert", project="tidewater")
    assert _call(mod, tmp_path, operation="brainstem_import", project="tidewater")["needs_confirmation"]
    seen = {}

    class Stub(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"] = self.path
            seen["body"] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status": "ok"}')

        def log_message(self, *a):
            pass

    server = HTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=server.handle_request, daemon=True).start()
    out = _call(mod, tmp_path, operation="brainstem_import", project="tidewater", confirm=True,
                brainstem_url=f"http://127.0.0.1:{server.server_port}")
    server.server_close()
    agent = next((tmp_path / "tidewater-dispatch-helper-0199ab").glob("*_agent.py")).read_bytes()
    assert out["ok"] and seen["path"] == "/agents/import"
    assert hashlib.sha256(agent).hexdigest().encode() in seen["body"]
