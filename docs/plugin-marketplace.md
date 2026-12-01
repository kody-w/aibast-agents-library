# Plugin marketplace

The library's Brainstem skills are also published as plugins, so a person can add a whole
industry's solutions to their AI in one step instead of fetching skill links one at a time.

## What is in it

- `aibast-start`: the one start-here skill. It looks at the person's Brainstem, asks what they
  want to get done, and adds the solution that fits.
- One plugin per industry (`aibast-energy`, `aibast-financial-services`, and so on). Each holds
  a `use-<solution>` skill for every solution in that industry.

Every skill adds a solution to the person's own Brainstem, asks one yes first, answers from
sample data, and can undo itself. Experimental, not an officially supported Microsoft product.

## Add it in Claude Code

```
claude plugin marketplace add microsoft/aibast-agents-library --sparse .claude-plugin plugins
claude plugin install aibast-start@aibast-agents-library
```

`--sparse` keeps the download to the two folders the marketplace needs. Then say:
"Start with Brainstem."

Other tools that read the Agent Skills format can use the same folders directly: each
`plugins/<name>/skills/<skill>/SKILL.md` is a standard skill.

## How it is built

Everything under `plugins/` and `.claude-plugin/marketplace.json` is generated. Do not edit it
by hand.

```
python tools/build_brainstem_skills.py     # solutions/<slug>/brainstem/SKILL.md
python tools/build_plugin_marketplace.py   # plugins/ and .claude-plugin/marketplace.json
```

Both take `--check`, which fails when a committed file is out of date. Plugins carry no
version number, so Claude Code treats each new commit as an update.
