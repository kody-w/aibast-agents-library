"""The chat scorecard turns a saved chat into a number an AI can act on.

These tests replace the Brainstem's chat door with a stand-in, so they check the
scoring itself: every question is asked several times, a turn passes only when
every try passes, risky turns can be skipped, and the shareable copy really has
the personal details removed.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "agents" / "@aibast-agents-library" / "templates"


@pytest.fixture()
def agent(monkeypatch):
    monkeypatch.syspath_prepend(str(TEMPLATES))
    monkeypatch.delenv("CHAT_SCORECARD_RUNNING", raising=False)
    for name in [n for n in sys.modules if n == "agents" or n.startswith("agents.")]:
        monkeypatch.delitem(sys.modules, name, raising=False)
    spec = importlib.util.spec_from_file_location("chat_scorecard_agent", TEMPLATES / "chat_scorecard_agent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ChatScorecardAgent()


def _chat(tmp_path, turns):
    path = tmp_path / "chat.json"
    path.write_text(json.dumps({"model": "test", "session_id": "s1", "turns": turns}), encoding="utf-8")
    return path


TURNS = [
    {"role": "user", "content": "15% tip on $46?", "expect_agents": ["TipCalculator"], "expect": ["6.90"]},
    {"role": "assistant", "content": "$6.90", "agent_logs": "[TipCalculator] {\"tip\": 6.9}"},
    {"role": "user", "content": "Where is the ladder?", "expect_agents": []},
    {"role": "assistant", "content": "In the garage.", "agent_logs": None},
]


def test_every_question_is_asked_three_times_and_all_must_pass(agent, tmp_path, monkeypatch):
    asked = []

    def fake(question, history):
        asked.append((question, len(history)))
        if "tip" in question:
            return {"response": "The tip is $6.90.", "agent_logs": "[TipCalculator] ok"}
        return {"response": "In the garage.", "agent_logs": ""}

    monkeypatch.setattr(agent, "_ask", fake)
    path = _chat(tmp_path, TURNS)
    said = agent.perform(action="score", path=str(path))
    card = json.loads((tmp_path / "chat.scorecard.json").read_text())
    assert len(asked) == 6 and card["runs_per_turn"] == 3
    assert asked[0][1] == 0 and asked[3][1] == 2, "each turn replays with the recorded chat before it"
    assert card["right_agents"] == 2 and card["replayed"] == 2
    assert card["answers_checked"] == 1 and card["answers_right"] == 1
    assert "2 of 2" in said and "READY FOR SIGN-OFF" in said and card["passed"] is True
    assert "Right agent ran every time in 2 of 2" in (tmp_path / "chat.proof.html").read_text()


def test_a_failure_that_happens_only_sometimes_fails_the_turn(agent, tmp_path, monkeypatch):
    calls = {"n": 0}

    def flaky(question, history):
        calls["n"] += 1
        if "ladder" in question and calls["n"] % 3 == 0:
            return {"response": "Saved again.", "agent_logs": "[ManageMemory] saved"}
        logs = "[TipCalculator] ok" if "tip" in question else ""
        return {"response": "The tip is $6.90. In the garage.", "agent_logs": logs}

    monkeypatch.setattr(agent, "_ask", flaky)
    said = agent.perform(action="score", path=str(_chat(tmp_path, TURNS)))
    card = json.loads((tmp_path / "chat.scorecard.json").read_text())
    assert card["right_agents"] == 1
    assert card["rows"][1]["agents_passed"] == 2 and card["rows"][1]["agents_ok"] is False
    assert "right agent in 2 of 3 tries" in said
    assert "NOT READY" in said and "do not show them" in said
    assert card["passed"] is False
    assert not (tmp_path / "chat.proof.html").exists(), "a failing run must not leave a sheet to show the person"


def test_turns_that_ran_a_named_agent_can_be_skipped(agent, tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "_ask", lambda q, h: {"response": "In the garage.", "agent_logs": ""})
    agent.perform(action="score", path=str(_chat(tmp_path, TURNS)), skip_agents=["TipCalculator"], runs=1)
    card = json.loads((tmp_path / "chat.scorecard.json").read_text())
    assert card["skipped"] == 1 and card["replayed"] == 1 and card["rows"][0]["status"] == "skipped"


def test_it_will_not_start_inside_another_scorecard(agent, tmp_path, monkeypatch):
    monkeypatch.setenv("CHAT_SCORECARD_RUNNING", "1")
    assert "already running" in agent.perform(action="score", path=str(_chat(tmp_path, TURNS)))


def test_the_shared_copy_has_the_personal_details_removed(agent, tmp_path):
    path = _chat(tmp_path, [
        {"role": "user", "content": "Email Dana Whitfield at dana.w@example.com or call 425-555-0142 about order 4410098812."},
        {"role": "assistant", "content": "I will contact Dana Whitfield.", "agent_logs": "[Mail] sent to dana.w@example.com"},
    ])
    agent.perform(action="scrub", path=str(path), names=["Dana Whitfield"])
    shared = (tmp_path / "chat.shared.json").read_text()
    for secret in ("Dana", "example.com", "555", "4410098812", "session_id"):
        assert secret not in shared
    assert "[name]" in shared and "[email]" in shared and "[phone]" in shared and "[number]" in shared
    assert "Dana Whitfield" in path.read_text(), "the original file is left as it was"


def test_a_file_that_is_not_a_saved_chat_is_refused_in_plain_words(agent, tmp_path):
    bad = tmp_path / "x.json"
    bad.write_text("{}", encoding="utf-8")
    assert "not a saved Brainstem chat" in agent.perform(action="score", path=str(bad))
    assert "could not find" in agent.perform(action="score", path=str(tmp_path / "missing.json"))
