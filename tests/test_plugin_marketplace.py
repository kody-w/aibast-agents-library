"""The plugin marketplace is generated, current, and shaped the way Claude Code reads it."""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MARKET = ROOT / ".claude-plugin" / "marketplace.json"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def _market():
    return json.loads(MARKET.read_text(encoding="utf-8"))


def test_committed_marketplace_is_current():
    for tool in ("build_brainstem_skills.py", "build_plugin_marketplace.py"):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / tool), "--check"], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr


def test_marketplace_has_the_required_fields_and_unique_valid_names():
    market = _market()
    assert NAME.fullmatch(market["name"]) and market["owner"]["name"] and market["description"]
    names = [p["name"] for p in market["plugins"]]
    assert len(names) == len(set(names)) and "aibast-start" in names
    for name in names:
        assert NAME.fullmatch(name) and " " not in name, name


def test_every_entry_points_at_a_plugin_inside_the_repository():
    for entry in _market()["plugins"]:
        assert entry["source"].startswith("./plugins/") and ".." not in entry["source"]
        base = ROOT / entry["source"]
        manifest = json.loads((base / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        assert manifest["name"] == entry["name"]
        assert "version" not in manifest and "version" not in entry
        assert list((base / "skills").glob("*/SKILL.md")), entry["name"]


def test_each_skill_folder_matches_its_skill_name_and_appears_once():
    seen = {}
    for path in sorted((ROOT / "plugins").glob("*/skills/*/SKILL.md")):
        text = path.read_text(encoding="utf-8")
        assert text.startswith(f"---\nname: {path.parent.name}\ndescription: "), path
        assert path.parent.name not in seen, (path, seen.get(path.parent.name))
        seen[path.parent.name] = path
    solutions = {p.parent.name for p in (ROOT / "solutions").glob("*/deployment.json")}
    assert {n[len("use-"):] for n in seen if n.startswith("use-")} == solutions
    assert "aibast-brainstem-start" in seen


def test_plugin_skills_are_exact_copies_of_their_sources():
    for path in (ROOT / "plugins").glob("*/skills/use-*/SKILL.md"):
        slug = path.parent.name[len("use-"):]
        assert path.read_bytes() == (ROOT / "solutions" / slug / "brainstem" / "SKILL.md").read_bytes()
    start = ROOT / "plugins/aibast-start/skills/aibast-brainstem-start/SKILL.md"
    assert start.read_bytes() == (ROOT / "skills/aibast-brainstem-start/SKILL.md").read_bytes()
