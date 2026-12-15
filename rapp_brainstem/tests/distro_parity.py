"""Keep every distro of the Brainstem on one kernel (see DISTRO-MATRIX.md).

    python rapp_brainstem/tests/distro_parity.py check <source-checkout> <target-checkout>
    python rapp_brainstem/tests/distro_parity.py sync  <source-checkout> <target-checkout>

check: fails on any difference the matrix does not list. Every file under
rapp_brainstem/ (plus the shared root files) must be byte-identical, except
identity and listed drift. The soul manifest is compared as a set of hashes
(each repository annotates it with its own history): the target must know
every default soul the source ever shipped.

sync: makes the target match the source everywhere check looks, keeps the
target's identity and drift files, and merges the soul manifests. It never
touches anything else, then re-checks parity.
"""
import os
import re
import shutil
import subprocess
import sys

KERNEL = "rapp_brainstem"
IDENTITY = {"distro.json"}
DRIFT = {"tui.py"}  # installer fallback; moves beside install.sh with the installer merge
SHARED_ROOT = ["tests/gen_soul_hashes.sh"]
SOUL_MANIFEST = "tests/soul_defaults.sha256"
IGNORE_DIRS = {"__pycache__", ".pytest_cache", ".brainstem_data", ".remote_agents"}
IGNORE_FILES = {  # only used outside a git checkout
    ".brainstem_secret", ".copilot_token", ".copilot_session", ".copilot_pending",
    ".brainstem_book.json", ".brainstem_model", ".repos.json", ".env", ".DS_Store",
    "voice.zip", "voice.json",
}
_HASH_LINE = re.compile(r"^([0-9a-f]{64})\b")


def _kernel_files(root):
    """Tracked plus new, unignored files: git decides what is runtime state."""
    base = os.path.join(root, KERNEL)
    try:
        out = subprocess.run(
            ["git", "-C", base, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."],
            check=True, capture_output=True,
        ).stdout.decode("utf-8").split("\0")
        return {f for f in out if f and os.path.exists(os.path.join(base, f))}
    except (OSError, subprocess.CalledProcessError):
        pass
    found = set()
    for d, dirs, files in os.walk(base):
        dirs[:] = [x for x in dirs if x not in IGNORE_DIRS]
        for f in files:
            if f in IGNORE_FILES or f.endswith(".pyc"):
                continue
            found.add(os.path.relpath(os.path.join(d, f), base))
    return found


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _soul_hashes(path):
    if not os.path.exists(path):
        return {}
    rows = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = _HASH_LINE.match(line)
            if m:
                rows.setdefault(m.group(1), line.rstrip("\n"))
    return rows


def _pairs(a_root, b_root):
    """(relative path, path in a, path in b) for every file parity covers."""
    exempt = IDENTITY | DRIFT
    for rel in sorted(_kernel_files(a_root) | _kernel_files(b_root)):
        if rel not in exempt:
            yield f"{KERNEL}/{rel}", os.path.join(a_root, KERNEL, rel), os.path.join(b_root, KERNEL, rel)
    for rel in SHARED_ROOT:
        yield rel, os.path.join(a_root, rel), os.path.join(b_root, rel)


def check(a_root, b_root):
    problems = []
    for rel, a, b in _pairs(a_root, b_root):
        if not os.path.exists(a) or not os.path.exists(b):
            problems.append(f"only in {b_root if os.path.exists(b) else a_root}: {rel}")
        elif rel == f"{KERNEL}/{SOUL_MANIFEST}":
            if not set(_soul_hashes(a)) <= set(_soul_hashes(b)):
                problems.append(f"target is missing source soul hashes: {rel}")
        elif _read(a) != _read(b):
            problems.append(f"differs: {rel}")
    return problems


def sync(src_root, dst_root):
    changed = []
    for rel, src, dst in _pairs(src_root, dst_root):
        if rel == f"{KERNEL}/{SOUL_MANIFEST}":
            merged = _soul_hashes(dst)
            new = {h: line for h, line in _soul_hashes(src).items() if h not in merged}
            if new:
                with open(dst, "a", encoding="utf-8") as f:
                    for line in new.values():
                        f.write(line + "\n")
                changed.append(rel)
            continue
        if not os.path.exists(src):
            if os.path.exists(dst):
                os.remove(dst)
                changed.append(rel)
            continue
        if os.path.exists(dst) and _read(src) == _read(dst):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        changed.append(rel)
    return changed


def main(argv):
    if len(argv) != 4 or argv[1] not in ("check", "sync"):
        sys.exit(__doc__)
    mode, a, b = argv[1:]
    if mode == "sync":
        for rel in sync(a, b):
            print("SYNCED", rel)
    found = check(a, b)
    for p in found:
        print("DRIFT", p)
    print("parity OK" if not found else f"{len(found)} unlisted difference(s); see {KERNEL}/DISTRO-MATRIX.md")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
