"""archive: one print to a finished photo, through the real command line with -I."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

import archive
import immich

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
    reviewed: true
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


# ---------------------------------------------------------------- whole batch

PEOPLE = """\
people:
  - {id: ana-perez, name: Ana Pérez, relation: tía, note: NOTA-SECRETA}
"""


def batch_of(tmp_path, *prints, origin="Caja / Prueba"):
    """A batch folder with a front and a back scan per print, and its people list."""
    folder = tmp_path / "b001"
    folder.mkdir()
    for entry in prints:
        entry.setdefault("rotation", 0)
        entry.setdefault("reviewed", True)
        for side, colour in (("front", "white"), ("back", "gray")):
            im = Image.new("RGB", (60, 40), colour)
            im.paste("red", (40, 0, 60, 40))
            im.save(folder / f"{entry['id']}_{side}.jpg")
    batch = {"batch": "b001", "origin": origin, "prints": list(prints)}
    (folder / "batch.yaml").write_text(json.dumps(batch))  # JSON is YAML
    (tmp_path / "people.yaml").write_text(PEOPLE)
    return folder


def run(folder, out, *extra, code=0):
    cmd = [sys.executable, "-I", str(SCRIPT), "archive", str(folder), "--to", str(out), *extra]
    done = subprocess.run(cmd, capture_output=True, text=True)  # noqa: S603
    assert done.returncode == code, done.stdout + done.stderr
    return done.stdout


def snapshot(root):
    """path -> (hash, modification time) of every file."""
    return {p.relative_to(root).as_posix(): (archive.sha256(p), p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*")) if p.is_file()}


def tags_of(photo):
    raw = subprocess.run(["exiftool", "-json", "-struct", "-G1", "-n", str(photo)],  # noqa: S603, S607
                         check=True, capture_output=True, text=True).stdout
    return json.loads(raw)[0]


def test_whole_batch(tmp_path):
    folder = batch_of(tmp_path, {"id": "0001"}, {"id": "0002", "rotation": None},
                      {"id": "0003", "reviewed": False}, {"id": "0004"})
    out, before = tmp_path / "archive", snapshot(folder)
    said = run(folder, out, code=1)
    assert not out.exists()  # dry run
    assert "2 photos and 0 backs ready, 1 skipped, 1 with problems (0002)" in said
    assert "Skipped, not reviewed (1): 0003" in said
    assert "0002: problem: rotation is not set" in said
    assert "ImageDescription" not in said  # a short summary

    run(folder, out, "--apply", code=1)
    done = snapshot(out)
    assert sorted(done) == ["sin-fecha/b001-0001.jpg", "sin-fecha/b001-0004.jpg"]
    run(folder, out, "--apply", code=1)
    assert snapshot(out) == done  # same files, not even rewritten
    assert snapshot(folder) == before

    said = run(folder, out, "--photo", "0001", "--photo", "0004")
    assert "2 photos" in said
    assert "ImageDescription" not in said
    assert "ImageDescription" in run(folder, out, "--photo", "0001")
    assert "9999: problem" in run(folder, out, "--photo", "9999", code=1)


def test_back_archive_only_relation_and_slash(tmp_path):
    entry = {"id": "0001", "date": "1968-03-05", "event": "Picnic", "place": "Río / Delta",
             "people": ["ana-perez"], "back_text": "Saludos", "coordinates": [-34.6, -58.4],
             "keep_back": True, "back_rotation": 90, "archive_only": True,
             "faces": [{"person": "ana-perez", "x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2}]}
    folder, out = batch_of(tmp_path, entry), tmp_path / "archive"
    run(folder, out, "--apply")
    front = out / "1968" / "Picnic" / "b001-0001.jpg"
    back = front.with_name("b001-0001-dorso.jpg")
    with Image.open(back) as im:
        assert im.size == (40, 60)
        r, g, _ = im.getpixel((20, 55))  # the red right edge, turned 90, is at the bottom
        assert r > 200 > 60 > g

    photo, other = tags_of(front), tags_of(back)
    assert "Personas: Ana Pérez (tía)" in photo["XMP-dc:Description"]
    assert photo["XMP-iptcExt:PersonInImage"] == ["Ana Pérez"]
    assert photo["XMP-mwg-rs:RegionInfo"]["RegionList"][0]["Name"] == "Ana Pérez"
    keywords = ["Ana Pérez", "Río - Delta", "Picnic", "Caja - Prueba", "solo archivo"]
    for key in ("XMP-dc:Subject", "XMP-digiKam:TagsList", "IPTC:Keywords"):
        assert photo[key] == keywords
        assert other[key] == ["Picnic", "Caja - Prueba", "dorso", "solo archivo"]
    assert "Lugar: Río / Delta" in photo["XMP-dc:Description"]
    assert photo["XMP-photoshop:Source"] == "Caja / Prueba"

    assert other["XMP-dc:Description"] == "Dorso de la foto b001-0001\nSaludos"
    assert other["ExifIFD:DateTimeOriginal"] == "1968:03:05 00:00:01"
    for key in ("XMP-iptcExt:Event", "XMP-photoshop:Source", "IPTC:Source",
                "XMP-iptcExt:LocationShown", "XMP-photoshop:DateCreated",
                "Composite:GPSLatitude", "Composite:GPSLongitude"):
        assert other[key] == photo[key], key
    assert "XMP-iptcExt:PersonInImage" not in other
    assert "XMP-mwg-rs:RegionInfo" not in other

    for done, tags in ((front, photo), (back, other)):
        assert b"NOTA-SECRETA" not in done.read_bytes()
        assert "NOTA-SECRETA" not in json.dumps(tags)

    origin, _, archive_only = immich.read_facts(front)
    assert (origin, archive_only) == ("Caja / Prueba", True)
    assert immich.album_names(front.relative_to(out), origin) == [
        "1968 · Picnic", "Origen · Caja / Prueba"]

    # keep_back turned off: the file stays and is reported
    (folder / "batch.yaml").write_text(json.dumps(
        {"batch": "b001", "prints": [{**entry, "keep_back": False}]}))
    assert "keep_back is off" in run(folder, out, "--apply")
    assert back.is_file()


def test_keep_back_without_a_back_scan(tmp_path):
    folder, out = batch_of(tmp_path, {"id": "0001", "keep_back": True}), tmp_path / "archive"
    (folder / "0001_back.jpg").unlink()
    assert "needs exactly one back scan" in run(folder, out, "--apply", code=1)
    assert not out.exists()


def test_originals(tmp_path):
    folder = batch_of(tmp_path, {"id": "0001"}, {"id": "0002"})
    os.utime(folder / "0001_front.jpg", ns=(10**17, 10**17))
    out, nas = tmp_path / "archive", tmp_path / "nas"
    source = snapshot(folder)
    taken = nas / "b001" / "0002_back.jpg"
    taken.parent.mkdir(parents=True)
    taken.write_bytes(b"something else")
    (nas / "b001" / "batch.yaml").write_text("old")

    said = run(folder, out, "--originals", str(nas), code=1)
    assert "0002: problem: a different file is already in the originals" in said
    assert len(snapshot(nas)) == 2  # dry run

    run(folder, out, "--originals", str(nas), "--apply", code=1)
    copied = snapshot(nas)
    assert taken.read_bytes() == b"something else"
    assert sorted(p.name for p in out.rglob("*.jpg")) == ["b001-0001.jpg"]
    assert not (nas / "b001" / "0002_front.jpg").exists()  # blocked as a whole
    for name in ("0001_front.jpg", "0001_back.jpg"):  # same bytes, same times
        assert copied[f"b001/{name}"] == source[name]
    assert copied["b001/batch.yaml"][0] == source["batch.yaml"][0]
    assert (nas / "b001" / "people.yaml").read_text() == PEOPLE
    old = list((nas / "b001").glob("batch.yaml.*.bak"))
    assert [p.read_text() for p in old] == ["old"]
    assert snapshot(folder) == source

    taken.unlink()
    run(folder, out, "--originals", str(nas), "--apply")
    copied, done = snapshot(nas), snapshot(out)
    run(folder, out, "--originals", str(nas), "--apply")
    assert (snapshot(nas), snapshot(out), snapshot(folder)) == (copied, done, source)


@pytest.mark.parametrize("where", ["originals-in-source", "originals-in-archive", "to-in-source"])
def test_refuses_to_write_into_the_wrong_folder(tmp_path, where):
    folder, out = batch_of(tmp_path, {"id": "0001"}), tmp_path / "archive"
    before = snapshot(folder)
    to = folder / "out" if where == "to-in-source" else out
    nas = {"originals-in-source": folder, "originals-in-archive": out / "orig"}.get(where)
    run(folder, to, "--apply", *(["--originals", str(nas)] if nas else []), code=1)
    assert snapshot(folder) == before
    assert not out.exists()
