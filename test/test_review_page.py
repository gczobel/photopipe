"""Tests for `cards` and `apply-review`. Synthetic data only."""

import json

import pytest
from PIL import Image

import photopipe

BATCH = """\
# a hand-written comment that must survive
batch: b001
era: "1970s"
prints:
  - id: "0001"
    back_text: |
      line one
      line two
    date: "1974-08"
    date_precision: month
    date_source: back
    tone: bw   # keep this comment
    needs_check:
      - "unclear word"
  - id: "0002"
    back_text: ""
    date: ""
    needs_check: []
"""


@pytest.fixture
def batch(tmp_path):
    (tmp_path / "batch.yaml").write_text(BATCH)
    for n in ("0001", "0002"):
        Image.new("RGB", (400, 300), (200, 190, 170)).save(tmp_path / f"{n}_back.jpg")
        Image.new("RGB", (400, 300), (60, 70, 80)).save(tmp_path / f"{n}_front.jpg")
    return tmp_path


def write_edits(folder, edits):
    path = folder / "edits.json"
    path.write_text(json.dumps(edits))
    return str(path)


def test_cards_use_the_batch_qualified_id_and_write_images(batch):
    assert photopipe.main(["cards", str(batch)]) == 0
    out = batch / "working" / "cards"
    data = json.loads((out / "cards.json").read_text())
    assert data["meta"]["batch"] == "b001"
    assert [c["id"] for c in data["cards"]] == ["b001-0001", "b001-0002"]
    assert data["cards"][0]["needs_check"] == ["unclear word"]
    assert (out / "b001-0001_back.jpg").exists()
    assert (out / "b001-0001_front.jpg").exists()


def test_cards_need_a_batch_yaml(tmp_path):
    assert photopipe.main(["cards", str(tmp_path)]) == 1


def test_apply_changes_fields_and_keeps_comments(batch):
    edits = write_edits(batch, {"b001-0001": {"date": "1975", "place": "Haifa",
                                              "note": "free note"}})
    assert photopipe.main(["apply-review", str(batch), "--edits", edits]) == 0
    text = (batch / "batch.yaml").read_text()
    assert "# a hand-written comment that must survive" in text
    assert "# keep this comment" in text
    assert 'date: "1975"' in text
    assert "date_source: owner" in text
    assert "place: Haifa" in text
    assert (batch / "batch.yaml.bak").read_text() == BATCH


def test_apply_back_text_keeps_a_block_and_marks_the_reader(batch):
    edits = write_edits(batch, {"b001-0002": {"back_text": "new\ntext"}})
    assert photopipe.main(["apply-review", str(batch), "--edits", edits]) == 0
    text = (batch / "batch.yaml").read_text()
    assert "back_text: |" in text
    assert "read_by: owner" in text


def test_confirmed_clears_needs_check(batch):
    edits = write_edits(batch, {"b001-0001": {"confirmed": True}})
    assert photopipe.main(["apply-review", str(batch), "--edits", edits]) == 0
    assert "unclear word" not in (batch / "batch.yaml").read_text()


@pytest.mark.parametrize("edits", [
    {"b001-0099": {"note": "x"}},
    {"0001": {"note": "x"}},
    {"b001-0001": {"colour": "x"}},
    {"b001-0001": {"date": "last summer"}},
    {"b001-0001": {"date_bound": "maybe"}},
    {"b001-0001": {"note": 5}},
])
def test_a_bad_edit_stops_everything_and_changes_nothing(batch, edits, capsys):
    good = {"b001-0002": {"note": "fine"}}
    path = write_edits(batch, {**good, **edits})
    assert photopipe.main(["apply-review", str(batch), "--edits", path]) == 1
    assert "STOPPED" in capsys.readouterr().out
    assert (batch / "batch.yaml").read_text() == BATCH
    assert not (batch / "batch.yaml.bak").exists()


def test_cards_measure_the_print_size_from_the_scan_resolution(batch):
    # 1200 x 600 px at 600 dpi is 2 x 1 inch = 5.1 x 2.5 cm, short side first
    Image.new("RGB", (1200, 600), (60, 70, 80)).save(batch / "0001_front.jpg", dpi=(600, 600))
    assert photopipe.main(["cards", str(batch)]) == 0
    cards = json.loads((batch / "working/cards/cards.json").read_text())["cards"]
    assert cards[0]["size_cm"] == "2.5 x 5.1"
    assert cards[1]["size_cm"] == ""  # no resolution in the header: no guess
    text = (batch / "batch.yaml").read_text()
    assert 'size_cm: 2.5 x 5.1' in text.replace('"', "")
    assert "# a hand-written comment that must survive" in text
    assert (batch / "batch.yaml.bak").exists()


def test_cards_keep_a_size_that_is_already_in_batch_yaml(batch):
    Image.new("RGB", (1200, 600), (60, 70, 80)).save(batch / "0001_front.jpg", dpi=(600, 600))
    text = (batch / "batch.yaml").read_text().replace(
        '    date_source: back\n', '    date_source: back\n    size_cm: "9 x 13"\n')
    (batch / "batch.yaml").write_text(text)
    assert photopipe.main(["cards", str(batch)]) == 0
    cards = json.loads((batch / "working/cards/cards.json").read_text())["cards"]
    assert cards[0]["size_cm"] == "9 x 13"


def test_cards_carry_gray_options_only_for_prints_the_tone_step_flagged(batch):
    work = batch / "working"
    work.mkdir()
    (work / "tone_params.csv").write_text(
        "file,channel,candidate,black_point,white_point,gamma,tint,issue\n"
        "0002_front.jpg,luma,mild,0,200,1.0,0.0,dark\n")
    for name in photopipe.TONE_CANDIDATES:
        Image.new("L", (400, 300), 90).save(work / f"0002_front_{name}.jpg")
    assert photopipe.main(["cards", str(batch)]) == 0
    out = work / "cards"
    cards = json.loads((out / "cards.json").read_text())["cards"]
    assert "tone_options" not in cards[0]
    assert cards[1]["tone_issue"] == "dark"
    assert set(cards[1]["tone_options"]) == set(photopipe.TONE_CANDIDATES)
    assert (out / "b001-0002_tone_mild.jpg").exists()


def set_rotation(folder, value):
    text = (folder / "batch.yaml").read_text().replace(
        '    date_source: back\n', f'    date_source: back\n    rotation: {value}\n')
    (folder / "batch.yaml").write_text(text)


def test_cards_rotate_front_and_back_together(batch):
    set_rotation(batch, 90)  # 400 x 300 scans: a quarter turn makes them 300 x 400
    assert photopipe.main(["cards", str(batch)]) == 0
    out = batch / "working" / "cards"
    for side in ("front", "back"):
        turned = Image.open(out / f"b001-0001_{side}.jpg")
        assert turned.width < turned.height
        same = Image.open(out / f"b001-0002_{side}.jpg")
        assert same.width > same.height
    cards = json.loads((out / "cards.json").read_text())["cards"]
    assert [c["rotation"] for c in cards] == ["90", "0"]


def test_cards_turn_clockwise_and_never_touch_the_scan(batch):
    im = Image.new("RGB", (400, 300), (255, 255, 255))
    im.paste((255, 0, 0), (0, 0, 40, 40))  # red mark in the top-left corner
    im.save(batch / "0002_front.jpg", quality=100)
    before = (batch / "0002_front.jpg").read_bytes()
    text = (batch / "batch.yaml").read_text().replace(
        '    back_text: ""\n', '    back_text: ""\n    rotation: 90\n')
    (batch / "batch.yaml").write_text(text)
    assert photopipe.main(["cards", str(batch)]) == 0
    out = Image.open(batch / "working/cards/b001-0002_front.jpg").convert("RGB")
    # a clockwise quarter turn moves the top-left corner to the top-right
    r, g, _ = out.getpixel((out.width - 5, 5))
    assert r > 200 and g < 80
    assert (batch / "0002_front.jpg").read_bytes() == before


def test_apply_sets_rotation_as_a_number_and_marks_the_owner(batch):
    edits = write_edits(batch, {"b001-0001": {"rotation": "180"}})
    assert photopipe.main(["apply-review", str(batch), "--edits", edits]) == 0
    text = (batch / "batch.yaml").read_text()
    assert "rotation: 180" in text
    assert "rotation_source: owner" in text


@pytest.mark.parametrize("value", ["45", "left", "-90", 90])
def test_a_bad_rotation_stops_everything(batch, value):
    path = write_edits(batch, {"b001-0001": {"rotation": value}})
    assert photopipe.main(["apply-review", str(batch), "--edits", path]) == 1
    assert (batch / "batch.yaml").read_text() == BATCH


def test_cards_write_a_publish_plan_with_url_placeholders(batch):
    assert photopipe.main(["cards", str(batch)]) == 0
    out = batch / "working" / "cards"
    plan = json.loads((out / "publish-plan.json").read_text())
    uploads = [f for group in plan["uploads"] for f in group]
    assert sorted(f["name"] for f in uploads) == [
        "b001-0001_back.jpg", "b001-0001_front.jpg", "b001-0002_back.jpg", "b001-0002_front.jpg"]
    assert all((out / f["name"]).exists() and f["path"] == str(out / f["name"]) for f in uploads)
    docs = [d for group in plan["documents"] for d in group]
    assert [d["path"] for d in docs] == [
        "batch/meta", "cards/b001-0001", "cards/b001-0002", "status/review"]
    card = docs[1]["data"]
    assert card["back_url"] == "{{url:b001-0001_back.jpg}}" and card["order"] == 1
    assert "back_image" not in card and docs[-1]["data"] == {"state": "open"}


def test_a_publish_plan_splits_uploads_by_ten_and_documents_by_fifty():
    cards = [{"id": f"b001-{n:04d}", "front_image": f"b001-{n:04d}_front.jpg",
              "back_image": f"b001-{n:04d}_back.jpg"} for n in range(1, 61)]
    plan = photopipe.build_publish_plan("/x", {"batch": "b001"}, cards)
    assert [len(g) for g in plan["uploads"]] == [10] * 12
    assert [len(g) for g in plan["documents"]] == [50, 12]


def test_cards_meta_carries_the_batch_default_tone(batch):
    text = BATCH.replace("batch: b001", "batch: b001\ndefault_tone: color")
    (batch / "batch.yaml").write_text(text)
    photopipe.main(["cards", str(batch)])
    meta = json.loads((batch / "working" / "cards" / "cards.json").read_text())["meta"]
    assert meta["default_tone"] == "color"
