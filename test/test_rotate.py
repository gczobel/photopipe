"""Tests for `rotate`. Synthetic images only."""

import pytest
from PIL import Image

import photopipe

BATCH = """\
# keep this comment
batch: b001
prints:
  - id: "0001"
  - id: "0002"
    rotation: 90
    rotation_source: owner
  - id: "0003"
"""

ORANGE = (240, 150, 30)


def front_with_imprint(path, edge=None):
    """A dark synthetic front, with an orange patch along one edge when given."""
    im = Image.new("RGB", (600, 400), (60, 70, 80))
    boxes = {
        "bottom": (400, 360, 560, 385),
        "top": (40, 15, 200, 40),
        "right": (565, 200, 590, 360),
        "left": (10, 40, 35, 200),
    }
    if edge:
        im.paste(ORANGE, boxes[edge])
    im.save(path, quality=95)


@pytest.fixture
def batch(tmp_path):
    (tmp_path / "batch.yaml").write_text(BATCH)
    for n in ("0001", "0002", "0003"):
        front_with_imprint(tmp_path / f"{n}_front.jpg")
    return tmp_path


@pytest.mark.parametrize("edge,expected", [("bottom", 0), ("top", 180), ("right", 90),
                                           ("left", 270)])
def test_the_imprint_edge_gives_the_turn(tmp_path, edge, expected):
    front_with_imprint(tmp_path / "f.jpg", edge)
    assert photopipe.guess_rotation(tmp_path / "f.jpg")[0] == expected


def front_with_box(path, box):
    im = Image.new("RGB", (600, 400), (60, 70, 80))
    im.paste(ORANGE, box)
    im.save(path, quality=95)


@pytest.mark.parametrize("box,expected", [
    ((380, 300, 540, 325), 0),    # inset from the bottom edge, not touching it
    ((40, 330, 200, 355), 0),     # in the bottom-left corner
    ((400, 40, 560, 65), 180),    # in the top-right corner
    ((470, 60, 495, 220), 90),    # tall line inset from the right edge
])
def test_an_inset_or_corner_imprint_still_gives_the_turn(tmp_path, box, expected):
    front_with_box(tmp_path / "f.jpg", box)
    deg, note = photopipe.guess_rotation(tmp_path / "f.jpg")
    assert deg == expected
    assert "imprint" in note


def test_a_square_blob_is_no_signal(tmp_path):
    front_with_box(tmp_path / "f.jpg", (30, 30, 90, 90))
    assert photopipe.imprint_edge(tmp_path / "f.jpg") is None


def test_dry_run_says_which_prints_have_no_signal(batch, capsys):
    photopipe.main(["rotate", str(batch)])
    assert "No signal for 2 prints (0001, 0003)" in capsys.readouterr().out


def test_no_signal_falls_back_to_the_fed_upside_down_default(tmp_path):
    front_with_imprint(tmp_path / "f.jpg")
    deg, note = photopipe.guess_rotation(tmp_path / "f.jpg")
    assert deg == 180
    assert note.startswith("guess")


def test_dry_run_changes_nothing(batch, capsys):
    assert photopipe.main(["rotate", str(batch)]) == 0
    assert (batch / "batch.yaml").read_text() == BATCH
    assert "Dry run" in capsys.readouterr().out
    assert not (batch / "batch.yaml.bak").exists()


def test_apply_records_marked_guesses_and_keeps_owner_values(batch):
    front_with_imprint(batch / "0003_front.jpg", "bottom")
    before = (batch / "0001_front.jpg").read_bytes()
    assert photopipe.main(["rotate", str(batch), "--apply"]) == 0
    data = (batch / "batch.yaml").read_text()
    assert "# keep this comment" in data
    _, parsed, _ = photopipe.load_batch(batch)
    p1, p2, p3 = parsed["prints"]
    assert (p1["rotation"], p1["rotation_source"]) == (180, "guess")
    assert "guess" in p1["rotation_note"]
    assert (p2["rotation"], p2["rotation_source"]) == (90, "owner")
    assert p3["rotation"] == 0
    assert (batch / "batch.yaml.bak").read_text() == BATCH
    assert (batch / "0001_front.jpg").read_bytes() == before


def test_a_second_run_keeps_guesses_unless_redo(batch):
    photopipe.main(["rotate", str(batch), "--apply"])
    front_with_imprint(batch / "0001_front.jpg", "bottom")
    photopipe.main(["rotate", str(batch), "--apply"])
    _, parsed, _ = photopipe.load_batch(batch)
    assert parsed["prints"][0]["rotation"] == 180
    photopipe.main(["rotate", str(batch), "--apply", "--redo"])
    _, parsed, _ = photopipe.load_batch(batch)
    assert parsed["prints"][0]["rotation"] == 0
    assert parsed["prints"][1]["rotation"] == 90  # the owner's value survives --redo


def test_rotate_needs_a_batch_yaml(tmp_path):
    assert photopipe.main(["rotate", str(tmp_path)]) == 1
