---
name: aibast-migrate-to-copilot-studio
description: Move an assistant the person built in a hosted AI assistant (claude.ai Projects first) into a portable agent.py on their computer, test it in their Brainstem, and build it as a copilot in their own Copilot Studio, all in VS Code's built-in browser while they watch. Use when someone wants to migrate, move, copy or switch an assistant or project from claude.ai (or a similar hosted assistant) to Copilot Studio, or to keep it as an agent.py they own.
---

# Migrate an assistant to Copilot Studio

The person built an assistant somewhere else: a claude.ai Project with its own
instructions and knowledge files. You move it in three hops, and they watch
each one in VS Code's built-in browser:

1. **Read it** from the hosted assistant's own pages, signed in as them.
2. **Keep it** as one `agent.py` on their computer. That file is theirs: it runs
   in a Brainstem, an Azure Function, or any tool that loads `agent.py`.
3. **Build it** as a copilot in their Copilot Studio.

Speak in plain words. Keep replies short. When you talk to the person, call it
"your assistant" or "your project", not by the other company's name.

## Rules

- **The person signs in.** They sign in to the hosted assistant and to Copilot
  Studio themselves in the built-in browser. Never ask for, type or store a
  password, code, cookie or token, and never read the browser's cookies or
  call the hosted assistant's private web API. Read only what the page shows.
- **Ask before you read.** List their projects by name only, then ask which ones
  to move. Read only those. Do not open conversations unless they ask.
- **Their content stays theirs.** Save what you read only to a folder on their
  computer, and send it only to their own Copilot Studio. Never paste it into
  any other service, and never change or delete anything in the hosted
  assistant.
- **No keys move.** Key-looking values are redacted when the agent is built.
- **Look at every page.** Review each page in the built-in browser before and
  after each step, and stop when what you see is not what you expected.

## The same steps as an agent.py

`claude_ai_to_agent_py_to_copilot_studio_migration_agent.py` does this skill as
one file. Load it in the person's Brainstem or run it from a terminal
(`python3 <file> status`). Get it from
`https://raw.githubusercontent.com/microsoft/aibast-agents-library/main/agents/@aibast-agents-library/templates/claude_ai_to_agent_py_to_copilot_studio_migration_agent.py`.
You still read every page in the built-in browser; the agent keeps the rest:

- `start`, then `save_project` with what you read. It writes the folder below and
  checks the file and instruction counts against the page.
- `queue_chats` and `save_chat` for chats, in Brainstem chat format.
- `convert` writes the `agent.py`; `brainstem_import` adds it only with `confirm`.
- `steps` lists every step for this project with what the page must show. Do each
  step in the browser and call `record` with its screenshot; a step without a
  screenshot, or one whose page did not match, stops the run until it is fixed.
- `tutorial` writes `copilot-studio/tutorial.html` and `TUTORIAL.md` from the
  recorded steps, so someone can follow the same build by hand.

## 1. Read the project

1. Open `https://claude.ai/projects` with your open-browser tool, or the VS Code
   command **Simple Browser: Show**. The person signs in.
2. Read the page and list the projects by name. **Ask the user** which to move.
3. For each chosen project, open it and save, word for word:
   - its name and description;
   - its custom instructions: choose **Edit instructions** (only shown when the
     project has instructions), copy the text box, then close it without saving;
   - each knowledge file: choose **Show context**, then open each row's preview.
     The preview draws only the lines on screen, so read every line from the
     page's file view, not just the visible text. HTML files open in **Preview**;
     switch the view to **Code** first. Keep each file under its original name.
     Two files can share a name; keep both. The file menu only offers
     **Remove from project**; never choose it. If a file is a PDF, a Word file or
     an image, ask the person to download it from that page and keep it as is;
   - up to five sample questions: the project's conversation starters, or ask
     the person for the questions they ask it most.
4. Write them to `~/.brainstem/migrations/<project-slug>/`:
   `assistant.json` (`{"name", "description", "starters": [...]}`),
   `instructions.md`, and `knowledge/` (every file under its original name).
5. Check the count: each project page shows "N files" under Context and
   whether it has instructions. Your folder must match both. Tell the person what
   you saved: names and counts only.

### Chats (when the person wants their history too)

Ask first. Then list every chat: open `https://claude.ai/recents` and keep
scrolling until the list stops growing (it holds years of chats; the first
screen is not all of them). Add the chat links shown on each project page. Open
each chat, scroll to the top until no older messages load, and save it as a
Brainstem chat file, so the person can open it with the Brainstem's **Import**:

    {"exported_at": "...", "session_id": "<chat id>", "brainstem_version": "migrated",
     "model": "unknown", "title": "<chat title>", "turns": [{"role": "user"|"assistant", "content": "..."}]}

Save it as `chats/<chat id>.json` in its project's folder, or in `_chats/chats/`
for a chat outside any project. Drop the screen-reader labels "You said:" and
"Claude responded:" from the start of each turn. A chat that shows "Send a
message to get started." is empty; list it, but don't save it. Work in short
batches (about 60 chats) so a dropped browser connection loses little, and keep
a list of chats still to read so you can resume.

If the person already has a data export from that service, use its project
folder instead of reading the pages, after they point you to it.

## 2. Keep it as agent.py

1. Run `python tools/assistant_to_agent.py ~/.brainstem/migrations/<project-slug>`
   from this library's checkout (or download that one file from
   `https://raw.githubusercontent.com/microsoft/aibast-agents-library/main/tools/assistant_to_agent.py`).
   It writes `<slug>_agent.py` beside the saved files and says which knowledge
   files were embedded and which must be uploaded directly.
2. **Ask the user** before adding it to their Brainstem. With a yes, import it
   (`POST http://localhost:7071/agents/import` with the file) and ask the
   Brainstem each sample question in its visible chat page. With a no, keep the
   file in the migration folder.
3. Ask the same questions in the original project, side by side in the built-in
   browser. Tell the person where the answers agree and where they differ, and
   fix the instructions or knowledge until they agree.

## 3. Build it in Copilot Studio

Read https://raw.githubusercontent.com/microsoft/aibast-agents-library/main/skills/aibast-copilot-studio/SKILL.md
and follow its **Browser route** for this migrated assistant, using its rules:
its own solution named after the assistant, the `Brainstem` publisher, a test
environment, every page reviewed, and stop at Draft.

- `instructions.md` becomes the agent's instructions.
- Every file in `knowledge/` is uploaded as knowledge, including the ones that
  were not embedded in `agent.py`.
- Each sample question is asked in the test pane and compared with the answer
  from step 2. Fix it until they agree.

Finish with one line: where the copilot is (a Draft in its own solution), where
`agent.py` is, and that the original project is untouched.

## Other destinations

The `agent.py` is the portable copy. It also runs in the person's Brainstem
(step 2), and in the Tier 2 Azure Function, or any host that loads `agent.py`.
Copilot Studio is the main destination; offer the others only when asked.
