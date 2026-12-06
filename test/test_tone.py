"""Tests for `tone`. Images are generated here: a clean synthetic original, then
degraded the way an old print degrades (faded, blown out). Never a real print."""

import hashlib

import numpy as np
from PIL import Image, ImageDraw

import photopipe


def make_original(size=(400, 300)):
    """A gray picture with the full tonal range: a ramp plus a few shapes."""
    w, h = size
    ramp = np.tile(np.linspace(0, 255, w), (h, 1)).astype(np.uint8)
    im = Image.fromarray(ramp, "L")
    d = ImageDraw.Draw(im)
    d.rectangle((40, 40, 140, 120), fill=20)
    d.ellipse((220, 150, 340, 260), fill=235)
    d.rectangle((60, 200, 160, 270), fill=128)
    return im


def fade(im):
    """Lift the blacks and flatten the contrast, like a faded print."""
    a = np.asarray(im, dtype=np.float32)
    return Image.fromarray((0.4 * a + 90).astype(np.uint8), "L")


def blow_out(im, fraction=0.3):
    a = np.asarray(im).copy()
    a[:, int(a.shape[1] * (1 - fraction)) :] = 255
    return Image.fromarray(a, "L")


def mae(a, b):
    return float(np.abs(np.asarray(a, np.float32) - np.asarray(b, np.float32)).mean())


def fix(gray_im, name="mild"):
    gray = np.asarray(gray_im)
    lo, hi, gamma = photopipe.tone_levels(gray, *_pcts(name))
    return gray_im.point(photopipe.levels_lut(lo, hi, gamma))


def _pcts(name):
    lo, hi, mid = photopipe.TONE_CANDIDATES[name]
    return lo, hi, mid


def test_levels_restore_a_faded_picture():
    original = make_original()
    faded = fade(original)
    fixed = fix(faded)
    assert mae(fixed, original) < mae(faded, original) / 3
    assert np.asarray(fixed).std() > 1.8 * np.asarray(faded).std()


def test_candidates_stay_close_to_the_original_on_a_clean_picture():
    original = make_original()
    for name in photopipe.TONE_CANDIDATES:
        assert mae(fix(original, name), original) < 25


def test_median_candidate_moves_a_dark_picture_towards_mid_gray():
    dark = Image.fromarray((np.asarray(make_original()) * 0.25).astype(np.uint8), "L")
    plain = np.asarray(fix(dark, "mild")).mean()
    mid = np.asarray(fix(dark, "mid")).mean()
    assert abs(np.median(fix(dark, "mid")) - 128) < abs(np.median(fix(dark, "mild")) - 128)
    assert mid != plain


def test_flat_picture_is_left_alone():
    flat = Image.new("L", (50, 50), 100)
    lo, hi, gamma = photopipe.tone_levels(np.asarray(flat), 0.5, 99.5, True)
    assert photopipe.levels_lut(lo, hi, gamma) == list(range(256))


def test_blown_out_highlights_are_measured():
    white, _ = photopipe.clipped(np.asarray(blow_out(make_original(), 0.3)))
    assert white > 0.25
    clean_white, _ = photopipe.clipped(np.asarray(make_original()))
    assert clean_white < 0.05


def save_front(folder, im, n="0001"):
    path = folder / f"{n}_front.jpg"
    im.convert("RGB").save(path, quality=95)
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_tone_dry_run_writes_nothing(tmp_path, capsys):
    save_front(tmp_path, fade(make_original()))
    assert photopipe.main(["tone", str(tmp_path)]) == 0
    assert "Dry run: 1 fronts" in capsys.readouterr().out
    assert not (tmp_path / "working").exists()


def test_tone_apply_writes_candidates_and_leaves_the_scan_untouched(tmp_path):
    front = save_front(tmp_path, fade(make_original()))
    before = digest(front)
    assert photopipe.main(["tone", str(tmp_path), "--apply"]) == 0
    assert digest(front) == before
    out = tmp_path / "working"
    for name in photopipe.TONE_CANDIDATES:
        assert (out / f"0001_front_{name}.jpg").exists()
    params = (out / "tone_params.csv").read_text()
    assert "0001_front.jpg" in params
    assert "mild" in params


def test_tone_warns_about_blown_out_highlights(tmp_path, capsys):
    save_front(tmp_path, blow_out(make_original(), 0.4))
    assert photopipe.main(["tone", str(tmp_path)]) == 0
    assert "blown out" in capsys.readouterr().out


def test_tone_channel_option_is_used(tmp_path):
    rgb = Image.merge("RGB", [make_original(), fade(make_original()), make_original()])
    rgb.save(tmp_path / "0001_front.jpg", quality=95)
    assert photopipe.main(["tone", str(tmp_path), "--channel", "green", "--apply"]) == 0
    assert "green" in (tmp_path / "working" / "tone_params.csv").read_text()


def test_tone_without_fronts_stops(tmp_path, capsys):
    assert photopipe.main(["tone", str(tmp_path)]) == 1
    assert "No NNNN_front.jpg" in capsys.readouterr().out


def test_tone_flags_a_sepia_front_and_not_a_neutral_one(tmp_path, capsys):
    gray = make_original().convert("RGB")
    gray.save(tmp_path / "0001_front.jpg", quality=95)
    sepia = np.asarray(gray, np.float32) * np.array([1.0, 0.85, 0.6], np.float32)
    Image.fromarray(sepia.astype(np.uint8)).save(tmp_path / "0002_front.jpg", quality=95)
    assert photopipe.main(["tone", str(tmp_path)]) == 0
    lines = {ln[:15]: ln for ln in capsys.readouterr().out.splitlines() if "tint" in ln}
    assert "TINTED" not in lines["0001_front.jpg "]
    assert "TINTED" in lines["0002_front.jpg "]


def test_tone_only_makes_candidates_for_unclear_fronts(tmp_path, capsys):
    make_original().save(tmp_path / "0001_front.jpg", quality=95)  # clear
    fade(make_original()).save(tmp_path / "0002_front.jpg", quality=95)  # flat
    dark = np.asarray(make_original()).copy()
    dark[:, :] = np.minimum(dark, 40)
    Image.fromarray((dark // 8).astype(np.uint8), "L").save(tmp_path / "0003_front.jpg")
    assert photopipe.main(["tone", str(tmp_path), "--apply"]) == 0
    out = tmp_path / "working"
    assert not (out / "0001_front_mild.jpg").exists()
    assert (out / "0002_front_mild.jpg").exists()
    assert (out / "0003_front_strong.jpg").exists()
    choices = photopipe.tone_choices(tmp_path)
    assert set(choices) == {"0002", "0003"}
    assert choices["0002"] == "flat"
    assert "dark" in choices["0003"]
    assert "CHOOSE (dark" in capsys.readouterr().out


def test_tone_all_makes_candidates_for_every_front(tmp_path):
    make_original().save(tmp_path / "0001_front.jpg", quality=95)
    assert photopipe.main(["tone", str(tmp_path), "--all", "--apply"]) == 0
    assert (tmp_path / "working" / "0001_front_mid.jpg").exists()
