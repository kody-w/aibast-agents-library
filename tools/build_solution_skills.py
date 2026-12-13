"""Write solutions/<slug>/SKILL.md for every solution that has a Copilot Studio package.

The user's whole prompt is: "Get <url of that SKILL.md> and do it."
Each solution skill is a short pointer to skills/aibast-copilot-studio/SKILL.md,
which owns both routes. The deploy agent's SHA-256 is stamped there, in one place.
"""
import hashlib, json, pathlib, re
ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = "https://raw.githubusercontent.com/microsoft/aibast-agents-library/main"
OWNER = ROOT / "skills/aibast-copilot-studio/SKILL.md"
AGENT = ROOT / "agents/@aibast-agents-library/templates/copilot_studio_deploy_agent.py"
TEMPLATE = """---
name: get-{slug}
description: Add {title} to the user's own Copilot Studio. Use when asked to get, add or deploy {title}.
---

# Add {title} to Copilot Studio

Read {raw}/skills/aibast-copilot-studio/SKILL.md and follow it exactly for this
library solution:

- Solution: `{slug}`
- Name: {title}

It owns both routes: the code route (the user answers one question: yes or no)
and the browser route (built in VS Code's built-in browser while they watch).
Every copilot gets its own solution under the `Brainstem` publisher, except the
ready-made export, which keeps its own publisher.
"""


def stamp_owner(sha: str) -> None:
    text = OWNER.read_text(encoding="utf-8")
    OWNER.write_text(re.sub(r"\b[0-9a-f]{64}\b", sha, text), encoding="utf-8")


def main() -> int:
    sha = hashlib.sha256(AGENT.read_bytes()).hexdigest()
    stamp_owner(sha)
    n = 0
    for d in sorted((ROOT / "solutions").iterdir()):
        zips = list((d / "exports").glob("*-copilot-studio-solution.zip")) if d.is_dir() else []
        if not zips:
            continue
        dep = d / "deployment.json"
        title = d.name.replace("-", " ").title()
        if dep.exists():
            j = json.loads(dep.read_text())
            title = j.get("display_name") or j.get("title") or title
        (d / "SKILL.md").write_text(TEMPLATE.format(slug=d.name, title=title, raw=RAW), encoding="utf-8")
        n += 1
    print(f"wrote {n} SKILL.md files; deploy agent sha {sha[:12]} stamped in {OWNER.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
