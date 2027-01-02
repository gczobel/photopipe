"""immich: albums and faces against a small fake of the API."""
from pathlib import Path
from urllib.parse import unquote

import immich
import photopipe

AREA = {"X": 0.5, "Y": 0.5, "W": 0.2, "H": 0.2}


class FakeImmich:
    def __init__(self):
        self.albums, self.people, self.writes = {}, {"Otra": "p0"}, 0
        self.face = {"id": "f1", "imageWidth": 100, "imageHeight": 100, "person": None,
                     "boundingBoxX1": 42, "boundingBoxX2": 60,
                     "boundingBoxY1": 42, "boundingBoxY2": 60}

    def __call__(self, method, path, body=None):
        self.writes += method != "GET" and path != "/search/metadata"
        if path == "/search/metadata":
            return {"assets": {"items": [{"id": "a1"}]}}
        if path.startswith("/albums?assetId="):
            asset = path.split("=")[1]
            return [{"id": n, "albumName": n} for n, ids in self.albums.items() if asset in ids]
        if path.startswith("/albums?"):
            name = unquote(path.split("name=")[1])
            return [{"id": name, "albumName": name}] if name in self.albums else []
        if path == "/albums":
            self.albums[body["albumName"]] = body["assetIds"]
            return {}
        if path.startswith("/albums/"):
            return [{"success": False, "error": "duplicate"}]
        if path.startswith("/people?"):  # one person per page
            page = int(path.split("page=")[1])
            people = [{"name": n, "id": i} for n, i in self.people.items()]
            return {"people": people[page - 1:page], "hasNextPage": page < len(people)}
        if path == "/people":
            self.people[body["name"]] = "p1"
            return {"id": "p1"}
        if method == "PUT":
            pid = path.rsplit("/", 1)[1]
            self.face["person"] = {"name": {v: k for k, v in self.people.items()}[pid]}
            return {}
        return [self.face]


def run(call, name="Ana", apply=True):
    albums = immich.album_names(Path("1968/Picnic/b001-0001.jpg"), "Caja")
    return immich.sync_photo(call, "/x.jpg", albums, [{"Name": name, "Area": AREA}],
                             immich.all_people(call), apply)


def test_sync_writes_once_and_can_be_repeated():
    call = FakeImmich()
    assert run(call, apply=False)[1]
    assert call.writes == 0
    assert run(call)[1]
    assert call.albums == {"1968 · Picnic": ["a1"], "Origen · Caja": ["a1"]}
    assert call.face["person"] == {"name": "Ana"}
    lines, ok = run(call)
    assert ok
    assert "face 'Ana': already named" in lines
    assert immich.all_people(call) == {"Otra": ["p0"], "Ana": ["p1"]}


def test_a_face_with_another_name_is_left_alone():
    call = FakeImmich()
    call.face["person"] = {"name": "Otra"}
    assert not run(call)[1]
    assert call.face["person"] == {"name": "Otra"}


def test_no_event_and_no_origin_means_no_album():
    assert immich.album_names(Path("1968/b001-0001.jpg"), "") == []


def test_archive_only_joins_no_album_and_reports_the_one_it_is_in():
    albums = ["1968 · Picnic", "Origen · Caja"]
    call = FakeImmich()
    call.albums["Origen · Caja"] = ["a1"]
    lines, ok = immich.sync_photo(call, "/x.jpg", albums, [], {}, True, archive_only=True)
    assert not ok
    assert lines == ["album 'Origen · Caja': has this 'solo archivo' photo, left there"]
    assert call.writes == 0
    assert call.albums == {"Origen · Caja": ["a1"]}
    call.albums.clear()
    assert immich.sync_photo(call, "/x.jpg", albums, [], {}, True, archive_only=True) == ([], True)
    assert call.writes == 0


def test_command_takes_a_photo_and_its_back(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "1968" / "Picnic"
    folder.mkdir(parents=True)
    for name in ("b001-0001", "b001-0001-dorso", "b001-0002"):
        (folder / f"{name}.jpg").touch()
    key = tmp_path / "key"
    key.write_text("fake")
    call = FakeImmich()
    monkeypatch.setattr(immich, "connect", lambda url, key: call)
    monkeypatch.setattr(immich, "read_facts",
                        lambda photo: ("Caja", [{"Name": "Ana", "Area": AREA}], False))
    cmd = ["immich", str(tmp_path), "--photo", "b001-0001", "--mount", "/m",
           "--url", "http://immich.invalid", "--key-file", str(key)]
    assert photopipe.main(cmd) == 0
    assert call.writes == 0  # dry run
    said = capsys.readouterr().out
    assert "b001-0002" not in said
    assert said.count("face 'Ana'") == 1  # none for the back

    assert photopipe.main([*cmd, "--apply"]) == 0
    assert call.albums.keys() == {"1968 · Picnic", "Origen · Caja"}
    back = said.split("b001-0001-dorso.jpg")[1]
    assert "1968 · Picnic" in back and "Origen · Caja" in back
