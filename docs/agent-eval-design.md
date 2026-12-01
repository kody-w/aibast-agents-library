# Design: check a deployed agent (draft for review)

**Status:** draft. Nothing is built from this page yet.

## The gap

The deploy standard names three check levels: Source, Package and Environment.
Source and Package checks run on every pull request. The Environment level has
no repeatable step: once a person deploys a solution into their own Copilot
Studio, nothing tells them it answers the way the demo did.

## What already exists

| Piece | Where | Covers |
|---|---|---|
| Locked demo cases (prompt, `must_include`, `must_not_include`, `min_words`) | `solutions/<slug>/evals/demo-cases.json` | 7 solutions |
| Preview evidence, captured once in a test environment | `solutions/<slug>/evals/copilot-studio-preview-evidence.json` | 72 solutions |
| Replay against a local Brainstem, exit 1 on failure | `tools/run_demo_cases.py` | Brainstem only |

## Proposal

One more verb in the deploy standard, **check**, run after **deploy**:

1. Read the solution's cases (demo cases if locked, else the preview cases).
2. Send each prompt to the person's deployed agent, as the person, in the
   Copilot Studio test chat.
3. Score each answer with the same rules the Brainstem replay uses:
   every `must_include` present, no `must_not_include`, at least `min_words`.
   No AI judge: the rules are plain text matches, so a pass means the same thing
   every time.
4. Print one line per case and a total ("4 of 5 passed"). Exit codes follow
   [Exit codes and output](exit-codes.md): 0 all passed, 1 any failed.
5. Write the result beside the person's deployment, never back into the library.

The same cases run on three surfaces (Brainstem, the deployed agent, and the
library's own test environment), so a difference between them points at the
deploy, not the agent.

## Boundaries

- Sample data only. The check never asks for or reads customer data.
- No app registration. It uses the person's own sign-in, like `probe`.
- A pass is a smoke check that the deployed agent answers its demo questions.
  It is not a quality rating and not a certification.

## Order of work

1. By hand on three solutions (one with locked demo cases, two with preview
   cases only), keeping every answer.
2. Build the verb from those three and confirm it reproduces the hand results.
3. Lock demo cases for the remaining 65 solutions from their preview evidence.
4. Then run it on all 72.

## Open questions

- Which surface carries the test chat: the Copilot Studio test pane, or
  Microsoft 365 Copilot after publish? The first needs no publish.
- Should the library show "Last checked" per solution from its own test
  environment?
