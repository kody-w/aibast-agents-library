"""The MCP adapter: two tools, everything through /chat, nothing kept, plain errors."""
import http.server
import importlib.util
import io
import json
import pathlib
import re
import subprocess
import sys
import threading

import pytest

FILE = pathlib.Path(__file__).resolve().parents[1] / "tools" / "brainstem_mcp.py"


@pytest.fixture()
def bm():
    spec = importlib.util.spec_from_file_location("brainstem_mcp", FILE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _rpc(bm, conv, method, params=None, rid=1):
    return bm.handle({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}, conv)


def test_initialize_echoes_a_known_version_and_falls_back_for_an_unknown_one(bm):
    conv = bm.Conversation()
    known = _rpc(bm, conv, "initialize", {"protocolVersion": "2025-03-26"})["result"]
    assert known["protocolVersion"] == "2025-03-26" and known["capabilities"] == {"tools": {}}
    assert known["serverInfo"]["name"] == "aibast-brainstem"
    newer = _rpc(bm, conv, "initialize", {"protocolVersion": "2099-01-01"})["result"]
    assert newer["protocolVersion"] == bm.SUPPORTED[0]


def test_exactly_two_tools_and_each_has_a_closed_schema(bm):
    tools = _rpc(bm, bm.Conversation(), "tools/list")["result"]["tools"]
    assert [t["name"] for t in tools] == ["brainstem_status", "brainstem_chat"]
    for tool in tools:
        assert tool["inputSchema"]["type"] == "object" and tool["inputSchema"]["additionalProperties"] is False
        assert len(tool["description"]) > 60
    assert tools[0]["annotations"]["readOnlyHint"] is True
    assert tools[1]["inputSchema"]["required"] == ["message"]


def test_notifications_get_no_reply_and_unknown_methods_are_refused(bm):
    conv = bm.Conversation()
    assert bm.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, conv) is None
    assert _rpc(bm, conv, "ping")["result"] == {}
    assert _rpc(bm, conv, "server/discover")["error"]["code"] == -32601
    assert _rpc(bm, conv, "resources/list")["error"]["code"] == -32601
    assert bm.handle({"id": 3, "method": "ping"}, conv)["error"]["code"] == -32600
    assert bm.handle({"jsonrpc": "2.0", "id": 9, "result": {}}, conv) is None


def test_status_reports_running_signed_out_and_down(bm, monkeypatch):
    conv = bm.Conversation()
    monkeypatch.setattr(bm, "_http", lambda path, payload=None, timeout=300: {"status": "ok", "version": "1", "agents": ["A", "B"]})
    text = _rpc(bm, conv, "tools/call", {"name": "brainstem_status"})["result"]["content"][0]["text"]
    assert "running and signed in" in text and "Agents loaded (2): A, B" in text
    monkeypatch.setattr(bm, "_http", lambda path, payload=None, timeout=300: {"status": "unauthenticated", "agents": []})
    text = _rpc(bm, conv, "tools/call", {"name": "brainstem_status"})["result"]["content"][0]["text"]
    assert "not signed in" in text and "Never ask them for a password or a token" in text

    def down(path, payload=None, timeout=300):
        raise bm.BrainstemError("The Brainstem did not answer.")
    monkeypatch.setattr(bm, "_http", down)
    out = _rpc(bm, conv, "tools/call", {"name": "brainstem_status"})["result"]
    assert out["isError"] is True and "did not answer" in out["content"][0]["text"]


def test_chat_goes_through_chat_and_carries_the_conversation(bm, monkeypatch):
    sent = []

    def fake(path, payload=None, timeout=300):
        sent.append((path, json.loads(json.dumps(payload))))
        return {"response": f"answer {len(sent)}", "session_id": "s-1", "agent_logs": "HackerNews ran"}
    monkeypatch.setattr(bm, "_http", fake)
    conv = bm.Conversation()
    first = _rpc(bm, conv, "tools/call", {"name": "brainstem_chat", "arguments": {"message": " hello "}})["result"]
    assert first["isError"] is False and first["content"][0]["text"].startswith("answer 1")
    assert "HackerNews ran" in first["content"][0]["text"]
    _rpc(bm, conv, "tools/call", {"name": "brainstem_chat", "arguments": {"message": "again"}})
    assert [p for p, _ in sent] == ["/chat", "/chat"]
    assert sent[0][1] == {"user_input": "hello", "conversation_history": []}
    assert sent[1][1]["session_id"] == "s-1"
    assert sent[1][1]["conversation_history"] == [
        {"role": "user", "content": "hello"}, {"role": "assistant", "content": "answer 1"}]
    _rpc(bm, conv, "tools/call", {"name": "brainstem_chat", "arguments": {"message": "fresh", "new_conversation": True}})
    assert sent[2][1] == {"user_input": "fresh", "conversation_history": []}


def test_history_sent_back_is_bounded(bm, monkeypatch):
    sizes = []

    def fake(path, payload=None, timeout=300):
        sizes.append(len(payload["conversation_history"]))
        return {"response": "ok", "session_id": "s"}
    monkeypatch.setattr(bm, "_http", fake)
    conv = bm.Conversation()
    for i in range(bm.MAX_TURNS):
        conv.chat(f"m{i}")
    assert max(sizes) == bm.MAX_TURNS


def test_chat_errors_are_tool_errors_and_do_not_enter_the_conversation(bm, monkeypatch):
    monkeypatch.setattr(bm, "_http", lambda path, payload=None, timeout=300: {"error": "Copilot auth failed"})
    conv = bm.Conversation()
    out = _rpc(bm, conv, "tools/call", {"name": "brainstem_chat", "arguments": {"message": "hi"}})["result"]
    assert out["isError"] is True and "Copilot auth failed" in out["content"][0]["text"]
    assert conv.history == []
    empty = _rpc(bm, conv, "tools/call", {"name": "brainstem_chat", "arguments": {"message": "  "}})["result"]
    assert empty["isError"] is True


def test_bad_tool_calls_are_protocol_errors(bm):
    conv = bm.Conversation()
    assert _rpc(bm, conv, "tools/call", {"name": "delete_everything"})["error"]["code"] == -32602
    assert _rpc(bm, conv, "tools/call", {"name": "brainstem_chat", "arguments": {"message": "x", "url": "http://evil"}})["error"]["code"] == -32602
    assert _rpc(bm, conv, "tools/call", {"name": "brainstem_chat", "arguments": "x"})["error"]["code"] == -32602


def test_serve_survives_garbage_lines(bm):
    lines = ["not json", "", json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}),
             json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})]
    out = io.StringIO()
    assert bm.serve(io.StringIO("\n".join(lines) + "\n"), out) == 0
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r.get("error", {}).get("code") for r in replies] == [-32700, None]
    assert replies[1] == {"jsonrpc": "2.0", "id": 1, "result": {}}


def test_only_the_standard_library_and_one_address(bm):
    source = FILE.read_text(encoding="utf-8")
    imports = {line.split()[1].split(".")[0] for line in source.splitlines() if line.startswith(("import ", "from "))}
    assert imports <= {"__future__", "json", "os", "sys", "urllib"}
    assert not re.search(r"(?<![\w.])open\(", source) and "subprocess" not in source


class _Stub(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send({"status": "ok", "version": "9.9", "agents": ["ContextMemory"]})

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._send({"response": "heard: " + data["user_input"], "session_id": "s-1"})


def test_end_to_end_over_stdio_against_a_stand_in_brainstem():
    server = http.server.HTTPServer(("127.0.0.1", 0), _Stub)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "brainstem_status", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "brainstem_chat", "arguments": {"message": "hi"}}},
        ]
        run = subprocess.run(
            [sys.executable, str(FILE)], input="\n".join(json.dumps(r) for r in requests) + "\n",
            capture_output=True, text=True, timeout=60,
            env={"BRAINSTEM_URL": f"http://127.0.0.1:{server.server_port}", "PATH": "/usr/bin:/bin"})
    finally:
        server.shutdown()
    replies = [json.loads(line) for line in run.stdout.splitlines()]
    assert [r["id"] for r in replies] == [1, 2, 3], run.stderr
    assert replies[0]["result"]["protocolVersion"] == "2025-06-18"
    assert "Agents loaded (1): ContextMemory" in replies[1]["result"]["content"][0]["text"]
    assert replies[2]["result"]["content"][0]["text"] == "heard: hi"
