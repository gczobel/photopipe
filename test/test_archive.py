"""archive: one print to a finished photo, through the real command line with -I."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

import archive

SCRIPT = Path(__file__).resolve().parent.parent / "photopipe.py"
BATCH = """\
batch: b001
origin: Caja de prueba
prints:
  - id: "0001"
    date: "1968"
    event: Picnic
    people: [ana-perez]
    back_text: |
      Ñandú y alegría
      segunda línea
    rotation: 270
    coordinates: [-34.6, -58.4]
    faces:
      - {person: ana-perez, x: 0.1, y: 0.2, w: 0.2, h: 0.4}
"""


def test_archive_one_print(tmp_path):
    folder, out = tmp_path / "b001", tmp_path / "archive"
    folder.mkdir()
    im = Image.new("RGB", (300, 200), "white")
    im.paste("red", (200, 0, 300, 200))  # right edge: on top once turned 270 clockwise
    front = folder / "0001_front.png"
    im.save(front)
    before = front.read_bytes()
    (folder / "batch.yaml").write_text(BATCH)
    (tmp_path / "people.yaml").write_text("people:\n  - {id: ana-perez, name: Ana Pérez}\n")
    cmd = [sys.executable, "-I", str(SCRIPT), "archive", str(folder), "--photo", "0001",
           "--to", str(out)]
    subprocess.run(cmd, check=True)  # noqa: S603
    assert not out.exists()  # dry run
    for _ in range(2):  # a correction rewrites the same file
        subprocess.run([*cmd, "--apply"], check=True)  # noqa: S603

    photo = out / "1968" / "Picnic" / "b001-0001.jpg"
    assert [p for p in out.rglob("*") if p.is_file()] == [photo]
    assert front.read_bytes() == before
    with Image.open(photo) as done:
        assert done.size == (200, 300)
        r, g, _ = done.getpixel((100, 20))
        assert r > 200 > 60 > g
    raw = subprocess.run(["exiftool", "-json", "-struct", "-G1", "-n", str(photo)],  # noqa: S603, S607
                         check=True, capture_output=True, text=True).stdout
    tags = json.loads(raw)[0]
    for key in ("IFD0:ImageDescription", "XMP-dc:Description", "IPTC:Caption-Abstract"):
        assert "Ñandú y alegría\nsegunda línea" in tags[key]
        assert "1968, solo el año" in tags[key]
    assert tags["ExifIFD:DateTimeOriginal"] == "1968:01:01 00:00:00"
    assert str(tags["XMP-photoshop:DateCreated"]) == "1968"
    assert tags["XMP-dc:Subject"] == ["Ana Pérez", "Picnic", "Caja de prueba", "fecha aproximada"]
    assert tags["Composite:GPSLatitude"] == pytest.approx(-34.6)
    face = tags["XMP-mwg-rs:RegionInfo"]["RegionList"][0]
    assert face["Name"] == "Ana Pérez"
    assert (face["Area"]["X"], face["Area"]["Y"]) == pytest.approx((0.2, 0.4))


@pytest.mark.parametrize("change", [
    {"rotation": None}, {"date": "circa 1950"}, {"date": "1968-13"}, {"event": "../x"},
    {"people": ["nobody"]}, {"faces": [{"person": "a", "x": 0.9, "y": 0, "w": 0.2, "h": 0.1}]},
])
def test_plan_refuses_bad_facts(change):
    assert archive.plan({"rotation": 0, **change}, {}, {"a": "Ana"}, (10, 10))[2]


@pytest.mark.parametrize(("date", "folder"), [("", "sin-fecha"), ("1960s", "1960s"),
                                              ("1968-03", "1968")])
def test_folder_without_event(date, folder):
    assert archive.plan({"rotation": 0, "date": date}, {}, {}, (10, 10))[0] == Path(folder)


def test_relation_is_told_and_slash_does_not_split_a_tag():
    entry = {"rotation": 0, "people": ["a"], "place": "Río / Delta"}
    _, tags, problems = archive.plan(entry, {"origin": "Caja/Prueba"}, {"a": "Ana"}, (10, 10),
                                     {"a": "tía"})
    assert not problems
    assert "Personas: Ana (tía)\nLugar: Río / Delta" in tags["XMP-dc:Description"]
    assert tags["XMP-photoshop:Source"] == "Caja/Prueba"
    assert tags["XMP-iptcExt:PersonInImage"] == ["Ana"]
    assert tags["XMP-digiKam:TagsList"] == ["Ana", "Río - Delta", "Caja - Prueba", "sin fecha"]
