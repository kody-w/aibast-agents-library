#!/usr/bin/env python3
"""Brainstem as one MCP server, so any MCP-capable AI can drive a person's own Brainstem.

Two tools, nothing else:
- brainstem_status  what is running and which agents are loaded (reads /health)
- brainstem_chat    send plain words to the Brainstem and get its answer (POST /chat)

Every job still runs through chat, on the person's device, so the AIBAST pattern holds:
the AI does not get a private tool per agent. The Brainstem decides which agent to call.

This is not a service. The AI client starts it when it needs it and stops it afterwards:

    python3 tools/brainstem_mcp.py            # speaks MCP on stdin/stdout

Standard library only. It talks to one address, the Brainstem's own
(BRAINSTEM_URL, default http://localhost:7071), and keeps nothing on disk.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

NAME = "aibast-brainstem"
VERSION = "0.1.0"
# The initialize handshake these versions share. Newer clients that probe for a
# later protocol get "method not found" and fall back to it.
SUPPORTED = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MAX_TURNS = 40  # messages of this conversation sent back to the Brainstem
NOTE = "Experimental, not an officially supported Microsoft product."

TOOLS = [
    {
        "name": "brainstem_status",
        "title": "Brainstem status",
        "description": ("See whether the person's own Brainstem is running and signed in, and which agents it has "
                        "loaded. Call this before brainstem_chat when you do not yet know what it can do."),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "brainstem_chat",
        "title": "Ask the Brainstem",
        "description": ("Send plain words to the person's own Brainstem and get its answer. The Brainstem picks and "
                        "runs its own agents, so ask for the outcome in a sentence, the way the person would. Messages "
                        "in one session continue the same conversation; set new_conversation to start over. Agents "
                        "can change things on the person's device, so only confirm a change the person agreed to."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "What to ask, in plain words."},
                "new_conversation": {"type": "boolean", "description": "true to forget this session's earlier messages first."},
            },
            "required": ["message"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "openWorldHint": True},
    },
]


def base_url() -> str:
    return (os.environ.get("BRAINSTEM_URL") or "http://localhost:7071").rstrip("/")


class BrainstemError(Exception):
    pass


def _http(path: str, payload: dict | None = None, timeout: int = 300) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(base_url() + path, data=data, method="POST" if data else "GET")
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as exc:
        raw = exc.read()
    except (urllib.error.URLError, OSError) as exc:
        raise BrainstemError(
            f"The Brainstem at {base_url()} did not answer. Ask the person to start it, or to install it from "
            "https://microsoft.github.io/aibast-agents-library/ .") from exc
    try:
        out = json.loads(raw or b"{}")
    except ValueError as exc:
        raise BrainstemError("The Brainstem answered with something that could not be read.") from exc
    if not isinstance(out, dict):
        raise BrainstemError("The Brainstem answered with something that could not be read.")
    return out


class Conversation:
    """This process's one conversation with the Brainstem. Held in memory only."""

    def __init__(self):
        self.history: list = []
        self.session_id = None

    def status(self) -> str:
        h = _http("/health", timeout=30)
        agents = [a if isinstance(a, str) else str(a.get("name", "")) for a in (h.get("agents") or [])]
        if h.get("status") == "ok":
            head = f"The Brainstem at {base_url()} is running and signed in."
        elif h.get("status") == "unauthenticated":
            head = (f"The Brainstem at {base_url()} is running but not signed in. Ask the person to open "
                    f"{base_url()} and sign in with GitHub. Never ask them for a password or a token.")
        else:
            head = f"The Brainstem at {base_url()} answered but is not ready."
        listed = ", ".join(agents) if agents else "none"
        return f"{head}\nVersion: {h.get('version', 'unknown')}\nAgents loaded ({len(agents)}): {listed}\n{NOTE}"

    def chat(self, message, new_conversation=False) -> str:
        if not isinstance(message, str) or not message.strip():
            raise BrainstemError("Give a message to send.")
        if new_conversation:
            self.history, self.session_id = [], None
        payload = {"user_input": message.strip(), "conversation_history": self.history[-MAX_TURNS:]}
        if self.session_id:
            payload["session_id"] = self.session_id
        out = _http("/chat", payload)
        if out.get("error") or "response" not in out:
            raise BrainstemError(f"The Brainstem could not answer: {str(out.get('error') or 'no answer came back')[:400]}")
        reply = str(out.get("response") or "")
        self.session_id = out.get("session_id") or self.session_id
        self.history += [{"role": "user", "content": message.strip()}, {"role": "assistant", "content": reply}]
        logs = str(out.get("agent_logs") or "").strip()
        ran = f"\n\n[Agents that ran in the Brainstem]\n{logs[:2000]}" if logs else ""
        return (reply or "(The Brainstem gave an empty answer.)") + ran


def _text(text: str, error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": error}


def handle(msg, conv: Conversation):
    """One JSON-RPC message in, one reply out (None for a notification)."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        if isinstance(msg, dict) and "method" not in msg and ("result" in msg or "error" in msg):
            return None  # a reply to something we never asked; ignore
        return {"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) else None,
                "error": {"code": -32600, "message": "Invalid request"}}
    method, rid, params = msg["method"], msg.get("id"), msg.get("params") or {}
    if "id" not in msg:
        return None  # notifications (initialized, cancelled, ...) need no reply

    def ok(result):
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    def err(code, message):
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}}

    if not isinstance(params, dict):
        return err(-32602, "params must be an object")
    if method == "initialize":
        asked = params.get("protocolVersion")
        return ok({
            "protocolVersion": asked if asked in SUPPORTED else SUPPORTED[0],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": NAME, "title": "AIBAST Brainstem", "version": VERSION},
            "instructions": ("This drives the person's own Brainstem, an AI agent server on their device. Check "
                             "brainstem_status first, then ask for outcomes through brainstem_chat in plain words. "
                             "Nothing should change on their device without their yes. " + NOTE),
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if not isinstance(args, dict):
            return err(-32602, "arguments must be an object")
        try:
            if name == "brainstem_status":
                return ok(_text(conv.status()))
            if name == "brainstem_chat":
                extra = set(args) - {"message", "new_conversation"}
                if extra:
                    return err(-32602, f"Unknown argument: {sorted(extra)[0]}")
                return ok(_text(conv.chat(args.get("message"), bool(args.get("new_conversation")))))
        except BrainstemError as exc:
            return ok(_text(str(exc), error=True))
        return err(-32602, f"Unknown tool: {name}")
    return err(-32601, f"Method not found: {method}")


def serve(stdin=None, stdout=None) -> int:
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    conv = Conversation()
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            if isinstance(msg, list):  # batches were dropped from the protocol; answer each anyway
                reply = [r for r in (handle(m, conv) for m in msg) if r is not None] or None
            else:
                reply = handle(msg, conv)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(__doc__)
        sys.exit(0 if sys.argv[1] in ("-h", "--help") else 2)
    sys.exit(serve())
