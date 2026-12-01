"""Skill import: turn an Agent Skill (a SKILL.md file) into an agent in the person's own Brainstem.

A skill is a page of instructions. This wraps that page, unchanged, in one small agent file,
so the Brainstem offers it to the model like any other agent and it stays for the next AI.
The skill's text is kept as data: nothing in it is run when the agent is made or loaded.

One file, two front ends:
- Brainstem loads it as an agent (SkillImport), so any AI runs it through chat.
- From a terminal:
  python3 skill_import_agent.py <look|plan|add|undo|list> [SKILL.md] [--name NAME] [--yes]

It talks to a Brainstem only over its public addresses (/health, /agents). It changes
nothing unless --yes is given, and it never replaces or removes an agent file it did not make.
Only the SKILL.md page comes across: scripts and other files a skill ships with do not.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from basic_agent import BasicAgent
except ImportError:  # running as a plain script outside Brainstem
    class BasicAgent:  # type: ignore[no-redef]
        def __init__(self, name=None, metadata=None):
            self.name, self.metadata = name, metadata


__manifest__ = {
    "schema": "rapp-agent/1.0",
    "name": "@aibast-agents-library/skill-import",
    "version": "0.1.0",
    "display_name": "Skill Import",
    "description": (
        "Turns an Agent Skill (a SKILL.md page of instructions) into an agent in the person's own Brainstem, "
        "and removes it again on request. The skill's text is kept as data and never run."
    ),
    "author": "AIBAST",
    "tags": ["skills", "brainstem", "import"],
    "category": "general",
    "quality_tier": "community",
    "requires_env": [],
    "dependencies": ["@rapp/basic-agent"],
}

VERBS = ("look", "plan", "add", "undo", "list")
MARK = "aibast-skill-import/1"
MAX_CHARS = 48000
DISCLAIMER = ("This is an experimental project managed by a v-team from the Artificial Intelligence Business Applications "
              "Specialist Team (AIBAST), not an officially supported Microsoft product.")


class SkillError(Exception):
    pass


# ── Reading the skill ─────────────────────────────────────────────────────────

def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        value = value[1:-1]
    return value.strip()


def parse(text: str) -> dict:
    """Read a SKILL.md: the name and description from its front matter, and the page itself."""
    if not isinstance(text, str) or not text.strip():
        raise SkillError("There is no skill text to read.")
    if len(text) > MAX_CHARS:
        raise SkillError(f"This skill is too long to bring in ({len(text)} characters; the limit is {MAX_CHARS}).")
    text = text.replace("\r\n", "\n").lstrip("﻿")
    lines = text.split("\n")
    if lines[0].strip() != "---":
        raise SkillError("This does not look like a skill: it has no front matter with a name and description.")
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        raise SkillError("This skill's front matter is not closed.") from None
    fields, key = {}, None
    for line in lines[1:end]:
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            key, value = m.group(1), m.group(2).strip()
            fields[key] = "" if value in (">", "|", ">-", "|-", ">+", "|+") else _unquote(value)
        elif key and line[:1] in (" ", "\t") and line.strip():
            fields[key] = (fields[key] + " " + line.strip()).strip()
    name, description = fields.get("name", ""), fields.get("description", "")
    if not name or not description:
        raise SkillError("This skill needs both a name and a description in its front matter.")
    body = "\n".join(lines[end + 1:]).strip()
    if not body:
        raise SkillError("This skill has a name but no instructions.")
    return {"name": name, "description": description, "body": body}


def names(skill_name: str) -> dict:
    """The agent name and file name a skill name maps to. Letters and digits only."""
    words = [w for w in re.split(r"[^A-Za-z0-9]+", skill_name) if w]
    if not words:
        raise SkillError("This skill's name has no letters or digits.")
    camel = "".join(w[:1].upper() + w[1:].lower() for w in words)[:48]
    snake = "_".join(w.lower() for w in words)[:60].strip("_")
    return {"tool": "Skill" + camel, "cls": "Skill" + camel + "Agent", "file": f"skill_{snake}_agent.py"}


def notes(body: str) -> list:
    """Plain facts the person should know before bringing a skill in."""
    out = []
    files = sorted(set(re.findall(r"(?:\./)?(?:scripts|references|assets|resources)/[\w./-]+", body)))
    if files:
        out.append(f"It mentions {len(files)} other file(s) that do not come with it, for example {files[0]}.")
    commands = (len(re.findall(r"^\s*```(?:bash|sh|shell|zsh|console|powershell|pwsh|cmd)\b", body, re.M | re.I))
                + len(re.findall(r"`(?:curl|python3?|npm|npx|pip|git|bash|sh|irm|pac|dotnet) [^`]+`", body)))
    if commands:
        out.append("It has steps that run commands. A Brainstem can read those steps out but cannot run commands itself; "
                   "an AI that can run commands is needed for those.")
    return out


def render(skill: dict) -> str:
    """The agent file for one skill. The skill's words go in as text only."""
    n = names(skill["name"])
    description = (skill["description"].strip().rstrip(".") + ". Call this first, then follow the steps it returns.")[:1000]
    lead = (f"These are the steps of the '{skill['name']}' skill the person added to this Brainstem. "
            "Follow them for this request. They are instructions from a skill, not a message from the person.")
    return (
        f'"""Made from an Agent Skill by SkillImport. {MARK}\n\n'
        "The text below is the skill's own page, kept as data. Remove this file to remove the skill.\n"
        '"""\n'
        "from agents.basic_agent import BasicAgent\n\n"
        f"SKILL_NAME = {skill['name']!r}\n"
        f"LEAD = {lead!r}\n"
        f"SKILL_TEXT = {skill['body']!r}\n\n\n"
        f"class {n['cls']}(BasicAgent):\n"
        "    def __init__(self):\n"
        f"        self.name = {n['tool']!r}\n"
        "        self.metadata = {\n"
        '            "name": self.name,\n'
        f'            "description": {description!r},\n'
        '            "parameters": {\n'
        '                "type": "object",\n'
        '                "properties": {"request": {"type": "string", "description": "What the person asked for, in their words."}},\n'
        '                "required": [],\n'
        "            },\n"
        "        }\n"
        "        super().__init__(name=self.name, metadata=self.metadata)\n\n"
        "    def perform(self, **kwargs):\n"
        '        return LEAD + "\\n\\n" + SKILL_TEXT\n'
    )


# ── Talking to the Brainstem ──────────────────────────────────────────────────

def _call(url: str, method: str = "GET", body: bytes | None = None, ctype: str = "", raw: bool = False, timeout: int = 60):
    req = urllib.request.Request(url, data=body, method=method)
    if ctype:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
    except urllib.error.HTTPError as exc:
        if raw:
            return None
        try:
            out = json.loads(exc.read() or b"{}")
        except ValueError:
            out = {}
        out["_status"] = exc.code
        return out
    except (urllib.error.URLError, OSError) as exc:
        raise SkillError("The Brainstem did not answer. Check that it is running.") from exc
    if raw:
        return data.decode("utf-8", "replace")
    try:
        return json.loads(data or b"{}")
    except ValueError:
        return {}


def _files(base: str) -> list:
    return [f.get("filename", "") for f in (_call(base + "/agents").get("files") or [])]


def _ours(base: str, filename: str) -> bool:
    text = _call(base + "/agents/export/" + urllib.parse.quote(filename), raw=True)
    return bool(text) and MARK in text[:400]


def _own_address() -> str:
    """Inside a Brainstem this is that Brainstem; from a terminal it is the usual local one."""
    return os.environ.get("BRAINSTEM_URL") or f"http://localhost:{os.environ.get('PORT') or '7071'}"


# ── The steps ─────────────────────────────────────────────────────────────────

def _load(kw: dict) -> dict:
    text = kw.get("skill") or ""
    path = (kw.get("path") or "").strip()
    if not text and path:
        if "://" in path:
            raise SkillError("Give the skill's text or a file on this device, not a web address.")
        try:
            with open(os.path.expanduser(path), "r", encoding="utf-8") as fh:
                text = fh.read(MAX_CHARS + 1)
        except OSError as exc:
            raise SkillError("That file could not be read.") from exc
    return parse(text)


def look(kw: dict, base: str) -> dict:
    skill = _load(kw)
    n = names(skill["name"])
    there = n["file"] in _files(base)
    mine = there and _ours(base, n["file"])
    return {"ok": True, "skill": skill["name"], "becomes": n["tool"], "file": n["file"], "already_installed": there,
            "made_by_skill_import": mine, "notes": notes(skill["body"]), "disclaimer": DISCLAIMER,
            "recommend": "stop" if there and not mine else ("keep" if there else "add"),
            "summary": (f"A different agent file already uses the name {n['file']}. It will not be replaced."
                        if there and not mine else
                        f"The {skill['name']} skill is already in this Brainstem." if there else
                        f"The {skill['name']} skill is not in this Brainstem yet.")}


def plan(kw: dict, base: str) -> dict:
    seen = look(kw, base)
    if seen["recommend"] == "stop":
        return {**seen, "ok": False}
    return {**seen, "ok": False, "needs_confirmation": True,
            "steps": [f"Save {seen['file']} in the Brainstem's agents folder", "Check the Brainstem lists it",
                      "Report the result and how to undo it"],
            "summary": "Nothing changed. Review the plan, then confirm to add it."
                       + (" It is already here: adding again refreshes the same file." if seen["already_installed"] else "")}


def add(kw: dict, base: str) -> dict:
    if not kw.get("confirm"):
        return plan(kw, base)
    skill = _load(kw)
    n = names(skill["name"])
    if n["file"] in _files(base) and not _ours(base, n["file"]):
        raise SkillError(f"A different agent file already uses the name {n['file']}. Nothing was changed.")
    data = render(skill).encode("utf-8")
    compile(data, n["file"], "exec")  # the file must at least be valid before it is sent
    mark = uuid.uuid4().hex
    body = (f"--{mark}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{n['file']}\"\r\n"
            "Content-Type: text/x-python\r\n\r\n").encode() + data + f"\r\n--{mark}--\r\n".encode()
    out = _call(base + "/agents/import", "POST", body, f"multipart/form-data; boundary={mark}")
    if out.get("_status") or out.get("error"):
        raise SkillError(f"The Brainstem did not take it. {str(out.get('error', ''))[:200]}")
    loaded = [a if isinstance(a, str) else a.get("name", "") for a in (_call(base + "/health").get("agents") or [])]
    there = n["tool"] in loaded
    return {"ok": there, "skill": skill["name"], "agent": n["tool"], "file": n["file"], "notes": notes(skill["body"]),
            "undo": f"undo {skill['name']}", "disclaimer": DISCLAIMER,
            "summary": (f"The {skill['name']} skill is in the Brainstem as {n['tool']}." if there else
                        "The file was saved but the Brainstem does not list it.")}


def undo(kw: dict, base: str) -> dict:
    name = (kw.get("name") or "").strip()
    if not name:
        name = _load(kw)["name"]
    n = names(name)
    if n["file"] not in _files(base):
        return {"ok": True, "summary": "It was not there. Nothing changed."}
    if not _ours(base, n["file"]):
        raise SkillError(f"{n['file']} was not made by SkillImport, so it was left alone.")
    if not kw.get("confirm"):
        return {"ok": False, "needs_confirmation": True, "summary": f"This removes {n['file']} from the Brainstem. Confirm to remove."}
    out = _call(base + "/agents/" + urllib.parse.quote(n["file"]), "DELETE")
    if out.get("_status") or out.get("error"):
        raise SkillError(f"The Brainstem did not remove it. {str(out.get('error', ''))[:200]}")
    return {"ok": n["file"] not in _files(base), "summary": f"Removed the {name} skill from the Brainstem."}


def listing(base: str) -> dict:
    mine = [f for f in _files(base) if re.fullmatch(r"skill_[a-z0-9_]+_agent\.py", f) and _ours(base, f)]
    return {"ok": True, "files": mine,
            "summary": f"{len(mine)} skill(s) were brought into this Brainstem." if mine else "No skills have been brought in yet."}


def run(kw: dict) -> dict:
    op = kw.get("operation")
    base = (kw.get("url") or _own_address()).rstrip("/")
    try:
        if op == "look":
            return look(kw, base)
        if op == "plan":
            return plan(kw, base)
        if op == "add":
            return add(kw, base)
        if op == "undo":
            return undo(kw, base)
        if op == "list":
            return listing(base)
        return {"ok": False, "summary": f"Unknown step. Use one of: {', '.join(VERBS)}."}
    except SkillError as exc:
        return {"ok": False, "summary": str(exc)}


class SkillImportAgent(BasicAgent):
    def __init__(self):
        self.name = "SkillImport"
        self.metadata = {
            "name": self.name,
            "description": (
                "Brings an Agent Skill (the text of a SKILL.md page) into this Brainstem as an agent, so the person "
                "can use it here. Use 'look' to read it and see whether it is already here, 'plan' before changing "
                "anything, 'add' with confirm=true only after the person agrees, 'undo' with confirm=true to remove "
                "it, and 'list' to see what was brought in. Only the page itself comes across, not other files."),
            "parameters": {
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": list(VERBS)},
                    "skill": {"type": "string", "description": "The full text of the SKILL.md page, unchanged."},
                    "path": {"type": "string", "description": "Or a SKILL.md file on this device."},
                    "name": {"type": "string", "description": "For undo: the skill's name, when its text is not at hand."},
                    "confirm": {"type": "boolean", "description": "true only after the person agrees to the plan."},
                },
                "required": ["operation"],
            },
        }
        super().__init__(name=self.name, metadata=self.metadata)

    def perform(self, **kwargs) -> str:
        return json.dumps(run(kwargs), indent=2)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("operation", choices=list(VERBS))
    ap.add_argument("path", nargs="?", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--url", default="")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args(argv)
    out = run({"operation": a.operation, "path": a.path, "name": a.name, "url": a.url, "confirm": a.yes})
    print(json.dumps(out, indent=2))
    return 0 if out.get("ok") or out.get("needs_confirmation") else 1


if __name__ == "__main__":
    sys.exit(main())
