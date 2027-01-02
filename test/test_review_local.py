"""review-local: saving into batch.yaml. Synthetic data only."""

import http.client
import io
import json
import os
import threading
import urllib.error

import pytest
from PIL import Image
from ruamel.yaml import YAML

import photopipe
import review_local

BATCH = """\
# a comment that must survive
batch: b001
origin: Test box
prints:
- id: "0001"
  back_text: |
    line one
    line two
  date: circa 1950
  tone: bw   # keep this comment
  needs_check:
  - unclear word
  - another doubt

# about the second print
- id: "0002"
  date: "1974-08"
  date_bound: not-after
  needs_check: []
"""
PEOPLE = "people:\n- {id: ana-test, name: Ana Test, aliases: [Anita], relation: aunt}\n"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test reached for the network")

    monkeypatch.setattr(review_local, "urlopen", refuse)


@pytest.fixture
def folder(tmp_path):
    batch = tmp_path / "b001"
    batch.mkdir()
    (batch / "batch.yaml").write_text(BATCH)
    (tmp_path / "people.yaml").write_text(PEOPLE)
    for name in ("0001_front", "0001_back", "0002_front"):
        Image.new("RGB", (400, 300), (90, 80, 70)).save(batch / f"{name}.jpg")
    return batch


@pytest.fixture
def session(folder):
    return review_local.Session(folder, folder.parent / "people.yaml", photopipe)


def save(session, pid="0001", **fields):
    return session.save_print(session.page()["version"], pid, fields)


def entry(folder, n=0):
    return YAML(typ="safe").load((folder / "batch.yaml").read_text())["prints"][n]


def backups(folder):
    return list(folder.glob("batch.yaml.*.bak"))


def test_round_trip_keeps_comments_and_untouched_fields(folder, session):
    os.chmod(folder / "batch.yaml", 0o640)
    save(session, reviewed=True, place="Somewhere")
    text = (folder / "batch.yaml").read_text()
    added = "  place: Somewhere\n"
    assert added in text
    assert text.replace("  reviewed: true\n", "").replace(added, "") == BATCH
    assert (folder / "batch.yaml").stat().st_mode & 0o777 == 0o640
    save(session, reviewed=False, place="")
    assert (folder / "batch.yaml").read_text() == BATCH


def test_resolving_doubts_keeps_the_following_comment(folder, session):
    doubts = session.page()["prints"][0]["doubts"]
    save(session, doubts=[{**d, "state": "ok"} for d in doubts])
    text = (folder / "batch.yaml").read_text()
    assert "# about the second print" in text
    assert entry(folder)["needs_check"] == []
    assert entry(folder)["resolved_checks"] == ["unclear word", "another doubt"]
    save(session, doubts=doubts)
    assert (folder / "batch.yaml").read_text() == BATCH


def test_dates(folder, session):
    old = session.page()["prints"][0]["date"]
    assert old == {"q": "aprox", "y": "1950", "m": "", "d": "", "dec": False}
    save(session, date=old)  # not edited: the old form stays
    assert (folder / "batch.yaml").read_text() == BATCH
    save(session, date={**old, "m": "3"})
    e = entry(folder)
    assert (e["date"], e["date_bound"], e["date_precision"], e["date_source"]) == (
        "1950-03", "circa", "month", "owner")
    save(session, "0002", note="x")
    assert entry(folder, 1)["date_bound"] == "not-after"
    save(session, "0002", date={"q": "exacta", "y": "1965", "m": "", "d": "", "dec": True})
    assert (entry(folder, 1)["date"], entry(folder, 1)["date_bound"]) == ("1960s", "exact")


def test_failed_write_leaves_the_original(folder, session, monkeypatch):
    monkeypatch.setattr(review_local.os, "replace", lambda *a: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        save(session, place="Somewhere")
    assert (folder / "batch.yaml").read_text() == BATCH
    assert not list(folder.glob(".batch.yaml*"))


def test_outside_change_is_a_conflict(folder, session):
    version = session.page()["version"]
    (folder / "batch.yaml").write_text(BATCH + "# edited elsewhere\n")
    with pytest.raises(review_local.Conflict):
        session.save_print(version, "0001", {"place": "Somewhere"})
    assert (folder / "batch.yaml").read_text() == BATCH + "# edited elsewhere\n"
    assert not backups(folder)


def test_one_backup_per_session(folder, session):
    save(session, place="One")
    save(session, place="Two")
    assert [p.read_text() for p in backups(folder)] == [BATCH]


def test_coordinates_round_trip_and_clearing(folder, session):
    obelisk = [-34.6037389, -58.3815704]
    save(session, point=obelisk)
    assert entry(folder)["coordinates"] == [-34.603739, -58.38157]
    assert "  coordinates: [-34.603739, -58.38157]\n" in (folder / "batch.yaml").read_text()
    assert session.page()["prints"][0]["point"] == [-34.603739, -58.38157]
    save(session, point=[48.85837, 2.294481])
    assert entry(folder)["coordinates"] == [48.85837, 2.294481]
    save(session, point=None)
    assert (folder / "batch.yaml").read_text() == BATCH


@pytest.mark.parametrize("written", [
    "  coordinates: [48.85837, 2.294481]\n",
    "  coordinates:\n  - 48.85837\n  - 2.294481\n",
])
def test_hand_written_coordinates(folder, written):
    text = BATCH.replace("  - another doubt\n", "  - another doubt\n" + written)
    (folder / "batch.yaml").write_text(text)
    session = review_local.Session(folder, None, photopipe)
    assert session.page()["prints"][0]["point"] == [48.85837, 2.294481]
    save(session, point=[-34.603739, -58.38157])
    assert entry(folder)["coordinates"] == [-34.603739, -58.38157]
    assert "# about the second print" in (folder / "batch.yaml").read_text()
    save(session, point=None)
    assert "coordinates" not in entry(folder)
    assert "# about the second print" in (folder / "batch.yaml").read_text()
    assert entry(folder)["needs_check"] == ["unclear word", "another doubt"]


@pytest.mark.parametrize("written", ["somewhere", "[200, 0]", "[1.5]", "[.nan, 0]", "[true, 1]"])
def test_malformed_coordinates_are_kept(folder, written):
    text = BATCH.replace("  tone: bw", f"  coordinates: {written}\n  tone: bw")
    (folder / "batch.yaml").write_text(text)
    session = review_local.Session(folder, None, photopipe)
    shown = session.page()["prints"][0]
    assert (shown["point"], shown["pointBad"]) == (None, True)
    save(session, point=None, note="x")  # not a change of the point
    assert f"coordinates: {written}" in (folder / "batch.yaml").read_text()
    save(session, note="")
    save(session, point=[1, 2])
    assert entry(folder)["coordinates"] == [1.0, 2.0]
    save(session, point=None)  # undo: what was written comes back
    assert (folder / "batch.yaml").read_text() == text


@pytest.mark.parametrize("point", [
    [91, 0], [0, 181], [float("nan"), 0], [float("inf"), 0], [10**400, 0], [1], [1, 2, 3],
    ["1", "2"], [True, 1], "1,2", [], {},
])
def test_bad_coordinates_write_nothing(folder, session, point):
    with pytest.raises(review_local.Rejected):
        save(session, point=point)
    assert (folder / "batch.yaml").read_text() == BATCH


@pytest.mark.parametrize("fields", [
    {"rot": 45}, {"rot": True}, {"reviewed": "yes"}, {"place": 3}, {"people": ["nobody"]},
    {"date": {"q": "exacta", "y": "1950", "m": "2", "d": "30", "dec": False}},
    {"faces": [{"x": 200, "y": 1, "w": 5, "h": 5, "who": ""}]},
    {"doubts": []}, {"id": "0009"}, {"place": "ok", "unknown": 1}, {},
])
def test_bad_input_writes_nothing(folder, session, fields):
    with pytest.raises(review_local.Rejected):
        session.save_print(session.page()["version"], "0001", fields)
    assert (folder / "batch.yaml").read_text() == BATCH


def test_faces_convert_between_centre_percent_and_top_left_fractions(folder, session):
    face = {"x": 30.0, "y": 40.0, "w": 20.0, "h": 40.0, "who": "ana-test"}
    save(session, faces=[face])
    assert entry(folder)["faces"] == [
        {"person": "ana-test", "x": 0.2, "y": 0.2, "w": 0.2, "h": 0.4}]
    assert session.page()["prints"][0]["faces"] == [face]
    # a quarter turn, as the page does it
    turned = {"x": 100 - face["y"], "y": face["x"], "w": face["h"], "h": face["w"], "who": ""}
    save(session, rot=90, faces=[turned])
    assert entry(folder)["faces"] == [{"x": 0.4, "y": 0.2, "w": 0.4, "h": 0.2}]
    assert session.page()["prints"][0]["faces"] == [turned]
    save(session, faces=[{"x": 1, "y": 99, "w": 9, "h": 9, "who": ""}])
    f = entry(folder)["faces"][0]
    assert f["x"] == 0 and f["y"] + f["h"] <= 1


def test_new_person(folder, session):
    people = folder.parent / "people.yaml"
    version = session.page()["peopleVersion"]
    session.add_person(version, {"id": "bo-test", "name": "Bo Test", "aliases": ["Bobo"]})
    assert "bo-test" in people.read_text() and "relation: aunt" in people.read_text()
    assert list(folder.parent.glob("people.yaml.*.bak"))
    save(session, people=["bo-test"])
    with pytest.raises(review_local.Conflict):
        session.add_person(version, {"id": "cy-test", "name": "Cy Test", "aliases": []})


@pytest.fixture
def server(session):
    server = review_local.make_server(session)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def request(server, method, path, body=None, **headers):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    conn.request(method, path, body, headers)
    answer = conn.getresponse()
    return answer.status, answer.read()


def test_only_the_tiles_come_from_the_internet(server):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    conn.request("GET", "/")
    headers = conn.getresponse().headers
    policy = headers["Content-Security-Policy"]
    assert "img-src 'self' data: https://tile.openstreetmap.org;" in policy
    assert policy.count("https:") == 1
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"


def test_server_refuses_wrong_host_and_token(folder, server, session):
    assert request(server, "GET", "/")[0] == 200
    assert request(server, "GET", "/img/t/0001.jpg")[0] == 200
    assert request(server, "GET", "/img/c/0001.jpg")[0] == 200
    assert request(server, "GET", "/img/b/0002.jpg")[0] == 404
    assert request(server, "GET", "/js/../../photopipe.py")[0] == 404
    assert request(server, "GET", "/vendor/leaflet/leaflet.js")[0] == 200
    assert request(server, "GET", "/vendor/leaflet/leaflet.css")[0] == 200
    assert request(server, "GET", "/vendor/leaflet/../../index.html")[0] == 404
    assert request(server, "GET", "/", Host="evil.example")[0] == 403
    body = json.dumps({"version": session.page()["version"], "id": "0001",
                       "fields": {"place": "Somewhere"}})
    good = {"Content-Type": "application/json", "X-Token": server.token}
    for bad in ({"X-Token": "no"}, {"Content-Type": "text/plain"}, {"Host": "evil.example"}):
        assert request(server, "POST", "/api/print", body, **{**good, **bad})[0] == 403
    assert (folder / "batch.yaml").read_text() == BATCH
    assert request(server, "POST", "/api/print", body, **good)[0] == 200
    assert request(server, "POST", "/api/print", body, **good)[0] == 409


OBELISK = {"display_name": "Obelisco, Buenos Aires", "lat": "-34.6037389", "lon": "-58.3815704",
           "boundingbox": ["-34.604", "-34.603", "-58.382", "-58.381"]}


@pytest.fixture
def network(monkeypatch):
    """A fake Nominatim and a clock that only moves when somebody sleeps."""
    sent, now = [], [100.0]

    def answer(request, timeout):
        sent.append((request, timeout, now[0]))
        return io.BytesIO(json.dumps([OBELISK, {"display_name": "no point"}]).encode())

    monkeypatch.setattr(review_local, "urlopen", answer)
    monkeypatch.setattr(review_local.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(review_local.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    return sent


def search(server, body, key=None):
    return request(server, "POST", "/api/search", json.dumps(body),
                   **{"Content-Type": "application/json", "X-Token": key or server.token})


def test_search_sends_the_query_only(server, network):
    status, answer = search(server, {"q": " Obelisco, Buenos Aires "})
    assert status == 200
    assert json.loads(answer)["results"] == [{
        "name": "Obelisco, Buenos Aires", "point": [-34.603739, -58.38157],
        "box": [[-34.604, -58.382], [-34.603, -58.381]]}]
    (sent, timeout, _), = network
    assert sent.full_url == ("https://nominatim.openstreetmap.org/search"
                             "?q=Obelisco%2C+Buenos+Aires&format=jsonv2&limit=5")
    assert sent.header_items() == [("User-agent", "local-photo-review/1.0")]
    assert timeout and sent.data is None


def test_search_is_cached_and_throttled(server, network):
    for query in ("Obelisco", "Obelisco", "Torre Eiffel", "Colosseum"):
        assert search(server, {"q": query})[0] == 200
    assert [when for *_, when in network] == [100.0, 101.0, 102.0]


def test_search_refused_and_bad_queries_send_nothing(server, network):
    assert search(server, {"q": "Obelisco"}, key="no")[0] == 403
    for body in ({}, {"q": ""}, {"q": "  "}, {"q": 3}, {"q": "x" * 201}):
        assert search(server, body)[0] == 400
    assert not network


@pytest.mark.parametrize("failure", [
    urllib.error.URLError("offline"), TimeoutError(), b"<html>", b"{}",
])
def test_search_offline_or_broken(server, monkeypatch, failure):
    def answer(request, timeout):
        if isinstance(failure, bytes):
            return io.BytesIO(failure)
        raise failure

    monkeypatch.setattr(review_local, "urlopen", answer)
    assert search(server, {"q": "Obelisco"})[0] == 502
