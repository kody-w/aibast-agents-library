"""Move a claude.ai Project into a portable agent.py, then into Copilot Studio.

The agent.py twin of skills/aibast-migrate-to-copilot-studio/SKILL.md. It keeps
the same three hops, the same rules and the same folder layout, and adds a
resumable step list, a proof log and a follow-along tutorial.

1. Read it. The AI reads the project in VS Code's built-in browser, signed in
   as the person, and hands what it read to `save_project` (and `save_chat`).
2. Keep it. `convert` writes <slug>_agent.py; `brainstem_import` adds it to the
   person's Brainstem only with confirm=true.
3. Build it. `steps` lists the Copilot Studio browser-route steps for this
   project, each with what to do, what the page must show and the screenshot
   name. The AI does each step in VS Code's built-in browser and calls `record`
   with the screenshot and what it saw. `tutorial` turns the recorded steps
   into a page a person can follow by hand in their own Copilot Studio.

The browser route is the only route for a migrated assistant: there is no
ready-made export to import, and the code deploy has not always matched the
source. This file never drives a browser, never signs in, never reads cookies
or tokens, and never calls claude.ai or Copilot Studio itself.

One file, two front ends:
- Brainstem loads it as an agent (ClaudeAiToCopilotStudioMigration).
- From a terminal: python3 claude_ai_to_agent_py_to_copilot_studio_migration_agent.py <operation> --json '{...}'
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import sys
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from agents.basic_agent import BasicAgent
except ImportError:
    try:
        from basic_agent import BasicAgent
    except ImportError:  # running as a plain script outside Brainstem
        class BasicAgent:  # type: ignore[no-redef]
            def __init__(self, name=None, metadata=None):
                self.name, self.metadata = name, metadata


__manifest__ = {
    "schema": "rapp-agent/1.0",
    "name": "@aibast-agents-library/claude-ai-to-agent-py-to-copilot-studio-migration",
    "version": "0.1.0",
    "display_name": "claude.ai to agent.py to Copilot Studio migration",
    "description": (
        "Moves a claude.ai Project into a portable agent.py on the person's computer, "
        "then guides its build in their own Copilot Studio through VS Code's built-in "
        "browser, step by step, with screenshots as proof and a follow-along tutorial."
    ),
    "author": "AIBAST",
    "tags": ["migration", "claude-ai", "copilot-studio", "browser-route", "tutorial"],
    "category": "general",
    "quality_tier": "pilot",
    "requires_env": [],
    "dependencies": ["@rapp/basic-agent"],
}

RAW_BASE = "https://raw.githubusercontent.com/microsoft/aibast-agents-library/main/"
OWNER_SKILL = RAW_BASE + "skills/aibast-copilot-studio/SKILL.md"
CONVERTER = "tools/assistant_to_agent.py"
REDACTOR = "docs/experimental/ai-migration/ai_migration_agent.py"
PUBLISHER = {"display_name": "Brainstem", "name": "brainstem", "prefix": "brainstm"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}
SPEAKER_LABELS = re.compile(r"^\s*(You said:|Claude responded:)\s*")
EMPTY_CHAT = "Send a message to get started."

RULES = [
    "The person signs in to claude.ai and to Copilot Studio themselves. Never ask for, type or store a password, "
    "code, cookie or token, and never call either service's private web API. Read only what the page shows.",
    "Ask before you read: list projects by name only, then ask which to move. Open chats only when asked.",
    "Their content stays theirs: save it only on this computer and send it only to their own Copilot Studio. "
    "Never change or delete anything in claude.ai; never choose 'Remove from project'.",
    "Look at every page: review it in VS Code's built-in browser before and after each step, take the "
    "screenshot, and stop when the page does not show what the step expects.",
    "One solution per copilot, named after it, under the Brainstem publisher (name brainstem, prefix brainstm). "
    "Never the Default Solution.",
    "Use a test environment, and stop at Draft. Publishing or sharing needs the person's yes every time.",
    "Build on the browser route. A migrated assistant has no ready-made export, so there is no code fallback.",
]


class MigrationError(Exception):
    pass


# --------------------------------------------------------------- locations
def _root(kw: dict) -> Path:
    base = kw.get("root") or os.environ.get("AIBAST_MIGRATIONS_DIR") or "~/.brainstem/migrations"
    path = Path(base).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:60] or "assistant"


def _project_dir(kw: dict, must_exist: bool = True) -> Path:
    name = str(kw.get("project") or "").strip()
    if not name:
        raise MigrationError("Say which project.")
    root = _root(kw)
    direct = root / name
    if direct.is_dir() and (direct / "assistant.json").exists():
        return direct
    wanted = _slug(name)
    for folder in sorted(root.iterdir()):
        meta = folder / "assistant.json"
        if folder.is_dir() and meta.exists():
            if folder.name.startswith(wanted) or _slug(_read_json(meta).get("name", "")) == wanted:
                return folder
    if must_exist:
        raise MigrationError(f"No saved project called {name!r}. Save it first.")
    return root / wanted


def _read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {} if default is None else default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_filename(name: str) -> str:
    base = os.path.basename(str(name).replace("\\", "/")).strip().strip(".")
    base = re.sub(r"[\x00-\x1f]", "", base)
    if not base:
        raise MigrationError("A knowledge file has no name.")
    return base


# ------------------------------------------------------------ hop 1: read
def save_project(kw: dict) -> dict:
    name = str(kw.get("name") or "").strip()
    if not name:
        raise MigrationError("The project needs its name, as shown on the page.")
    pid = re.sub(r"[^a-z0-9]", "", str(kw.get("project_id") or "").lower())[:6]
    root = _root(kw)
    folder = root / (_slug(name) + (f"-{pid}" if pid else ""))
    kdir = folder / "knowledge"
    kdir.mkdir(parents=True, exist_ok=True)
    meta = {"name": name, "description": str(kw.get("description") or ""),
            "starters": [str(s) for s in (kw.get("starters") or [])][:5]}
    if kw.get("project_url"):
        meta["source_url"] = str(kw["project_url"])
    _write_json(folder / "assistant.json", meta)
    instructions = str(kw.get("instructions") or "")
    (folder / "instructions.md").write_text(instructions, encoding="utf-8")

    written = []
    for item in kw.get("knowledge") or []:
        fname = _safe_filename(item.get("name", ""))
        target = kdir / fname
        stem, suffix, n = target.stem, target.suffix, 2
        while target.name in written:
            target = kdir / f"{stem} ({n}){suffix}"
            n += 1
        target.write_text(str(item.get("content") or ""), encoding="utf-8")
        written.append(target.name)

    files_now = sorted(p.name for p in kdir.iterdir() if p.is_file())
    problems = []
    expected_files = kw.get("expected_files")
    if expected_files is not None and int(expected_files) != len(files_now):
        problems.append(f"the page shows {expected_files} files but the folder has {len(files_now)}")
    expected_instr = kw.get("expected_has_instructions")
    if expected_instr is not None and bool(expected_instr) != bool(instructions.strip()):
        problems.append("the page and the folder disagree on whether it has instructions")
    return {"ok": not problems, "project": folder.name, "folder": str(folder),
            "knowledge_files": len(files_now), "has_instructions": bool(instructions.strip()),
            "problems": problems,
            "summary": (f"Saved {name}: {len(files_now)} knowledge file(s), "
                        f"{'with' if instructions.strip() else 'no'} instructions."
                        + (" Counts do not match: " + "; ".join(problems) + "." if problems else ""))}


def queue_chats(kw: dict) -> dict:
    root = _root(kw)
    state = _read_json(root / "_chat_queue.json", {"queue": [], "done": [], "empty": []})
    known = {c["id"] for c in state["queue"]} | set(state["done"]) | set(state["empty"])
    added = 0
    for chat in kw.get("chats") or []:
        cid = str(chat.get("id") or "").strip()
        if cid and cid not in known:
            state["queue"].append({"id": cid, "title": str(chat.get("title") or ""),
                                   "project": str(chat.get("project") or "")})
            known.add(cid)
            added += 1
    _write_json(root / "_chat_queue.json", state)
    return {"ok": True, "added": added, "to_read": len(state["queue"]),
            "next_batch": state["queue"][:60],
            "summary": f"{added} chat(s) added; {len(state['queue'])} still to read."}


def save_chat(kw: dict) -> dict:
    root = _root(kw)
    cid = str(kw.get("chat_id") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", cid):
        raise MigrationError("The chat needs its id from the chat's address.")
    turns = []
    for turn in kw.get("turns") or []:
        role = "assistant" if str(turn.get("role")) == "assistant" else "user"
        content = SPEAKER_LABELS.sub("", str(turn.get("content") or "")).strip()
        if content:
            turns.append({"role": role, "content": content})
    state = _read_json(root / "_chat_queue.json", {"queue": [], "done": [], "empty": []})
    state["queue"] = [c for c in state["queue"] if c["id"] != cid]
    if not turns or (len(turns) == 1 and turns[0]["content"] == EMPTY_CHAT):
        if cid not in state["empty"]:
            state["empty"].append(cid)
        _write_json(root / "_chat_queue.json", state)
        return {"ok": True, "saved": False, "summary": "That chat is empty; listed, not saved."}
    if kw.get("project"):
        folder = _project_dir(kw) / "chats"
    else:
        folder = root / "_chats" / "chats"
    record = {"exported_at": _now(), "session_id": cid, "brainstem_version": "migrated",
              "model": "unknown", "title": str(kw.get("title") or ""), "turns": turns}
    _write_json(folder / f"{cid}.json", record)
    if cid not in state["done"]:
        state["done"].append(cid)
    _write_json(root / "_chat_queue.json", state)
    return {"ok": True, "saved": True, "turns": len(turns), "to_read": len(state["queue"]),
            "summary": f"Saved the chat ({len(turns)} turns); {len(state['queue'])} still to read."}


# ------------------------------------------------------------ hop 2: keep
def _library_file(rel: str) -> Path:
    """The converter and redaction rules, from this checkout or downloaded once from the library."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / rel
        if candidate.exists():
            return candidate
    cache = Path(os.environ.get("AIBAST_LIBRARY_CACHE") or "~/.brainstem/aibast-library-cache").expanduser()
    target = cache / rel
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(RAW_BASE + rel, timeout=60) as resp:
            target.write_bytes(resp.read())
    return target


def convert(kw: dict) -> dict:
    folder = _project_dir(kw)
    _library_file(REDACTOR)
    spec = importlib.util.spec_from_file_location("aibast_assistant_to_agent", _library_file(CONVERTER))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    out = module.build(folder)
    name = Path(out["agent"]).name
    run_log = _read_json(_run_path(folder), {"records": {}})
    run_log["records"]["convert"] = {"at": _now(), "ok": True, "saw": f"Wrote {name}."}
    _write_json(_run_path(folder), run_log)
    msg = f"Wrote {name} with {len(out['knowledge_embedded'])} knowledge file(s) inside."
    if out["not_embedded"]:
        msg += f" Upload these directly in Copilot Studio: {', '.join(out['not_embedded'])}."
    return {"ok": True, "project": folder.name, **out, "summary": msg}


def brainstem_import(kw: dict) -> dict:
    folder = _project_dir(kw)
    agents = sorted(folder.glob("*_agent.py"))
    if not agents:
        raise MigrationError("Convert it first.")
    agent = agents[0]
    if not kw.get("confirm"):
        return {"ok": False, "needs_confirmation": True,
                "summary": f"This adds {agent.name} to your Brainstem. Confirm to continue."}
    url = (kw.get("brainstem_url") or os.environ.get("BRAINSTEM_URL") or "http://localhost:7071").rstrip("/")
    data = agent.read_bytes()
    boundary = uuid.uuid4().hex
    body = b"".join([
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{agent.name}\"\r\n"
        "Content-Type: text/x-python\r\n\r\n".encode(), data,
        f"\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"sha256\"\r\n\r\n"
        f"{hashlib.sha256(data).hexdigest()}\r\n--{boundary}--\r\n".encode(),
    ])
    req = urllib.request.Request(url + "/agents/import", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            reply = json.loads(resp.read() or b"{}")
    except Exception as exc:  # noqa: BLE001
        raise MigrationError(f"The Brainstem did not take it: {exc}")
    starters = _read_json(folder / "assistant.json").get("starters", [])
    return {"ok": True, "agent": agent.name, "brainstem": reply, "ask_in_brainstem_chat": starters,
            "summary": f"Added {agent.name} to your Brainstem. Ask its sample questions in the Brainstem chat page."}


# ----------------------------------------------------------- the step list
def _step(sid, hop, title, do, check, page=""):
    return {"id": sid, "hop": hop, "title": title, "do": do, "check": check, "page": page}


def build_steps(folder: Path) -> list[dict]:
    meta = _read_json(folder / "assistant.json")
    name = meta.get("name") or folder.name
    kdir = folder / "knowledge"
    files = sorted(p.name for p in kdir.iterdir() if p.is_file()) if kdir.is_dir() else []
    starters = meta.get("starters") or []
    agent_files = sorted(p.name for p in folder.glob("*_agent.py"))
    agent_file = agent_files[0] if agent_files else f"{_slug(name).replace('-', '_')}_agent.py"
    has_instr = bool((folder / "instructions.md").exists() and (folder / "instructions.md").read_text(
        encoding="utf-8").strip())

    steps = [
        _step("open-projects", "read", "Open your claude.ai projects",
              ["Open https://claude.ai/projects. Sign in if asked."],
              ["The Projects page lists your projects by name."], "https://claude.ai/projects"),
        _step("open-project", "read", f"Open the project '{name}'",
              [f"Choose '{name}' in the list."],
              [f"The page heading reads '{name}'.", f"Context shows {len(files)} file(s)."],
              meta.get("source_url", "")),
    ]
    if has_instr:
        steps.append(_step("copy-instructions", "read", "Copy its instructions",
                           ["Choose Edit instructions.", "Select all the text in the box and copy it.",
                            "Close the box without saving (Escape)."],
                           ["The box holds the same text as instructions.md."]))
    steps.append(_step("open-context", "read", "Open its knowledge files",
                       ["Choose Show context."],
                       [f"The Context list shows {len(files)} file(s)."]))
    for i, f in enumerate(files, 1):
        steps.append(_step(f"read-file-{i:02d}", "read", f"Read the file '{f}'",
                           [f"Open '{f}' in the Context list.",
                            "If it opens in Preview, switch the view to Code.",
                            "Copy every line. Never choose Remove from project."],
                           [f"The file view shows '{f}'."]))
    steps += [
        _step("convert", "keep", "Keep it as agent.py",
              [f"Run the converter on the saved folder. It writes {agent_file}."],
              [f"{agent_file} exists next to instructions.md and knowledge/."]),
        _step("brainstem-test", "keep", "Try it in your Brainstem (optional)",
              ["With your yes, import the agent.py into your Brainstem.",
               "Ask each sample question in the Brainstem chat page."],
              ["The Brainstem answers from your project's knowledge."], "http://localhost:7071/"),
        _step("open-studio", "build", "Open Copilot Studio in a test environment",
              ["Open https://copilotstudio.microsoft.com. Sign in if asked.",
               "Pick a test environment in the environment menu (top right)."],
              ["The environment menu shows the test environment, not production."],
              "https://copilotstudio.microsoft.com"),
        _step("new-solution", "build", f"Create the solution '{name}'",
              ["Open Solutions (in Copilot Studio's menu, or at make.powerapps.com).",
               f"Choose + New solution and name it '{name}'.",
               f"Next to Publisher pick '{PUBLISHER['display_name']}'. The first time, choose + New publisher: "
               f"display name {PUBLISHER['display_name']}, name {PUBLISHER['name']}, prefix {PUBLISHER['prefix']}.",
               "Tick Set as your preferred solution, then Create."],
              [f"The Solutions list shows '{name}' with publisher {PUBLISHER['display_name']}."]),
        _step("create-agent", "build", f"Create the agent '{name}'",
              ["Choose Create, then New agent, and skip to configure.", f"Name it '{name}'.",
               f"Before the first save, open Settings and confirm Solution is '{name}'."],
              [f"The agent page shows '{name}'.", f"Its settings show solution '{name}'."]),
        _step("instructions", "build", "Paste the instructions",
              ["Paste the full text of instructions.md into Instructions, then Save."
               if has_instr else "The project had no instructions; write one line saying what it is for, then Save."],
              ["The saved Instructions box starts and ends with the same lines as instructions.md."]),
        _step("remove-web-search", "build", "Turn off web search",
              ["In Knowledge (or Settings, Generative AI), turn off web search and any tool the project did not use."],
              ["Web search shows as off."]),
    ]
    for i, f in enumerate(files, 1):
        steps.append(_step(f"knowledge-{i:02d}", "build", f"Upload knowledge: {f}",
                           ["Choose + Add knowledge, then upload the file from knowledge/.",
                            f"Pick '{f}' and add it."],
                           [f"'{f}' is listed under Knowledge and finishes processing (Ready)."]))
    for i, q in enumerate(starters, 1):
        steps.append(_step(f"test-{i:02d}", "build", f"Test question {i}",
                           [f"Open Test (the test pane) and ask: {q}",
                            "Compare the answer with the original project's (and the Brainstem's) answer."],
                           ["The answer uses the project's knowledge and agrees with the original."]))
    steps += [
        _step("check-solution", "build", "Check the solution holds the agent",
              [f"Open Solutions, then '{name}'."],
              [f"'{name}' lists the agent.", f"Its publisher is {PUBLISHER['display_name']}.",
               "If the agent is missing, use Add existing, then Agent."]),
        _step("draft", "build", "Stop at Draft",
              ["Leave it unpublished. Publish or share only with the person's yes."],
              ["The agent shows as Draft."]),
    ]
    for n, step in enumerate(steps, 1):
        step["n"] = n
        step["do"] = [d for d in step["do"] if d]
        step["screenshot"] = f"{n:02d}-{step['id']}.jpg"
    return steps


def _run_path(folder: Path) -> Path:
    return folder / "copilot-studio" / "run.json"


def steps(kw: dict) -> dict:
    folder = _project_dir(kw)
    run = _read_json(_run_path(folder), {"records": {}})
    out = []
    for s in build_steps(folder):
        rec = run["records"].get(s["id"])
        s["status"] = ("done" if rec and rec.get("ok") else "blocked" if rec else "to do")
        out.append(s)
    nxt = next((s for s in out if s["status"] != "done"), None)
    return {"ok": True, "project": folder.name, "rules": RULES, "owner_skill": OWNER_SKILL,
            "steps": out, "next": nxt,
            "summary": (f"{sum(s['status'] == 'done' for s in out)} of {len(out)} steps done."
                        + (f" Next: {nxt['title']}." if nxt else " All steps done."))}


def record(kw: dict) -> dict:
    folder = _project_dir(kw)
    sid = str(kw.get("step") or "")
    catalog = {s["id"]: s for s in build_steps(folder)}
    if sid not in catalog:
        raise MigrationError(f"Unknown step {sid!r}.")
    step = catalog[sid]
    ok = bool(kw.get("ok", True))
    rec = {"at": _now(), "ok": ok, "saw": str(kw.get("saw") or "")}
    if kw.get("answer"):
        rec["answer"] = str(kw["answer"])
    shot = kw.get("screenshot")
    if shot:
        src = Path(str(shot)).expanduser()
        if not src.is_file() or src.suffix.lower() not in IMAGE_SUFFIXES:
            raise MigrationError("The screenshot must be a .png or .jpg file on this computer.")
        dest = folder / "copilot-studio" / "screenshots" / (Path(step["screenshot"]).stem + src.suffix.lower())
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        rec["screenshot"] = dest.name
    elif step["hop"] in ("read", "build"):
        rec["ok"] = ok = False
        rec["saw"] = (rec["saw"] + " (no screenshot)").strip()
    run = _read_json(_run_path(folder), {"records": {}})
    run["records"][sid] = rec
    _write_json(_run_path(folder), run)
    if not ok:
        return {"ok": False, "step": sid,
                "summary": ("Stopped: " + (rec["saw"] or "the page did not match") +
                            f". Fix it, then record '{step['title']}' again. Expected: " + " ".join(step["check"]))}
    return {"ok": True, "step": sid, **{k: v for k, v in steps(kw).items() if k in ("next", "summary")}}


def status(kw: dict) -> dict:
    root = _root(kw)
    if kw.get("project"):
        return steps(kw)
    projects = []
    for folder in sorted(p for p in root.iterdir() if (p / "assistant.json").exists()):
        run = _read_json(_run_path(folder), {"records": {}})
        total = len(build_steps(folder))
        done = sum(1 for r in run["records"].values() if r.get("ok"))
        projects.append({"project": folder.name, "agent_py": bool(list(folder.glob("*_agent.py"))),
                         "steps_done": done, "steps": total})
    queue = _read_json(root / "_chat_queue.json", {"queue": [], "done": [], "empty": []})
    return {"ok": True, "projects": projects, "chats_saved": len(queue["done"]),
            "chats_empty": len(queue["empty"]), "chats_to_read": len(queue["queue"]),
            "summary": (f"{len(projects)} project(s) saved, "
                        f"{sum(p['agent_py'] for p in projects)} with agent.py, "
                        f"{sum(p['steps_done'] == p['steps'] for p in projects)} fully built; "
                        f"{len(queue['queue'])} chat(s) still to read.")}


# ------------------------------------------------------------ the tutorial
HOPS = {"read": "1. Read it from claude.ai", "keep": "2. Keep it as agent.py",
        "build": "3. Build it in Copilot Studio"}


def tutorial(kw: dict) -> dict:
    folder = _project_dir(kw)
    meta = _read_json(folder / "assistant.json")
    name = meta.get("name") or folder.name
    run = _read_json(_run_path(folder), {"records": {}})
    out_dir = folder / "copilot-studio"
    out_dir.mkdir(parents=True, exist_ok=True)
    all_steps = build_steps(folder)
    md = [f"# Move '{name}' from claude.ai to Copilot Studio, by hand", "",
          "Follow these steps in your own browser. Each picture shows what the page looked like "
          "when this was done in VS Code's built-in browser.", ""]
    body, hop = [], None
    shots = 0
    for s in all_steps:
        rec = run["records"].get(s["id"], {})
        if s["hop"] != hop:
            hop = s["hop"]
            md += [f"## {HOPS[hop]}", ""]
            body.append(f"<h2>{html.escape(HOPS[hop])}</h2>")
        md.append(f"### Step {s['n']}. {s['title']}")
        md += [f"- {d}" for d in s["do"]]
        md.append("")
        md.append("**You should see:** " + " ".join(s["check"]))
        if rec.get("answer"):
            md.append(f"\n**Answer we got:** {rec['answer']}")
        img = rec.get("screenshot")
        if img:
            shots += 1
            md.append(f"\n![Step {s['n']}: {s['title']}](screenshots/{img})")
        md.append("")
        body.append(
            f"<section class=step id=\"{html.escape(s['id'])}\"><h3>Step {s['n']}. {html.escape(s['title'])}</h3>"
            "<ol>" + "".join(f"<li>{html.escape(d)}</li>" for d in s["do"]) + "</ol>"
            f"<p class=check><strong>You should see:</strong> {html.escape(' '.join(s['check']))}</p>"
            + (f"<p class=answer><strong>Answer we got:</strong> {html.escape(rec['answer'])}</p>"
               if rec.get("answer") else "")
            + (f"<figure><img src=\"screenshots/{html.escape(img)}\" alt=\"Step {s['n']}: "
               f"{html.escape(s['title'])}\" loading=lazy><figcaption>{html.escape(rec.get('saw', ''))}"
               "</figcaption></figure>" if img else "<p class=pending>No screenshot yet.</p>")
            + "</section>")
    md += ["---", "", "These screenshots come from your own accounts. Check them for private details "
           "before you share this tutorial."]
    (out_dir / "TUTORIAL.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    page = (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content=\"width=device-width, initial-scale=1\">"
        f"<title>{html.escape(name)}: claude.ai to Copilot Studio, by hand</title><style>"
        "body{font:16px/1.55 system-ui,sans-serif;max-width:1000px;margin:2rem auto;padding:0 1rem;color:#1b1b1b}"
        "h2{margin-top:2.5rem;border-bottom:2px solid #0f6cbd}.step{margin:1.5rem 0}"
        "figure{margin:.75rem 0}img{max-width:100%;border:1px solid #ccc;border-radius:6px}"
        "figcaption{font-size:.9rem;color:#555}.pending{color:#8a6d00}.check{background:#f3f8fd;padding:.5rem}"
        f"</style></head><body><h1>Move '{html.escape(name)}' from claude.ai to Copilot Studio, by hand</h1>"
        "<p>Follow these steps in your own browser. Each picture shows what the page looked like when this "
        "was done in VS Code's built-in browser.</p>" + "".join(body) +
        "<p><em>These screenshots come from your own accounts. Check them for private details before you "
        "share this tutorial.</em></p></body></html>")
    (out_dir / "tutorial.html").write_text(page, encoding="utf-8")
    return {"ok": True, "tutorial": str(out_dir / "tutorial.html"), "markdown": str(out_dir / "TUTORIAL.md"),
            "steps": len(all_steps), "screenshots": shots,
            "summary": f"Wrote the tutorial: {len(all_steps)} steps, {shots} with screenshots."}


def start(kw: dict) -> dict:
    root = _root(kw)
    state = _read_json(root / "_projects.json", {})
    if kw.get("projects"):
        state["listed"] = [str(p) for p in kw["projects"]]
    if kw.get("chosen"):
        state["chosen"] = [str(p) for p in kw["chosen"]]
    _write_json(root / "_projects.json", state)
    if not state.get("listed"):
        nxt = ("Open https://claude.ai/projects in VS Code's built-in browser, let the person sign in, read the "
               "project names from the page, and call start again with projects=[names].")
    elif not state.get("chosen"):
        nxt = "Show the person the project names and ask which to move. Call start with chosen=[names]."
    else:
        nxt = ("For each chosen project, read it in the browser and call save_project, then convert, then "
               "steps to build it in Copilot Studio.")
    return {"ok": True, "rules": RULES, "listed": state.get("listed", []), "chosen": state.get("chosen", []),
            "folder": str(root), "next": nxt, "summary": nxt}


OPERATIONS = {"start": start, "save_project": save_project, "queue_chats": queue_chats, "save_chat": save_chat,
              "convert": convert, "brainstem_import": brainstem_import, "steps": steps, "record": record,
              "status": status, "tutorial": tutorial}


def run(kw: dict) -> dict:
    op = kw.get("operation") or "status"
    try:
        if op not in OPERATIONS:
            raise MigrationError(f"Unknown operation {op!r}.")
        return OPERATIONS[op](kw)
    except MigrationError as exc:
        return {"ok": False, "summary": str(exc)}


# ------------------------------------------------------------ Brainstem side
class ClaudeAiToCopilotStudioMigrationAgent(BasicAgent):
    def __init__(self):
        self.name = "ClaudeAiToCopilotStudioMigration"
        self.metadata = {
            "name": self.name,
            "description": (
                "Moves the person's claude.ai Projects into portable agent.py files on their computer and then "
                "into their own Copilot Studio, built through VS Code's built-in browser while they watch. "
                "You read pages in the browser; this keeps the files, the step list, the screenshot proof and "
                "the tutorial. Order: start, save_project (and queue_chats/save_chat if they want chats), "
                "convert, brainstem_import (confirm=true only after a yes), steps, then for each step do it in "
                "the browser and call record with the screenshot, then tutorial. status shows progress."),
            "parameters": {
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": sorted(OPERATIONS)},
                    "project": {"type": "string", "description": "Saved project name or folder"},
                    "projects": {"type": "array", "items": {"type": "string"},
                                 "description": "start: project names read from the Projects page"},
                    "chosen": {"type": "array", "items": {"type": "string"},
                               "description": "start: the projects the person chose to move"},
                    "name": {"type": "string", "description": "save_project: the project's name"},
                    "project_id": {"type": "string", "description": "save_project: id from the project's address"},
                    "project_url": {"type": "string"},
                    "description": {"type": "string"},
                    "instructions": {"type": "string", "description": "save_project: instructions, word for word"},
                    "starters": {"type": "array", "items": {"type": "string"}},
                    "knowledge": {"type": "array", "items": {"type": "object", "properties": {
                        "name": {"type": "string"}, "content": {"type": "string"}}},
                        "description": "save_project: every knowledge file, word for word"},
                    "expected_files": {"type": "integer", "description": "save_project: file count the page shows"},
                    "expected_has_instructions": {"type": "boolean"},
                    "chats": {"type": "array", "items": {"type": "object"},
                              "description": "queue_chats: [{id, title, project}]"},
                    "chat_id": {"type": "string"},
                    "title": {"type": "string"},
                    "turns": {"type": "array", "items": {"type": "object"},
                              "description": "save_chat: [{role, content}] oldest first"},
                    "step": {"type": "string", "description": "record: the step id from steps"},
                    "screenshot": {"type": "string", "description": "record: path to the screenshot file"},
                    "saw": {"type": "string", "description": "record: what the page showed, in plain words"},
                    "ok": {"type": "boolean", "description": "record: false when the page did not match"},
                    "answer": {"type": "string", "description": "record: the copilot's answer on a test step"},
                    "confirm": {"type": "boolean", "description": "brainstem_import: true only after a yes"},
                },
                "required": ["operation"],
            },
        }
        super().__init__(name=self.name, metadata=self.metadata)

    def perform(self, **kw) -> str:
        return json.dumps(run(kw), ensure_ascii=False)


# ---------------------------------------------------------------- CLI side
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="claude.ai to agent.py to Copilot Studio migration.")
    ap.add_argument("operation", choices=sorted(OPERATIONS))
    ap.add_argument("--project", default="")
    ap.add_argument("--json", default="{}", help="other arguments as a JSON object")
    a = ap.parse_args(argv)
    kw = json.loads(a.json)
    kw["operation"] = a.operation
    if a.project:
        kw["project"] = a.project
    out = run(kw)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0 if out.get("ok") or out.get("needs_confirmation") else 1


if __name__ == "__main__":
    sys.exit(main())
