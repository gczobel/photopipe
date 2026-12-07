"""Tests for the people list in `cards` and `apply-review`. Every name is made up."""

import json
from datetime import date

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
    folder = tmp_path / "b001"
    folder.mkdir()
    (folder / "batch.yaml").write_text(BATCH)
    for n in ("0001", "0002"):
        Image.new("RGB", (400, 300), (200, 190, 170)).save(folder / f"{n}_back.jpg")
        Image.new("RGB", (400, 300), (60, 70, 80)).save(folder / f"{n}_front.jpg")
    return folder


@pytest.fixture
def people_file(tmp_path):
    path = tmp_path / "private" / "people.yaml"  # not above the batch: found only when given
    path.parent.mkdir()
    path.write_text(PEOPLE)
    return path


def dated_backup(people_file):
    return people_file.with_name(f"people.yaml.{date.today().isoformat()}.bak")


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


def test_the_list_is_found_above_the_batch_folder(batch, people_file):
    library = batch.parent
    people_file.rename(library / "people.yaml")
    assert photopipe.main(["cards", str(batch)]) == 0
    assert len(cards_out(batch)["meta"]["people"]) == 2


def test_the_nearest_list_wins(batch, people_file, tmp_path):
    (tmp_path / "people.yaml").write_text("people:\n  - id: zoe-diaz\n    name: Zoe Díaz\n")
    (batch / "people.yaml").write_text(people_file.read_text())
    assert photopipe.main(["cards", str(batch)]) == 0
    assert cards_out(batch)["meta"]["people"][0]["id"] == "ana-perez"


def test_the_option_beats_a_list_found_above(batch, people_file, tmp_path):
    other = tmp_path / "people.yaml"
    other.write_text("people:\n  - id: zoe-diaz\n    name: Zoe Díaz\n")
    assert photopipe.main(["cards", str(batch), "--people", str(people_file)]) == 0
    assert cards_out(batch)["meta"]["people"][0]["id"] == "ana-perez"


def test_without_a_list_cards_say_so(batch, capsys):
    assert photopipe.main(["cards", str(batch)]) == 0
    assert "people.yaml" in capsys.readouterr().out
    assert "people" not in cards_out(batch)["meta"]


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
    assert dated_backup(people_file).read_text() == PEOPLE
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
    assert not dated_backup(people_file).exists()


def test_people_edits_need_the_list_to_be_configured(batch, capsys):
    path = write_edits(batch, {"b001-0002": {"people": ["ana-perez"]}})
    assert photopipe.main(["apply-review", str(batch), "--edits", path]) == 1
    out = capsys.readouterr().out
    assert "STOPPED" in out and "people.yaml" in out
    assert (batch / "batch.yaml").read_text() == BATCH


def test_edits_that_do_not_touch_people_never_need_the_list(batch, tmp_path):
    path = write_edits(batch, {"b001-0002": {"note": "fine"}})
    assert photopipe.main(["apply-review", str(batch), "--edits", path]) == 0


# ---- implausible ages (#37): a question in needs_check, never a change to the date

ANA = {"id": "ana-perez", "name": "Ana Pérez", "born": "1943"}


def flags(date="1974", person=ANA, **entry):
    return photopipe.age_flags({"date": date, "people": [person["id"]], **entry}, [person])


@pytest.mark.parametrize("entry", [
    {"date": "1943"},  # the birth year itself
    {"date": "1974"},
    {"date": "1974-08-15"},
    {"date": "2043"},  # exactly 100
    {"date": "1940s"},  # the decade overlaps the birth year
    {"date": "1950", "date_bound": "not-after"},  # 1950 or earlier can still be after 1943
    {"date": "1930", "date_bound": "not-before"},  # 1930 or later says nothing against 1943
    {"date": "1941", "date_bound": "circa"},  # circa is a few years either way
    {"date": ""},
])
def test_plausible_ages_raise_no_flag(entry):
    assert photopipe.age_flags({**entry, "people": ["ana-perez"]}, [ANA]) == []


@pytest.mark.parametrize("entry", [
    {"date": "1940"},
    {"date": "1942-12-31"},
    {"date": "1930s"},
    {"date": "1940", "date_bound": "not-after"},  # 1940 or earlier is before 1943 for sure
    {"date": "1938", "date_bound": "circa"},
])
def test_a_date_before_the_birth_year_is_flagged(entry):
    [line] = photopipe.age_flags({**entry, "people": ["ana-perez"]}, [ANA])
    assert "Ana Pérez" in line and "1943" in line and "before" in line


def test_a_very_old_age_is_flagged():
    [line] = flags(date="2060")
    assert "Ana Pérez" in line and "100" in line
    assert flags(date="2043") == []
    assert len(flags(date="2050", date_bound="not-before")) == 1  # 2050 or later


def test_the_birth_year_can_be_written_loosely():
    for born in ("circa 1943", "1943-05", "1943-05-02"):
        assert flags(date="1900", person={**ANA, "born": born}) != []
        assert flags(date="1974", person={**ANA, "born": born}) == []


@pytest.mark.parametrize("born", ["", "unknown"])
def test_no_usable_birth_year_means_no_flag(born):
    assert flags(date="1900", person={**ANA, "born": born}) == []


def test_only_people_on_the_print_are_checked(batch, people_file):
    text = (batch / "batch.yaml").read_text().replace(
        '    date: "1974"\n', '    date: "1930"\n')
    (batch / "batch.yaml").write_text(text)
    assert photopipe.main(["cards", str(batch), "--people", str(people_file)]) == 0
    cards = cards_out(batch)["cards"]
    assert any("Ana Pérez" in line for line in cards[0]["needs_check"])
    assert cards[1]["needs_check"] == []


def test_the_flag_is_in_the_card_and_batch_yaml_and_the_date_stay_as_they_were(
        batch, people_file):
    text = (batch / "batch.yaml").read_text().replace(
        '    date: "1974"\n', '    date: "1930"\n')
    (batch / "batch.yaml").write_text(text)
    assert photopipe.main(["cards", str(batch), "--people", str(people_file)]) == 0
    assert photopipe.main(["cards", str(batch), "--people", str(people_file)]) == 0
    card = cards_out(batch)["cards"][0]
    assert len([x for x in card["needs_check"] if "Ana Pérez" in x]) == 1
    assert (batch / "batch.yaml").read_text() == text


def test_the_flag_follows_the_language_option(batch, people_file):
    text = (batch / "batch.yaml").read_text().replace(
        '    date: "1974"\n', '    date: "1930"\n')
    (batch / "batch.yaml").write_text(text)
    assert photopipe.main(["cards", str(batch), "--people", str(people_file),
                           "--lang", "es"]) == 0
    [line] = cards_out(batch)["cards"][0]["needs_check"]
    assert "anterior" in line and "Ana Pérez" in line


# ---- `people` subcommands: what the skill uses to keep the list up to date by itself

def run_people(people_file, *args):
    return photopipe.main(["people", *args, "--people", str(people_file)])


def test_match_finds_an_exact_alias(people_file, capsys):
    assert run_people(people_file, "match", "anita") == 0  # case and accents do not matter
    assert capsys.readouterr().out.split() == ["match", "ana-perez"]


def test_match_finds_a_close_spelling_but_does_not_call_it_a_match(people_file, capsys):
    assert run_people(people_file, "match", "Gomes") == 0
    out = capsys.readouterr().out
    assert out.startswith("close") and "luis-gomez" in out


def test_match_says_none_for_a_stranger(people_file, capsys):
    assert run_people(people_file, "match", "Zacarías") == 0
    assert capsys.readouterr().out.strip() == "none"


def test_match_reports_every_person_a_shared_name_fits(people_file, capsys):
    run_people(people_file, "add", "--name", "Ana Ruiz", "--alias", "Ana")
    capsys.readouterr()
    run_people(people_file, "match", "Ana")
    assert capsys.readouterr().out.split() == ["ambiguous", "ana-perez", "ana-ruiz"]


def test_add_creates_a_person_with_a_free_id_and_keeps_the_comments(people_file, capsys):
    assert run_people(people_file, "add", "--name", "Eva Ruiz", "--alias", "Evita",
                      "--note", "from b001-0007") == 0
    assert capsys.readouterr().out.strip() == "eva-ruiz"
    text = people_file.read_text()
    assert "# list comment that must survive" in text and "# inline comment" in text
    assert "aliases: [Evita]" in text and 'born: ""' in text
    assert dated_backup(people_file).read_text() == PEOPLE
    # the name itself is an alias, so the next print that writes "Eva Ruiz" finds her
    run_people(people_file, "match", "Eva Ruiz")
    assert capsys.readouterr().out.split() == ["match", "eva-ruiz"]


def test_add_gives_a_second_person_with_the_same_name_a_new_id(people_file, capsys):
    run_people(people_file, "add", "--name", "Eva Ruiz", "--force")
    run_people(people_file, "add", "--name", "Eva Ruiz", "--force")
    assert capsys.readouterr().out.split() == ["eva-ruiz", "eva-ruiz-2"]


def test_add_refuses_a_name_already_in_the_list(people_file, capsys):
    assert run_people(people_file, "add", "--name", "Ana Pérez") == 1
    assert "ana-perez" in capsys.readouterr().out
    assert people_file.read_text() == PEOPLE


def test_add_needs_a_name(people_file):
    assert run_people(people_file, "add", "--name", " ") == 1


def test_alias_adds_a_spelling_once(people_file, capsys):
    assert run_people(people_file, "alias", "luis-gomez", "Luiz", "luiz") == 0
    text = people_file.read_text()
    assert "aliases: [Luis, Luiz]" in text
    assert "# list comment that must survive" in text
    assert photopipe.main(["people", "match", "Luiz", "--people", str(people_file)]) == 0
    assert "luis-gomez" in capsys.readouterr().out


def test_alias_refuses_a_person_who_is_not_in_the_list(people_file):
    assert run_people(people_file, "alias", "nobody", "X") == 1
    assert people_file.read_text() == PEOPLE


def test_alias_refuses_a_spelling_that_belongs_to_someone_else(people_file, capsys):
    assert run_people(people_file, "alias", "luis-gomez", "Anita") == 1
    assert "ana-perez" in capsys.readouterr().out
    assert people_file.read_text() == PEOPLE


def test_the_people_commands_need_the_list(capsys):
    assert photopipe.main(["people", "match", "Ana"]) == 1
    assert "people.yaml" in capsys.readouterr().out


def test_the_people_commands_find_the_list_from_a_batch_folder(batch, people_file, capsys):
    people_file.rename(batch.parent / "people.yaml")
    assert photopipe.main(["people", "match", "Ana", "--batch", str(batch)]) == 0
    assert capsys.readouterr().out.strip() == "match ana-perez"


def test_the_backup_is_dated_and_keeps_the_list_as_it_was_before_that_days_changes(
        people_file):
    run_people(people_file, "add", "--name", "Eva Ruiz")
    run_people(people_file, "add", "--name", "Zoe Díaz")
    run_people(people_file, "alias", "luis-gomez", "Luiz")
    # three changes, one backup: the state before the first change of the day
    assert dated_backup(people_file).read_text() == PEOPLE
    assert not people_file.with_name("people.yaml.bak").exists()


def test_each_day_gets_its_own_backup(people_file, monkeypatch):
    run_people(people_file, "add", "--name", "Eva Ruiz")
    before_second_day = people_file.read_text()
    monkeypatch.setattr(photopipe, "today", lambda: "2099-01-02")
    run_people(people_file, "add", "--name", "Zoe Díaz")
    assert people_file.with_name("people.yaml.2099-01-02.bak").read_text() == before_second_day
    assert dated_backup(people_file).read_text() == PEOPLE
