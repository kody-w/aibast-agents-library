"""One owner skill for Copilot Studio (skills/aibast-copilot-studio): every other entry point points to it."""
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OWNER = ROOT / "skills" / "aibast-copilot-studio" / "SKILL.md"
AGENT = ROOT / "agents" / "@aibast-agents-library" / "templates" / "copilot_studio_deploy_agent.py"
OWNER_URL = "skills/aibast-copilot-studio/SKILL.md"


def _solution_skills():
    return sorted(p / "SKILL.md" for p in (ROOT / "solutions").iterdir()
                  if p.is_dir() and list((p / "exports").glob("*-copilot-studio-solution.zip")))


def test_owner_skill_keeps_both_routes_and_the_rules():
    text = OWNER.read_text(encoding="utf-8")
    for marker in (
        "## Code route (fallback, library solution)", "## Browser route", "VS Code's built-in browser",
        "One solution per copilot", "`Brainstem`", "`brainstm`", "Look at every page",
        "Stop at Draft", "Never ask for, type or store a password",
        "fit_frames.py", "audit_workshop_course_rollout.py --slug",
    ):
        assert marker in text, marker


def test_browser_route_comes_first_and_code_route_is_the_fallback():
    text = OWNER.read_text(encoding="utf-8")
    assert text.index("## Browser route") < text.index("## Code route (fallback")
    pick = text[text.index("## Pick the route"):text.index("## Browser route")]
    assert "Use the **browser route** for every copilot" in pick
    assert "**code route** only as a fallback" in pick


def test_deploy_agent_checksum_lives_in_the_owner_skill_and_matches():
    sha = hashlib.sha256(AGENT.read_bytes()).hexdigest()
    found = set(re.findall(r"\b[0-9a-f]{64}\b", OWNER.read_text(encoding="utf-8")))
    assert found == {sha}


def test_every_solution_skill_is_a_thin_pointer_to_the_owner_skill():
    skills = _solution_skills()
    assert skills
    for path in skills:
        text = path.read_text(encoding="utf-8")
        slug = path.parent.name
        assert text.startswith(f"---\nname: get-{slug}\n"), path
        assert OWNER_URL in text and f"`{slug}`" in text, path
        assert not re.search(r"\b[0-9a-f]{64}\b", text), f"{path} copies the deploy-agent checksum"
        assert len(text.splitlines()) <= 20, path


def test_old_deploy_skill_is_an_alias_of_the_owner_skill():
    text = (ROOT / "skills" / "deploy-to-copilot-studio" / "SKILL.md").read_text(encoding="utf-8")
    assert "This file is an alias of `aibast-copilot-studio`" in text
    assert OWNER_URL in text
