# Kernel drift ledger

`rapp_brainstem/` and `install.sh` are vendored from the Grail kernel,
[kody-w/rapp-installer](https://github.com/kody-w/rapp-installer). Updates flow
one way: Grail → kernel-sync PR → this repository. This ledger names every
vendored file that differs from the pinned Grail commit and why, so drift is
always deliberate and visible. The species contract in
[`GRAIL-SPECIES.json`](GRAIL-SPECIES.json) (see [docs/GRAIL-SPECIES.md](../docs/GRAIL-SPECIES.md))
is the hard gate; this ledger is the explanation.

Rules:

- Every diverged path must appear here. `python scripts/grail_species.py drift <grail-dir> --ledger rapp/KERNEL-DRIFT.md`
  fails when one is missing, and the live species test runs that check.
- A fix that belongs to every Brainstem user goes to the Grail first and comes
  back through a kernel sync. Entries marked *upstream candidate* are waiting on that.
- Identity rewrites (repository URLs, support links, Pages origins) are permanent
  and expected; they are the only edits a distribution is entitled to make.

Pinned Grail: `kody-w/rapp-installer@49db80c8` (kernel 0.6.16). Refresh the pin
and re-run the drift report after each kernel sync.

Since 0.6.18 the Grail and this repository ship **one shared kernel**: every file
under `rapp_brainstem/` is byte-identical in both, except `rapp_brainstem/distro.json`
(this distribution's identity) and the listed drift. The authoritative list is
[`rapp_brainstem/DISTRO-MATRIX.md`](../rapp_brainstem/DISTRO-MATRIX.md), enforced by
`python rapp_brainstem/tests/distro_parity.py check <grail-checkout> .`, and
`.github/workflows/kernel-sync.yml` opens the kernel-sync pull request whenever
either side releases a newer `VERSION`.

The vendored `rapp_brainstem/VERSION` reads 0.6.18 while the pin above still
records the Grail's 0.6.16: the Grail publishes 0.6.18 separately, and the next
kernel-sync run refreshes this pin and the contract in the same commit. Until
then, the 0.6.18 rows below are the shared kernel, not AIBAST-only edits.

| Path | Kind | Why it differs | Disposition |
|---|---|---|---|
| `install.sh` | modified | `BRAINSTEM_REPO_URL` / `BRAINSTEM_REPO_REF` / `BRAINSTEM_VERSION_URL` overrides (what preflight and the staging ring use), sparse partial-clone install, repair path, Ubuntu 24.04 and heartbeat fixes, Microsoft identity; already-running Brainstem on port 7071 is treated as success (restart only when the code changed: a new version, or new commits pulled under the same version; port freed with a re-check loop, plain-words error before any server output) | **upstream candidate** — the override, repair and already-running work belongs in the Grail installer |
| `install.ps1` | modified | same already-running / restart-on-code-change / port re-check behaviour as `install.sh`; when the version matches it still fast-forwards to the branch head and restarts a running Brainstem if the code moved; Microsoft identity | **upstream candidate** |
| `rapp_brainstem/brainstem.py` | modified | shared 0.6.18 kernel: reads the distribution identity from `distro.json` (catalog repo and pins, support issues and form), adds `GET /distro` and `GET /health/public` (CORS for both distributions' Pages origins), fills `{{BRAINSTEM_REPO}}` in the soul | shared kernel; clears when the pin moves to Grail 0.6.18 |
| `rapp_brainstem/index.html` | modified | shared 0.6.18 chat: catalog from `/distro`, jsDelivr first (counted in the library metrics) with raw GitHub fallback, extra catalogs pasted into the chat, VS Code link in a new tab, `?prompt=` prefill, catalog-neutral tour | shared kernel |
| `rapp_brainstem/soul.md`, `rapp_brainstem/tests/soul_defaults.sha256` | modified | one soul for both distributions (repository links come from `distro.json`); the checksum list is the union of both distributions' shipped souls | shared kernel |
| `rapp_brainstem/start.sh`, `rapp_brainstem/README.md`, `rapp_brainstem/CONSTITUTION.md` | modified | installer URL derived from `distro.json`; one README and constitution listing both distributions | shared kernel |
| `rapp_brainstem/VERSION` | modified | 0.6.18, the shared kernel release | clears with the next pin refresh |
| `rapp_brainstem/distro.json` | only vendored | this distribution's identity: `microsoft/aibast-agents-library`, its catalog pin and jsDelivr snapshot (`tools/agents_cdn.py check`), support issues and Microsoft Form | permanent (the only identity file) |
| `rapp_brainstem/DISTRO-MATRIX.md`, `rapp_brainstem/tests/distro_parity.py`, `rapp_brainstem/tests/test_distro.py` | only vendored | by-design versus drift matrix, the parity and sync tool, and their tests | shared kernel |
| `rapp_brainstem/agents/rar_rapp_learn_new_agent.py`, `rapp_brainstem/tests/test_learn_new_agent.py` | only vendored | `@rapp/learn_new` v2.1.0 ships preinstalled in both distributions so the teach loop works on first run | shared kernel |
| `rapp_brainstem/start.ps1` | modified | UTF-8 byte-order mark (PowerShell 5.1 reads the file correctly with it) | **upstream candidate** |
| `rapp_brainstem/tests/test_model_selection.py`, `rapp_brainstem/tests/test_streaming.py` | modified | `sys.path` bootstrap so the suite runs from the repository root as well as from `rapp_brainstem/` | **upstream candidate** |
| `rapp_brainstem/tests/test_polish.py`, `rapp_brainstem/tests/test_security_hardening.py` | modified | tests for the chat catalog, pasted catalogs, installer hardening and the shared `/health/public` origins | shared kernel |
| `rapp_brainstem/tui.py` | only vendored | AIBAST mouse-first terminal UI used by the installer fallback (`461f0b6c`, `44f215ed`, `0194bf3b`) | drift: moves beside `install.sh` when the installers merge |
