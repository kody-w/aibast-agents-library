"""Every solution with a deployment record ships a Brainstem skill, and the committed
skills match what the generator writes (so a changed deploy agent cannot leave a stale hash)."""
import hashlib
import importlib.util
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "build_brainstem_skills.py"
AGENT = ROOT / "agents/@aibast-agents-library/templates/brainstem_deploy_agent.py"


def _skills():
    return sorted((ROOT / "solutions").glob("*/brainstem/SKILL.md"))


def test_committed_skills_are_current():
    r = subprocess.run([sys.executable, str(TOOL), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_every_deployable_solution_has_one():
    want = sorted(p.parent.name for p in (ROOT / "solutions").glob("*/deployment.json"))
    have = sorted(p.parent.parent.name for p in _skills())
    assert have == want and len(have) > 0


def test_each_skill_names_its_own_solution_and_pins_the_deploy_agent():
    sha = hashlib.sha256(AGENT.read_bytes()).hexdigest()
    for path in _skills():
        slug = path.parent.parent.name
        text = path.read_text(encoding="utf-8")
        head = text.split("---")[1]
        assert f"name: use-{slug}\n" in head
        assert re.search(r"^description: .{20,}$", head, re.M)
        assert text.count(sha) == 2, slug
        for verb in ("look", "plan", "deploy", "probe", "undo"):
            assert f"BrainstemDeploy: {verb} {slug} " in text, (slug, verb)
        title = json.loads((path.parent.parent / "deployment.json").read_text(encoding="utf-8"))["display_name"]
        assert f"# Use {title} in your Brainstem" in text


def test_skill_follows_the_one_question_rule():
    text = _skills()[0].read_text(encoding="utf-8")
    assert "The user only answers one question: yes or no." in text
    assert text.count("Go ahead?") == 1
    assert "confirm yes" in text and "only after they confirm" in text
    assert "Experimental, not an officially supported Microsoft product." in text
    assert "Do not ask for a password or a token." in text


def test_skill_verbs_exist_in_the_deploy_agent():
    spec = importlib.util.spec_from_file_location("brainstem_deploy_agent", AGENT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert {"check", "look", "probe", "plan", "deploy", "undo"} <= set(mod.VERBS)
    assert mod.BrainstemDeployAgent().name == "BrainstemDeploy"
