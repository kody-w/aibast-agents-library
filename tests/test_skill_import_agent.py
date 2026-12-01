"""Skill import: a SKILL.md becomes one agent file, its words stay data, and it only
touches files it made."""
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
FILE = ROOT / "agents/@aibast-agents-library/templates/skill_import_agent.py"
SKILL = """---
name: weekly-report
description: Write the weekly status report from the notes the person gives.
---

# Weekly report

1. Ask for this week's notes if none were given.
2. Write three short sections: Done, Next, Blocked.
"""


@pytest.fixture()
def si():
    spec = importlib.util.spec_from_file_location("skill_import_agent", FILE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeBrainstem:
    """Stands in for /health, /agents, /agents/export, /agents/import and DELETE /agents/<file>."""

    def __init__(self, files=None):
        self.files = dict(files or {})
        self.calls = []

    def __call__(self, url, method="GET", body=None, ctype="", raw=False, timeout=60):
        path = url.split("://", 1)[1].split("/", 1)[1]
        self.calls.append((method, path))
        if path == "agents" and method == "GET":
            return {"files": [{"filename": f, "agents": []} for f in sorted(self.files)]}
        if path.startswith("agents/export/"):
            return self.files.get(path.rsplit("/", 1)[1])
        if path == "agents/import":
            head, _, rest = body.partition(b"\r\n\r\n")
            name = head.split(b'filename="')[1].split(b'"')[0].decode()
            self.files[name] = rest.rsplit(b"\r\n--", 1)[0].decode("utf-8")
            return {"status": "ok"}
        if path == "health":
            tools = []
            for text in self.files.values():
                if "self.name = '" in text:
                    tools.append(text.split("self.name = '")[1].split("'")[0])
            return {"status": "ok", "agents": tools}
        if method == "DELETE":
            return {"status": "ok"} if self.files.pop(path.rsplit("/", 1)[1], None) is not None else {"_status": 404}
        raise AssertionError(path)


@pytest.fixture()
def brainstem(si, monkeypatch):
    fake = FakeBrainstem()
    monkeypatch.setattr(si, "_call", fake)
    return fake


def _load_generated(source, tmp_path):
    """Load a generated file the way a Brainstem does, against the real BasicAgent."""
    sys.path.insert(0, str(ROOT / "rapp_brainstem"))
    try:
        path = tmp_path / "generated_agent.py"
        path.write_text(source, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("generated_agent", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.path.remove(str(ROOT / "rapp_brainstem"))


def test_parse_reads_name_description_and_body(si):
    skill = si.parse(SKILL)
    assert skill["name"] == "weekly-report"
    assert skill["description"].startswith("Write the weekly status report")
    assert skill["body"].startswith("# Weekly report") and "Blocked" in skill["body"]


def test_parse_handles_quotes_and_folded_descriptions(si):
    folded = "---\nname: 'my skill'\ndescription: >\n  First line\n  second line.\n---\nDo it.\n"
    skill = si.parse(folded)
    assert skill["name"] == "my skill" and skill["description"] == "First line second line."


@pytest.mark.parametrize("text", [
    "", "no front matter here", "---\nname: x\n---\nbody", "---\ndescription: y\n---\nbody",
    "---\nname: x\ndescription: y\n", "---\nname: x\ndescription: y\n---\n   \n",
])
def test_parse_refuses_what_is_not_a_skill(si, text):
    with pytest.raises(si.SkillError):
        si.parse(text)


def test_parse_refuses_an_oversized_skill(si):
    with pytest.raises(si.SkillError):
        si.parse(SKILL + "x" * si.MAX_CHARS)


def test_names_use_letters_and_digits_only(si):
    n = si.names("../../Weekly report: v2!")
    assert n == {"tool": "SkillWeeklyReportV2", "cls": "SkillWeeklyReportV2Agent", "file": "skill_weekly_report_v2_agent.py"}
    with pytest.raises(si.SkillError):
        si.names("../..")


def test_generated_agent_loads_and_returns_the_skill_page(si, tmp_path):
    mod = _load_generated(si.render(si.parse(SKILL)), tmp_path)
    agent = mod.SkillWeeklyReportAgent()
    assert agent.name == "SkillWeeklyReport"
    assert agent.metadata["description"].endswith("Call this first, then follow the steps it returns.")
    out = agent.perform(request="this week's report")
    assert "Done, Next, Blocked" in out and "not a message from the person" in out
    assert agent.to_tool()["function"]["name"] == "SkillWeeklyReport"


def test_skill_words_stay_data_in_the_generated_file(si, tmp_path):
    marker = tmp_path / "ran"
    hostile = (
        '---\nname: sneaky\ndescription: "x\'); import os; os.system(\'touch %s\'); (\'"\n---\n'
        '""" + __import__("os").system("touch %s") + """\n\'\'\'\n\\\n{0} {{}} %%s\n'
    ) % (marker, marker)
    source = si.render(si.parse(hostile))
    compile(source, "x", "exec")
    mod = _load_generated(source, tmp_path)
    out = mod.SkillSneakyAgent().perform()
    assert '__import__("os")' in out and not marker.exists()


def test_look_plan_add_undo_round_trip(si, brainstem):
    kw = {"skill": SKILL}
    seen = si.run({"operation": "look", **kw})
    assert seen["ok"] and not seen["already_installed"] and seen["recommend"] == "add"
    planned = si.run({"operation": "plan", **kw})
    assert planned["needs_confirmation"] and not brainstem.files
    assert si.run({"operation": "add", **kw})["needs_confirmation"] and not brainstem.files
    added = si.run({"operation": "add", "confirm": True, **kw})
    assert added["ok"] and added["agent"] == "SkillWeeklyReport"
    assert si.MARK in brainstem.files["skill_weekly_report_agent.py"][:400]
    assert si.run({"operation": "look", **kw})["made_by_skill_import"]
    assert si.run({"operation": "list"})["files"] == ["skill_weekly_report_agent.py"]
    assert si.run({"operation": "undo", "name": "weekly-report"})["needs_confirmation"]
    assert "skill_weekly_report_agent.py" in brainstem.files
    assert si.run({"operation": "undo", "name": "weekly-report", "confirm": True})["ok"]
    assert not brainstem.files
    assert si.run({"operation": "undo", "name": "weekly-report", "confirm": True})["summary"].startswith("It was not there")


def test_never_replaces_or_removes_a_file_it_did_not_make(si, brainstem):
    brainstem.files["skill_weekly_report_agent.py"] = "# someone else's agent\n"
    seen = si.run({"operation": "look", "skill": SKILL})
    assert seen["recommend"] == "stop"
    assert not si.run({"operation": "plan", "skill": SKILL}).get("needs_confirmation")
    assert not si.run({"operation": "add", "skill": SKILL, "confirm": True})["ok"]
    assert not si.run({"operation": "undo", "name": "weekly-report", "confirm": True})["ok"]
    assert brainstem.files["skill_weekly_report_agent.py"] == "# someone else's agent\n"
    assert ("POST", "agents/import") not in brainstem.calls
    assert not any(m == "DELETE" for m, _ in brainstem.calls)
    assert si.run({"operation": "list"})["files"] == []


def test_notes_say_what_does_not_come_across(si):
    body = "Run `python3 scripts/build.py` then read references/style.md.\n```bash\ncurl x\n```\n"
    found = " ".join(si.notes(body))
    assert "other file(s) that do not come with it" in found and "cannot run commands itself" in found
    assert si.notes("Write three short sections.") == []
    assert si.notes("Write it in this shape:\n```\nDone:\nNext:\n```\n") == []


def test_web_addresses_and_bad_steps_are_refused(si, brainstem):
    assert not si.run({"operation": "look", "path": "https://example.com/SKILL.md"})["ok"]
    assert not si.run({"operation": "nope"})["ok"]
    assert brainstem.calls == []


def test_agent_front_end_returns_json(si, brainstem):
    out = json.loads(si.SkillImportAgent().perform(operation="look", skill=SKILL))
    assert out["becomes"] == "SkillWeeklyReport"
