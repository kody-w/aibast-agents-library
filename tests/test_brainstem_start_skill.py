import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "aibast-brainstem-start" / "SKILL.md"
LIBRARY = "https://microsoft.github.io/aibast-agents-library/"


def _text():
    return SKILL.read_text(encoding="utf-8")


def test_skill_has_the_expected_name_and_a_description():
    text = _text()
    assert text.startswith("---\nname: aibast-brainstem-start\ndescription: ")
    assert len(text.split("---")[1].split("description: ")[1].strip()) > 80


def test_skill_only_opens_the_library_and_the_persons_own_brainstem():
    for url in re.findall(r"https?://[^\s`)\"]+", _text()):
        assert url.startswith(LIBRARY) or url.startswith("http://localhost:7071"), url
    for forbidden in ("raw.githubusercontent", "kody-w"):
        assert forbidden not in _text(), forbidden


def test_public_list_has_the_fields_the_skill_reads():
    listing = json.loads((ROOT / "api/v1/search.json").read_text(encoding="utf-8"))["solutions"]
    assert listing
    for entry in listing:
        for field in ("slug", "name", "headline"):
            assert entry.get(field), (entry.get("slug"), field)
        for field in ("industries", "personas"):
            assert isinstance(entry.get(field), list), (entry.get("slug"), field)
        assert re.fullmatch(r"[a-z0-9-]+", entry["slug"])


def test_skill_asks_one_question_and_installs_nothing_itself():
    text = _text()
    for marker in (
        "one\nquestion about what they need, and one yes",
        "Do not install anything from this file.",
        "never typed by you",
        "Do not invent a solution.",
        "still ask its question",
        "or stop here",
        "sample data",
        "Nothing changes on the person's computer without their yes.",
        "Do not name competitors",
        "Experimental, not an officially supported Microsoft product.",
    ):
        assert marker in text, marker
    assert "curl" not in text and "agent.py" not in text


def test_skill_stays_short():
    assert len(_text().splitlines()) <= 95
