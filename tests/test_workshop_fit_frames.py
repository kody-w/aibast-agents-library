"""Browser captures are brought to the library's frame standard, or refused (tools/workshop_reshoot/fit_frames.py)."""
import pytest

Image = pytest.importorskip("PIL.Image")

from tools.workshop_reshoot import fit_frames as F


def _jpg(path, size):
    Image.new("RGB", size, "white").save(path, "JPEG")
    return path


def test_high_density_capture_is_scaled_to_the_site_width(tmp_path):
    frame = _jpg(tmp_path / "01-create-blank-agent.jpg", (2848, 1726))
    assert F.main([tmp_path]) == 0
    with Image.open(frame) as im:
        assert im.size == (1424, 863)


def test_long_preview_capture_keeps_its_full_height(tmp_path):
    frame = _jpg(tmp_path / "18-ai-01.jpg", (2848, 4894))
    assert F.main([tmp_path]) == 0
    with Image.open(frame) as im:
        assert im.size == (1424, 2447)


def test_capture_below_the_standard_is_refused_and_left_alone(tmp_path):
    small = _jpg(tmp_path / "02-name-agent.jpg", (1280, 780))
    assert F.main([tmp_path]) == 1
    with Image.open(small) as im:
        assert im.size == (1280, 780)
