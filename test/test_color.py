"""Tests for `color-trial`, `color-apply` and the corrected front in `cards`. Synthetic only."""

import json

import numpy as np
import pytest
from PIL import Image

import photopipe

BATCH = """\
batch: b001
prints:
  - id: "0001"
    rotation: 90
  - id: "0002"
"""


@pytest.fixture
def batch(tmp_path):
    (tmp_path / "batch.yaml").write_text(BATCH)
    for n in ("0001", "0002"):
        Image.new("RGB", (400, 300), (200, 190, 170)).save(tmp_path / f"{n}_back.jpg")
        Image.new("RGB", (400, 300), (190, 170, 150)).save(tmp_path / f"{n}_front.jpg",
                                                           dpi=(600, 600))
    return tmp_path


def test_recipe_gains_move_the_channels():
    im = Image.new("RGB", (4, 4), (100, 100, 100))
    out = photopipe.apply_recipe(im, {**photopipe.COLOR_DEFAULT, "r": 1.2, "b": 0.8})
    r, g, b = out.getpixel((0, 0))
    assert (r, g, b) == (120, 100, 80)


def test_red_desat_touches_red_but_not_green():
    red, green = (220, 40, 40), (40, 200, 40)
    recipe = {**photopipe.COLOR_DEFAULT, "red_desat": 0.5}
    for color, changed in ((red, True), (green, False)):
        out = photopipe.apply_recipe(Image.new("RGB", (2, 2), color), recipe).getpixel((0, 0))
        assert (np.abs(np.array(out) - np.array(color)).max() > 20) == changed


def test_three_variants_step_down_base_up():
    v = photopipe.vary_recipe(photopipe.COLOR_DEFAULT, "warmth", 0.1)
    assert [v[k]["r"] for k in "ABC"] == [0.9, 1.0, 1.1]
    assert [v[k]["b"] for k in "ABC"] == [1.1, 1.0, 0.9]


def test_trial_writes_one_image_and_a_recipe_file_and_numbers_rounds(batch):
    assert photopipe.main(["color-trial", str(batch), "--photo", "0001"]) == 0
    out = batch / "working" / "color"
    trial = json.loads((out / "trial_01.json").read_text())
    assert set(trial) == {"A", "B", "C"}
    width, height = Image.open(out / "trial_01.jpg").size
    tile = (width - 16) // 3
    assert height > tile  # upright: the landscape front is turned 90, so tiles are tall
    assert photopipe.main(["color-trial", str(batch), "--photo", "0001", "--around",
                           str(out / "trial_01.json"), "--pick", "C", "--step", "0.02"]) == 0
    second = json.loads((out / "trial_02.json").read_text())
    assert second["B"] == trial["C"]
    assert (batch / "0001_front.jpg").exists()


def test_trial_rejects_a_missing_photo_and_a_bad_recipe(batch, capsys):
    assert photopipe.main(["color-trial", str(batch), "--photo", "0099"]) == 1
    bad = batch / "bad.json"
    bad.write_text('{"nope": 1}')
    assert photopipe.main(["color-trial", str(batch), "--photo", "0001",
                           "--around", str(bad)]) == 1


def test_apply_dry_run_writes_nothing_then_apply_keeps_scans_and_cards_use_it(batch):
    recipe = batch / "r.json"
    recipe.write_text(json.dumps({"r": 1.2}))
    before = (batch / "0001_front.jpg").read_bytes()
    assert photopipe.main(["color-apply", str(batch), "--recipe", str(recipe)]) == 0
    assert not (batch / "working" / "color").exists()
    assert photopipe.main(["color-apply", str(batch), "--recipe", str(recipe),
                           "--prints", "0001", "--apply"]) == 0
    out = batch / "working" / "color"
    assert (out / "0001_front.jpg").exists() and not (out / "0002_front.jpg").exists()
    assert (out / "contact_01.jpg").exists()
    assert (batch / "0001_front.jpg").read_bytes() == before
    assert photopipe.main(["cards", str(batch)]) == 0
    cards = json.loads((batch / "working" / "cards" / "cards.json").read_text())["cards"]
    assert cards[0].get("color_fixed") == "yes" and "color_fixed" not in cards[1]


def test_apply_unknown_print_fails(batch):
    recipe = batch / "r.json"
    recipe.write_text("{}")
    assert photopipe.main(["color-apply", str(batch), "--recipe", str(recipe),
                           "--prints", "0099", "--apply"]) == 1
