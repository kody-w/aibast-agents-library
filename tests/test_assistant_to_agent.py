"""A captured hosted-assistant project becomes one portable agent.py (tools/assistant_to_agent.py). Synthetic only."""
import importlib.util
import json

import pytest

from tools import assistant_to_agent as A

FAKE_KEY = "sk-FAKEKEY0000111122223333444455556666"


@pytest.fixture
def captured(tmp_path):
    folder = tmp_path / "tidewater-dispatch"
    (folder / "knowledge").mkdir(parents=True)
    (folder / "assistant.json").write_text(json.dumps({
        "name": "Tidewater Dispatch Helper",
        "description": "Answers dispatch questions for a fictional ferry company.",
        "starters": ["When does the first ferry leave?"],
    }))
    (folder / "instructions.md").write_text("Be brief. Quote the schedule exactly.\n")
    (folder / "knowledge" / "schedule.md").write_text(
        "The first ferry leaves Harbor Point at 06:15.\n\nThe last ferry returns at 22:40.\n")
    (folder / "knowledge" / "ops.txt").write_text(f"Dispatcher console token={FAKE_KEY}\n")
    (folder / "knowledge" / "map.pdf").write_bytes(b"%PDF-1.4 fake")
    return folder


def _load(path):
    spec = importlib.util.spec_from_file_location("migrated_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_generated_agent_answers_from_instructions_and_matching_knowledge(captured):
    result = A.build(captured)
    assert result["knowledge_embedded"] == ["ops.txt", "schedule.md"]
    assert result["not_embedded"] == ["map.pdf"]
    module = _load(result["agent"])
    agent = module.TidewaterDispatchHelperAgent()
    assert agent.metadata["parameters"]["required"] == ["query"]
    answer = agent.perform(query="What time does the first ferry leave Harbor Point?")
    assert "Quote the schedule exactly." in answer
    assert "06:15" in answer and "22:40" not in answer
    assert module.__manifest__["name"] == "@migrated/tidewater_dispatch_helper"


def test_keys_are_redacted_before_they_reach_the_agent(captured):
    result = A.build(captured)
    text = open(result["agent"], encoding="utf-8").read()
    assert FAKE_KEY not in text


def test_generated_agent_never_takes_over_the_host_system_prompt(captured):
    module = _load(A.build(captured)["agent"])
    agent = module.TidewaterDispatchHelperAgent()
    assert getattr(agent, "system_context", lambda: None)() is None


def test_migration_skill_keeps_the_person_in_control_and_hands_off_to_the_owner_skill():
    text = (A.ROOT / "skills" / "aibast-migrate-to-copilot-studio" / "SKILL.md").read_text(encoding="utf-8")
    for marker in (
        "https://claude.ai/projects", "VS Code's built-in browser", "The person signs in.",
        "never read the browser's cookies", "Ask the user", "~/.brainstem/migrations/<project-slug>/",
        "tools/assistant_to_agent.py", "skills/aibast-copilot-studio/SKILL.md", "Browser route",
        "never change or delete anything in the hosted",
    ):
        assert marker in text, marker


def test_text_knowledge_of_any_kind_is_embedded(captured):
    (captured / "knowledge" / "fares.json").write_text('{"adult_fare": "4.50"}')
    (captured / "knowledge" / "board.html").write_text("<p>Gate 3 boards at 06:05</p>")
    result = A.build(captured)
    assert {"fares.json", "board.html"} <= set(result["knowledge_embedded"])
    assert result["not_embedded"] == ["map.pdf"]
    answer = _load(result["agent"]).TidewaterDispatchHelperAgent().perform(query="What is the adult fare?")
    assert "4.50" in answer


def test_names_that_start_with_a_digit_still_make_a_valid_agent(captured):
    meta = json.loads((captured / "assistant.json").read_text())
    meta["name"] = "4.1-April15"
    (captured / "assistant.json").write_text(json.dumps(meta))
    module = _load(A.build(captured)["agent"])
    assert module.Migrated41April15Agent().perform(query="first ferry")
