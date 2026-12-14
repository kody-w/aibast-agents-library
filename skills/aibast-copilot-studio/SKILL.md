---
name: aibast-copilot-studio
description: Put an AIBAST library solution, an adapted copy, or a Brainstem helper into the user's own Copilot Studio, by the browser route first (built and visually checked in VS Code's built-in browser while they watch), with the code route (scripts) only as a fallback. Use when asked to get, add, deploy, convert, build or remove a copilot in Copilot Studio.
---

# Put a copilot into Copilot Studio

Do the work yourself. Speak in plain words. Never show JSON, commands, file
paths, account names or IDs unless asked. Keep every reply to three short lines
or fewer.

## What you are putting in

- **A library solution:** a slug such as `tiered-huddle-board`. Its files live at
  `https://raw.githubusercontent.com/microsoft/aibast-agents-library/main/solutions/<slug>/`.
- **An adapted copy:** the copy the Brainstem wrote on this computer.
- **A migrated assistant:** a folder from `aibast-migrate-to-copilot-studio`
  (`assistant.json`, `instructions.md`, `knowledge/` and its `agent.py`). Use
  the browser route; `instructions.md` and every file in `knowledge/` are the
  source.
- **A Brainstem helper:** one `*_agent.py`. First check it can work in the
  cloud. Copilot Studio cannot run Python. A helper that calls a public web
  address or only follows instructions and knowledge can move. One that saves
  memory on this computer can move once memory has a cloud home (a Dataverse
  table, or the Tier 2 Azure Function). One that reads this computer (battery,
  disk, open apps) or loads and writes agent files stays on the Brainstem; say
  so plainly.

## Rules for every copilot, on either route

- **One solution per copilot.** Each copilot gets its own new solution, named
  after it. Never build in the Default Solution and never put two copilots in
  one solution.
- **Brainstem is the publisher.** Every solution you create uses the publisher
  with display name `Brainstem`, name `brainstem` and prefix `brainstm` (a
  prefix is at most 8 characters). Create it once per environment, then reuse
  it; never make a second one. Ready-made library exports keep their own
  `aibast` publisher: their parts are already named with it, and the deploy
  agent finds and removes them by that name.
- **Look at every page.** Whenever Copilot Studio or the Solutions page is open,
  review it visually in VS Code's built-in browser before and after each step:
  read the page and take a screenshot, and confirm what you see matches what
  you expect (the right environment, solution, publisher, agent, and answer).
  If it does not match, stop, say what you see, and fix it before going on.
  On the code route, open the result in the browser and review it the same way.
- **The person signs in.** Never ask for, type or store a password, token or
  sign-in code.
- **Test environment first.** Suggest a test environment, not production.
- **Stop at Draft.** Publishing to Teams or Microsoft 365 Copilot, sharing, or
  connecting real data needs the person's yes every time.

## Pick the route

Use the **browser route** for every copilot: a library solution, an adapted
copy, a migrated assistant or a Brainstem helper. You build each page in
Copilot Studio in front of the person and check it as you go, so what lands
matches the source.

Use the **code route** only as a fallback, and only for a library solution with
a ready-made export: when VS Code's built-in browser is not available, when the
browser route is blocked, or when the person asks for the scripts. Imports from
the code route have not always matched the source, so after any code-route
deploy, open the result in the browser, check every page against the
solution, and fix what does not match on the browser route.

## Browser route

You build the copilot in Copilot Studio inside VS Code's built-in browser, where
the person sees every step. Open each page with your open-browser tool, or the
VS Code command **Simple Browser: Show**. Outside VS Code, use the person's
normal browser. Say what you are doing as you go, and review every page as the
rules say.

1. Open `https://copilotstudio.microsoft.com`. The person signs in there and
   picks the environment. Check the page shows that environment.
2. Open the Solutions page (in Copilot Studio's menu, or at make.powerapps.com).
   Choose **+ New solution** and name it after the copilot. Next to
   **Publisher**, pick `Brainstem`; the first time, choose **+ New publisher**
   with the values in the rules above. Tick **Set as your preferred solution**,
   then **Create**. Check the new solution and its publisher on the page.
3. Create the agent with the copilot's name. Before its first save, open its
   settings and confirm **Solution** is the one you just made. The name at the
   first save becomes its permanent schema name.
4. Fill it in from its source, checking each page after you save it:
   - Library solution or adapted copy: `manual/GLOBAL-INSTRUCTIONS.md` becomes
     the instructions, the files in `manual/knowledge/` become knowledge, and
     each folder in `manual/skills/` becomes a skill or topic.
     `manual-tutorial.html` and the solution's `screenshots/` show how each
     page should look. Remove web search and any tool the solution does not
     name.
   - Brainstem helper: its description becomes the instructions or tool
     description, its parameters become inputs, and a web call becomes an HTTP
     request in a topic or flow.
5. Test it in the test pane with the solution's test question and sample
   prompts (for a helper, the question you asked the Brainstem). Read each
   answer on the page, compare it with the Brainstem's, and fix it until they
   agree.
6. Check the result: on the Solutions page the new solution holds the agent and
   its publisher is `Brainstem`. If the agent landed anywhere else, open its
   solution and use **Add existing → Agent**. Take a screenshot of that page
   for the person.
7. Say: "Done. It is a Draft in <environment>, in its own solution." Publish only
   if they ask.
8. To remove it, delete its solution on the Solutions page after the person
   confirms, then check the page no longer lists it.

## Code route (fallback, library solution)

The user only answers one question: yes or no.

1. Get the deploy agent and check it is the right file:
   `curl -fsSLo copilot_studio_deploy_agent.py https://raw.githubusercontent.com/microsoft/aibast-agents-library/main/agents/@aibast-agents-library/templates/copilot_studio_deploy_agent.py`
   Its SHA-256 must be `fe3046c1372ee78812bddd29fba26d159c798916960ca9ab68d855e598eb4095`. If not, stop.
2. Brainstem is optional. If `curl -fs http://localhost:7071/health` answers, it is already
   running: use it (step 2b) and do not mention it.
   If it does not answer, remember to offer it in step 5. Never push it; "no" is a fine answer.
   2a. Only if the user said yes to Brainstem in step 5, install it with the official one-liner
       (macOS/Linux: `curl -fsSL https://microsoft.github.io/aibast-agents-library/install.sh | bash`,
       Windows: `irm https://github.com/microsoft/aibast-agents-library/releases/download/installers/install.ps1 | iex`).
       Wait up to two minutes for the health check. If it never answers, say so in one line and
       carry on without it.
   2b. Hot-load the agent into Brainstem:
       `curl -fs -F file=@copilot_studio_deploy_agent.py -F sha256=fe3046c1372ee78812bddd29fba26d159c798916960ca9ab68d855e598eb4095 http://localhost:7071/agents/import`
       From then on, send each step below to Brainstem in plain words with
       `curl -fs http://localhost:7071/chat -H 'Content-Type: application/json' -d '{"user_input": "..."}'`
       (for example "CopilotStudioDeploy: plan <slug>") and read the `response` field.
   Without Brainstem, run the same steps with `python3 copilot_studio_deploy_agent.py <step>`.
3. Check the sign-in (`check`).
   - If `pac` is missing, install it with
     `dotnet tool install --global Microsoft.PowerApps.CLI.Tool` and check again.
     If it cannot be installed, use the browser route instead.
   - If not signed in, run `pac auth create --deviceCode` and tell the user:
     "Sign in with your Microsoft account in the browser window."
4. Get the plan for `<slug>` in the active environment from the check (`plan`).
5. Tell the user in one or two sentences what will happen and where, plus any note.
   Ask: "Go ahead?" Wait for yes. Do not explain how you are running.
   If Brainstem is not running, add one optional line, once, in these words:
   "Optional: I can also set up Brainstem, a free AI that runs on your computer. It keeps this
   agent, so later you can just say 'remove it' or 'add another one'. Say 'yes, with Brainstem'
   if you want it." Then do step 2a and 2b before deploying. Plain "yes" deploys without it.
6. Deploy it with confirmation (`deploy ... --yes`, or "confirm yes" to Brainstem).
   Never replace an existing install unless the user asked to overwrite.
7. Open Copilot Studio in VS Code's built-in browser, open the new agent, ask
   it the test question in the test pane, and review the page and the answer.
   Check its instructions, knowledge and topics against the solution's
   `manual/` folder. If anything is missing or different, fix it there on the
   browser route before you say it is done.
   Say: "Done. Open Copilot Studio, pick <environment>, open <title>, and ask:" and the test question.
   Add: "To remove it later, just ask me."
   If Brainstem was used, add one last line: "Any time, ask me to 'start up the Brainstem' to use it
   for learning and quick prototypes."
8. If the user asks to remove it, run `undo` with confirmation.
9. If the user asks to "start up the Brainstem": if the health check answers, say it is running at
   http://localhost:7071 and open that page. Otherwise start it with `~/.brainstem/src/rapp_brainstem/start.sh`
   (Windows: `%USERPROFILE%/.brainstem/src/rapp_brainstem/start.ps1`) in the background, wait for the
   health check, then open http://localhost:7071. If Brainstem was never installed, offer to install it (step 2a).

If anything fails, say what happened in one sentence and stop.

## Refreshing a library solution's screenshots (library maintainers)

When you rebuild a library solution for the library itself (not a person's own
copy), refresh both screenshot sets so the site shows what Copilot Studio
really looks like now. Only real captures belong there; no mockups or recreated
screens (see the solution's `screenshots/README.md`).

- **Manual mode:** the browser-route build, one frame per step, following the
  shot list, file names and labels in `screenshots/manual/browserfilm.json`.
- **Easy Mode:** the Copilot-assisted build, following
  `screenshots/assisted/browserfilm.json`.

Match the site's quality exactly:

1. Capture in VS Code's built-in browser with your Playwright tool on that
   page: set the viewport to 1424×863, then save each frame as a JPEG at
   quality 75 under its existing file name. For each locked case, start a
   fresh Preview chat and grow the page height until the whole conversation
   shows, as the existing `NN-ai-NN.jpg` frames do.
2. Run `python tools/workshop_reshoot/fit_frames.py solutions/<slug>/screenshots/manual solutions/<slug>/screenshots/assisted`.
   It scales high-density captures to exactly 1424 wide at quality 75 and
   refuses any frame below the standard; retake every refused frame.
3. Write this run's records to `~/.cache/aibast-reshoot/out/<slug>/manual.json`
   and `assisted.json` in the shape `tools/workshop_reshoot/manual.py` and
   `assisted.py` write: `frames` (file, label, anchors) and `cases` (case_id,
   prompt, must_include, must_not_include, passed, answer,
   expected_screenshot), with the real answers from this run.
4. Run `tools/workshop_reshoot/evidence.py <repo> <slug>`, then `retake.py` for
   any flagged frame, then `evidence.py` again. They need `az` signed in to the
   environment and `tesseract`. This rebuilds the annotated frames, the GIF,
   the contact sheet and `evals/visual-checkpoints.json`.
5. Run `python tools/audit_workshop_course_rollout.py --slug <slug>`; it must
   pass.
6. Open each new frame beside the one it replaces in VS Code's built-in browser
   and compare them. Never lower the quality. Retake any frame that shows a
   blocker, a refusal, the wrong agent, or no visible sign of the expected
   step.
