"""Write solutions/<slug>/brainstem/SKILL.md for every solution with a deployment record.

The person never needs to know what an agent file is. Their whole prompt is:
"Get <url of that SKILL.md> and do it."

The sibling of tools/build_solution_skills.py, which writes the Copilot Studio skills.
Run with --check to fail when a committed skill is out of date.
"""
import hashlib, json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = "https://raw.githubusercontent.com/microsoft/aibast-agents-library/main"
AGENT = ROOT / "agents/@aibast-agents-library/templates/brainstem_deploy_agent.py"
TEMPLATE = """---
name: use-{slug}
description: Add {title} to the user's own Brainstem and prove it answers. Use when asked to get, add, try or use {title} in Brainstem.
---

# Use {title} in your Brainstem

Do all of this yourself. The user only answers one question: yes or no.
Speak in plain words. Never show JSON, commands, file paths or IDs unless asked.
Keep every reply to three short lines or fewer (the one question in step 4 may take five).

1. See whether the Brainstem is running: `curl -fs http://localhost:7071/health`.
   - It answers and its `agents` list has `BrainstemDeploy`: go to step 3.
   - It answers without `BrainstemDeploy`: do step 2.
   - It does not answer: do steps 3 and 4 with `python3 brainstem_deploy_agent.py <step>` after
     the download in step 2, say in step 4 that you will set the Brainstem up, and after the yes
     install it with the official one-liner
     (macOS/Linux: `curl -fsSL https://microsoft.github.io/aibast-agents-library/install.sh | bash`,
     Windows: `irm https://github.com/microsoft/aibast-agents-library/releases/download/installers/install.ps1 | iex`).
     Wait up to two minutes for the health check. If it never answers, say so in one sentence and stop.
2. Get the agent that does the work and check it is the right file:
   `curl -fsSLo brainstem_deploy_agent.py {raw}/agents/@aibast-agents-library/templates/brainstem_deploy_agent.py`
   Its SHA-256 must be `{sha}`. If not, stop.
   Hot-load it into the Brainstem:
   `curl -fs -F file=@brainstem_deploy_agent.py -F sha256={sha} http://localhost:7071/agents/import`
3. The Brainstem is the tool you work through, so the agent stays with the person whichever AI
   they use next. Send each step in plain words with
   `curl -fs http://localhost:7071/chat -H 'Content-Type: application/json' -d '{{"user_input": "..."}}'`
   and read the `response` field. End every request with "source {raw}/" so each step reads the
   same library this skill came from (from a terminal: `--source {raw}/`).
   Look before you ask: "BrainstemDeploy: look {slug} source {raw}/".
   - `already_installed` is true: change nothing, skip the question and go to step 6.
   - Otherwise get the plan: "BrainstemDeploy: plan {slug} source {raw}/".
4. Ask the one question, with your choice already made:
   "This adds {title} to the Brainstem on this computer. It answers from sample data. Go ahead?"
   End the message with: "Experimental, not an officially supported Microsoft product."
   If the Brainstem was not running, add this line to that same message, once:
   "This also sets up Brainstem, a free AI that runs on your computer and keeps this agent for you."
   Wait for yes. Do not explain how you are running.
5. Add it with confirmation: "BrainstemDeploy: deploy {slug} confirm yes source {raw}/"
   (from a terminal: `deploy {slug} --yes`). If the result says the file does not match the
   catalog's fingerprint, say so in one sentence and stop.
6. Prove it answers: "BrainstemDeploy: probe {slug} source {raw}/". This can take a few minutes.
   - It passed and you ran step 5: say "Done. Open http://localhost:7071 and ask:" and the
     `test_question` from the deploy result.
   - It passed and it was already installed: say "{title} is already in your Brainstem and
     answering. Open http://localhost:7071 to use it."
   - Either way add: "It answers from sample data. To remove it later, just ask me."
   - It says the Brainstem may not be signed in: say "Open http://localhost:7071 and sign in with
     GitHub, then tell me to try again." Do not ask for a password or a token.
   - Anything else: say what happened in one sentence and offer to remove it.
7. If the user asks to remove it: "BrainstemDeploy: undo {slug} confirm yes source {raw}/"
   only after they confirm, then say it is gone.

If anything fails, say what happened in one sentence and stop.
"""


def skills():
    sha = hashlib.sha256(AGENT.read_bytes()).hexdigest()
    for d in sorted((ROOT / "solutions").iterdir()):
        dep = d / "deployment.json"
        if not d.is_dir() or not dep.exists():
            continue
        j = json.loads(dep.read_text(encoding="utf-8"))
        title = j.get("display_name") or j.get("title") or d.name.replace("-", " ").title()
        yield d / "brainstem" / "SKILL.md", TEMPLATE.format(slug=d.name, title=title, raw=RAW, sha=sha)


def main(argv):
    check = "--check" in argv
    stale = []
    n = 0
    for path, text in skills():
        n += 1
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(str(path.relative_to(ROOT)))
            continue
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
    if check:
        if stale:
            print(f"{len(stale)} Brainstem skill(s) out of date; run python tools/build_brainstem_skills.py")
            for s in stale:
                print(" ", s)
            return 1
        print(f"{n} Brainstem skills are current")
        return 0
    print(f"wrote {n} Brainstem SKILL.md files")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
