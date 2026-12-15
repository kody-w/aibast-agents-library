# Brainstem as an MCP server

`tools/brainstem_mcp.py` lets any AI that speaks the Model Context Protocol drive a person's
own Brainstem. The AI does not need to know what an agent file is.

## What the AI gets

Two tools, on purpose:

| Tool | What it does |
|---|---|
| `brainstem_status` | Says whether the Brainstem is running and signed in, and which agents are loaded. Reads `/health`. |
| `brainstem_chat` | Sends plain words to the Brainstem and returns its answer. Posts to `/chat`. |

There is no tool per agent. Every job still runs through chat, so the Brainstem picks its own
agent and two different AIs get the same result. That is rule 2 of [the AIBAST pattern](aibast-pattern.md).

## Add it

Claude Code:

```
claude mcp add brainstem -- python3 /path/to/tools/brainstem_mcp.py
```

Any client that reads an `mcpServers` block:

```json
{
  "mcpServers": {
    "brainstem": { "command": "python3", "args": ["/path/to/tools/brainstem_mcp.py"] }
  }
}
```

Set `BRAINSTEM_URL` if the Brainstem is not at `http://localhost:7071`.

## What it is not

- Not a service. The AI client starts it when it needs it and stops it afterwards. Nothing
  runs in the background and nothing is added to the Brainstem.
- Not a store. The conversation is held in memory for that one run and nothing is written to disk.
- Not a way around the yes. Agents can change things on the person's device; the tool tells
  the AI to confirm a change only after the person agrees.

Python standard library only. Experimental, not an officially supported Microsoft product.
