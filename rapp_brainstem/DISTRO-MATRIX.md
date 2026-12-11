# Grail distro matrix: by design versus drift

One Brainstem and two distributions:

| Distro | Repository | Catalog (RAR) | Audience |
|---|---|---|---|
| Grail (community) | `kody-w/rapp-installer` | `kody-w/RAR` | community |
| AIBAST | `microsoft/aibast-agents-library` | `microsoft/aibast-agents-library` | business and industry |

**The rule:** every file under `rapp_brainstem/` is byte-identical in both
repositories, except the files listed as **identity** below. Identity lives
only in `rapp_brainstem/distro.json`. The Grail ships no `distro.json` and uses
the defaults in `brainstem.py`. Any other difference counts as **drift**, and
`tests/distro_parity.py` fails when it finds an unlisted one:

```bash
python rapp_brainstem/tests/distro_parity.py <grail-checkout> <aibast-checkout>
```

Classes:

- **identity**: needed difference; stays forever.
- **aligned**: was drift, now one shared version.
- **drift**: still differs; has an owner decision and the target it moves to.
- **downstream**: outside `rapp_brainstem/` and owned by one repository; never synced.

## Kernel directory (`rapp_brainstem/`)

| Path | Class | Grail | AIBAST | Decision |
|---|---|---|---|---|
| `distro.json` | identity | absent (defaults) | catalog repo, revision, CDN commit; support issues and form | The only allowed difference. |
| `brainstem.py` | aligned | 0.6.16 | 0.6.17 | 0.6.18 reads `distro.json`; adds `/distro` and `/health/public`; help form is optional; trusted origins are one shared union. |
| `VERSION` | aligned | 0.6.16 | 0.6.17 | 0.6.18 in both. |
| `index.html` | aligned | raw catalog, kody-w | CDN catalog, AIBAST | Same file in both. It reads the catalog from `/distro`, fetches CDN-first with raw fallback, and adopts AIBAST's prompt prefill, plain labels and safe VS Code link. |
| `start.sh` | aligned | kody-w URL | AIBAST URL | Install URL read from `distro.json`. |
| `start.ps1` | aligned | no BOM | BOM | ASCII-only, so the BOM was dropped. |
| `tests/` | aligned | 0.6.16 suite | fixes + model tests | Union; `test_distro.py` covers both modes. |
| `tests/soul_defaults.sha256` | aligned | own hashes | own hashes | Append-only union of both distros. |
| `distro.json` schema | aligned | — | — | `name`, `repo`, `support` (issues, optional form) and `catalog`. The installer link is derived from `repo` (`https://<owner>.github.io/<repo>/install.sh`). `tour_pick` and `install_url` were removed. |
| Tour "grab an agent" step | aligned | learn_new | Meeting Prep | Same for both distros. It suggests the active catalog's `starter` agent (`"starter": true` or a `starter` tag), otherwise any agent. |
| `soul.md` | aligned | kody-w install lines | AIBAST lines + repair line | One soul. Links use `{{BRAINSTEM_REPO}}`, which the kernel fills from the distro. The Brain Surgeon repair line is adopted. |
| `README.md`, `CONSTITUTION.md` | aligned | 0.6.16 | + Learn/Teach/Keep, Article IX | One text in both. Adopts AIBAST's doctrine and "One Grail Kernel" article, and lists both distros' install lines. |
| `agents/rar_rapp_learn_new_agent.py`, `tests/test_learn_new_agent.py` | aligned | fetched from RAR in tour | bundled v2.1.0 | Bundled in both (same v2.1.0 bytes) because the teach loop needs it on first run. Follow-up: publish these bytes to kody-w/RAR so the bundle is catalog-pinned. |
| `tui.py` | drift | absent | installer fallback TUI | Belongs to the installer, not the kernel. Moves beside `install.sh` when the installers merge. |

## Repository root

| Path | Class | Decision |
|---|---|---|
| `install.sh`, `install.ps1`, `install.cmd`, `install.command` | drift (mechanism) + identity (URLs, Microsoft help form) | Upstream the AIBAST mechanisms (source overrides, sparse clone, repair, rescue prompt) to both, with URLs as the only difference. These installers are sacred, so test on a fresh machine before changing them. |
| `skill.md` | identity (URLs) + drift (steps) | Same steps; URLs differ. |
| `community_rapp/` | downstream (Grail) | Hippocampus installer path. |
| Catalog: `agents/@aibast-agents-library/`, `registry.json`, `build_registry.py`, `tools/agents_cdn.py` | downstream (AIBAST) | Business catalog and its slim CDN snapshot. |
| `rapp_ai/`, Pages (`index.html`, `docs/`, `metrics.html`, ...), Power Platform zip | downstream (AIBAST) | Never synced. |

## Shared capabilities (same in both, decided)

| Capability | Decision |
|---|---|
| CDN-first catalog fetch | Both distros. jsDelivr hits are the download metric; raw GitHub is the fallback. The Grail's CDN commit equals its revision. |
| Help path | Kernel supports issue and form modes; the distro picks one. |
| Added catalogs | Paste a GitHub, Pages, raw or jsDelivr link to any RAR-shaped repo into the chat. It is pinned to the resolved commit, stored in the browser and searched beside the built-in catalog. Installs are still SHA-256 verified. No kernel API is involved (Article IX). |
