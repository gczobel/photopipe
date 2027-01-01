"""immich: albums and faces against a small fake of the API."""
from pathlib import Path
from urllib.parse import unquote

import immich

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
