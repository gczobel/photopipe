"""Tests for the people list in `cards` and `apply-review`. Every name is made up."""

import json

import pytest
from PIL import Image

import photopipe

BATCH = """\
# batch comment that must survive
batch: b001
prints:
  - id: "0001"
    back_text: "Ana y Luis"
    date: "1974"
    people: [ana-perez]
    needs_check: []
  - id: "0002"
    back_text: ""
    date: ""
    needs_check: []
"""

PEOPLE = """\
# list comment that must survive
people:
  - id: ana-perez
    name: Ana Pérez
    born: "1943"
    aliases: [Ana, Anita]
    note: "mother of Luis"   # inline comment
  - id: luis-gomez
    name: Luis Gómez
    born: ""
    aliases: [Luis]
    note: ""
"""


@pytest.fixture
def batch(tmp_path, monkeypatch):
    monkeypatch.delenv("PHOTOPIPE_PEOPLE", raising=False)
    folder = tmp_path / "b001"
    folder.mkdir()
    (folder / "batch.yaml").write_text(BATCH)
    for n in ("0001", "0002"):
        Image.new("RGB", (400, 300), (200, 190, 170)).save(folder / f"{n}_back.jpg")
        Image.new("RGB", (400, 300), (60, 70, 80)).save(folder / f"{n}_front.jpg")
    return folder


@pytest.fixture
def people_file(tmp_path):
    path = tmp_path / "people.yaml"
    path.write_text(PEOPLE)
    return path


def cards_out(folder):
    return json.loads((folder / "working" / "cards" / "cards.json").read_text())


def write_edits(folder, edits):
    path = folder / "edits.json"
    path.write_text(json.dumps(edits))
    return str(path)


def new_person(**over):
    return {"id": "eva-ruiz", "name": "Eva Ruiz", "born": "1950", "aliases": ["Eva", "Evita"],
            **over}


def test_cards_without_a_people_list_still_carry_the_ids(batch):
    assert photopipe.main(["cards", str(batch)]) == 0
    data = cards_out(batch)
    assert data["cards"][0]["people"] == ["ana-perez"]
    assert data["cards"][1]["people"] == []
    assert "people" not in data["meta"]


def test_cards_pass_the_list_to_the_review_without_private_extras(batch, people_file):
    assert photopipe.main(["cards", str(batch), "--people", str(people_file)]) == 0
    meta = cards_out(batch)["meta"]
    assert meta["people"] == [
        {"id": "ana-perez", "name": "Ana Pérez", "aliases": ["Ana", "Anita"]},
        {"id": "luis-gomez", "name": "Luis Gómez", "aliases": ["Luis"]}]
    plan = json.loads((batch / "working/cards/publish-plan.json").read_text())
    assert plan["documents"][0][0]["data"]["people"] == meta["people"]


def test_the_list_location_comes_from_the_environment(batch, people_file, monkeypatch):
    monkeypatch.setenv("PHOTOPIPE_PEOPLE", str(people_file))
    assert photopipe.main(["cards", str(batch)]) == 0
    assert len(cards_out(batch)["meta"]["people"]) == 2


def test_the_option_beats_the_environment(batch, people_file, tmp_path, monkeypatch):
    other = tmp_path / "other.yaml"
    other.write_text("people:\n  - id: zoe-diaz\n    name: Zoe Díaz\n")
    monkeypatch.setenv("PHOTOPIPE_PEOPLE", str(other))
    assert photopipe.main(["cards", str(batch), "--people", str(people_file)]) == 0
    assert cards_out(batch)["meta"]["people"][0]["id"] == "ana-perez"


def test_cards_stop_when_the_list_is_missing(batch, tmp_path, capsys):
    assert photopipe.main(["cards", str(batch), "--people", str(tmp_path / "nope.yaml")]) == 1
    assert "people" in capsys.readouterr().out
    assert not (batch / "working" / "cards" / "cards.json").exists()


@pytest.mark.parametrize("text", [
    "",
    "people: nope\n",
    "people:\n  - id: a b\n    name: X\n",
    "people:\n  - id: ana\n    name: A\n  - id: ana\n    name: B\n",
    "people:\n  - id: ana\n    name: ''\n",
    "people:\n  - id: ana\n    name: A\n    aliases: Ana\n",
])
def test_cards_stop_on_a_broken_list(batch, tmp_path, text, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text(text)
    assert photopipe.main(["cards", str(batch), "--people", str(bad)]) == 1
    assert "people" in capsys.readouterr().out


def test_apply_writes_people_ids_in_flow_style_and_keeps_comments(batch, people_file):
    edits = write_edits(batch, {"b001-0002": {"people": ["ana-perez", "luis-gomez"]}})
    assert photopipe.main(["apply-review", str(batch), "--edits", edits,
                           "--people", str(people_file)]) == 0
    text = (batch / "batch.yaml").read_text()
    assert "people: [ana-perez, luis-gomez]" in text
    assert "# batch comment that must survive" in text
    assert people_file.read_text() == PEOPLE  # nothing new, nothing touched


def test_apply_can_empty_a_prints_people(batch, people_file):
    edits = write_edits(batch, {"b001-0001": {"people": []}})
    assert photopipe.main(["apply-review", str(batch), "--edits", edits,
                           "--people", str(people_file)]) == 0
    assert "people: []" in (batch / "batch.yaml").read_text()


def test_apply_appends_a_new_person_and_keeps_the_list_comments(batch, people_file):
    edits = write_edits(batch, {
        "new-people": {"people": [new_person()]},
        "b001-0002": {"people": ["eva-ruiz"]}})
    assert photopipe.main(["apply-review", str(batch), "--edits", edits,
                           "--people", str(people_file)]) == 0
    text = people_file.read_text()
    assert "# list comment that must survive" in text and "# inline comment" in text
    assert "- id: eva-ruiz" in text and "aliases: [Eva, Evita]" in text
    assert 'born: "1950"' in text
    assert people_file.with_name("people.yaml.bak").read_text() == PEOPLE
    assert "people: [eva-ruiz]" in (batch / "batch.yaml").read_text()
    # the file stays valid for the next run
    assert photopipe.main(["cards", str(batch), "--people", str(people_file)]) == 0
    assert len(cards_out(batch)["meta"]["people"]) == 3


def test_applying_the_same_new_person_twice_adds_it_once(batch, people_file):
    edits = write_edits(batch, {"new-people": {"people": [new_person()]},
                                "b001-0002": {"people": ["eva-ruiz"]}})
    args = ["apply-review", str(batch), "--edits", edits, "--people", str(people_file)]
    assert photopipe.main(args) == 0
    assert photopipe.main(args) == 0  # a reused review still holds the same edits
    assert people_file.read_text().count("id: eva-ruiz") == 1


@pytest.mark.parametrize("edits", [
    {"b001-0002": {"people": ["nobody"]}},
    {"b001-0002": {"people": "ana-perez"}},
    {"b001-0002": {"people": [5]}},
    {"new-people": {"people": [new_person(id="ana-perez")]}},
    {"new-people": {"people": [new_person(), new_person(name="Other Eva")]}},
    {"new-people": {"people": [new_person(id="Eva Ruiz")]}},
    {"new-people": {"people": [new_person(name=" ")]}},
    {"new-people": {"people": [new_person(aliases="Eva")]}},
    {"new-people": {"people": [new_person(born=1950)]}},
    {"new-people": {"people": "Eva"}},
])
def test_a_bad_people_edit_stops_everything(batch, people_file, edits, capsys):
    good = {"b001-0002": {"note": "fine"}}
    path = write_edits(batch, {**good, **edits})
    assert photopipe.main(["apply-review", str(batch), "--edits", path,
                           "--people", str(people_file)]) == 1
    assert "STOPPED" in capsys.readouterr().out
    assert (batch / "batch.yaml").read_text() == BATCH
    assert people_file.read_text() == PEOPLE
    assert not people_file.with_name("people.yaml.bak").exists()


def test_people_edits_need_the_list_to_be_configured(batch, capsys):
    path = write_edits(batch, {"b001-0002": {"people": ["ana-perez"]}})
    assert photopipe.main(["apply-review", str(batch), "--edits", path]) == 1
    out = capsys.readouterr().out
    assert "STOPPED" in out and "PHOTOPIPE_PEOPLE" in out
    assert (batch / "batch.yaml").read_text() == BATCH


def test_edits_that_do_not_touch_people_never_need_the_list(batch, tmp_path, monkeypatch):
    monkeypatch.setenv("PHOTOPIPE_PEOPLE", str(tmp_path / "missing.yaml"))
    path = write_edits(batch, {"b001-0002": {"note": "fine"}})
    assert photopipe.main(["apply-review", str(batch), "--edits", path]) == 0
