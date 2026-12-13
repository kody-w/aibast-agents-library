---
name: get-permit-license-management
description: Add Permit Management Agent to the user's own Copilot Studio. Use when asked to get, add or deploy Permit Management Agent.
---

# Add Permit Management Agent to Copilot Studio

Read https://raw.githubusercontent.com/microsoft/aibast-agents-library/main/skills/aibast-copilot-studio/SKILL.md and follow it exactly for this
library solution:

- Solution: `permit-license-management`
- Name: Permit Management Agent

It owns both routes: the code route (the user answers one question: yes or no)
and the browser route (built in VS Code's built-in browser while they watch).
Every copilot gets its own solution under the `Brainstem` publisher, except the
ready-made export, which keeps its own publisher.
