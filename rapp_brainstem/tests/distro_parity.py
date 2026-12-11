"""Fail when two distro checkouts differ anywhere DISTRO-MATRIX.md does not allow.

    python rapp_brainstem/tests/distro_parity.py <grail-checkout> <downstream-checkout>

Every file under rapp_brainstem/ must be byte-identical except the paths below.
Identity is permanent; drift entries must shrink to nothing over time.
"""
import filecmp
import os
import sys

IDENTITY = {"distro.json"}
DRIFT = {"tui.py"}  # installer fallback; moves beside install.sh with the installer merge
IGNORE_DIRS = {"__pycache__", ".pytest_cache", ".brainstem_data", ".remote_agents"}
IGNORE_FILES = {
    ".brainstem_secret", ".copilot_token", ".copilot_session", ".brainstem_model",
    ".env", ".DS_Store", "voice.zip", "voice.json",
}


def _files(root):
    out = set()
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in IGNORE_DIRS and not x.startswith(".")]
        for f in files:
            if f in IGNORE_FILES or f.endswith(".pyc"):
                continue
            out.add(os.path.relpath(os.path.join(d, f), root))
    return out


def parity(a_root, b_root):
    a, b = os.path.join(a_root, "rapp_brainstem"), os.path.join(b_root, "rapp_brainstem")
    fa, fb = _files(a), _files(b)
    allowed = IDENTITY | DRIFT
    problems = []
    for rel in sorted(fa | fb):
        if rel in allowed:
            continue
        if rel not in fa or rel not in fb:
            problems.append(f"only in {'downstream' if rel in fb else 'grail'}: {rel}")
        elif not filecmp.cmp(os.path.join(a, rel), os.path.join(b, rel), shallow=False):
            problems.append(f"differs: {rel}")
    return problems


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    found = parity(sys.argv[1], sys.argv[2])
    for p in found:
        print("DRIFT", p)
    print("parity OK" if not found else f"{len(found)} unlisted difference(s); see DISTRO-MATRIX.md")
    sys.exit(1 if found else 0)
