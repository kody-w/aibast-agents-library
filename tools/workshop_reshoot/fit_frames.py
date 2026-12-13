"""Bring browser captures to the library's frame standard before evidence.py runs.

The re-shoot pipeline saves frames at 1424 CSS pixels wide as JPEG quality 75 (reshoot_lib.VIEW). A capture from
VS Code's built-in browser on a high-density screen comes out at device pixels (for example 2848 wide). This scales
any wider frame down to exactly 1424 wide, keeps its full height (long Preview frames stay long), and saves it as
JPEG quality 75. It refuses a frame narrower than 1424 or shorter than 863: that is below the site's quality.

    python fit_frames.py <frames dir> [<frames dir> ...]
"""
import sys
from pathlib import Path

from PIL import Image

WIDTH, MIN_HEIGHT, QUALITY = 1424, 863, 75


def fit(path):
    """Return None when the frame meets the standard (rewriting it if needed), else the reason it does not."""
    with Image.open(path) as im:
        w, h = im.size
        if w < WIDTH:
            return f"{w}px wide; captures must be at least {WIDTH}px"
        height = round(h * WIDTH / w)
        if height < MIN_HEIGHT:
            return f"{height}px tall at {WIDTH}px wide; captures must be at least {MIN_HEIGHT}px"
        if (w, h) == (WIDTH, height) and im.format == "JPEG":
            return None
        im.convert("RGB").resize((WIDTH, height), Image.Resampling.LANCZOS).save(
            path, "JPEG", quality=QUALITY, optimize=True)
    return None


def main(dirs):
    bad = {}
    for d in dirs:
        for path in sorted(Path(d).glob("*.jpg")):
            reason = fit(path)
            if reason:
                bad[str(path)] = reason
    for path, reason in bad.items():
        print(f"[below standard] {path}: {reason}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
