"""The approved review page, served on this computer, saving into batch.yaml.

Never imports photopipe: the caller passes that module in for its helpers.
Scans are only read. The page speaks its own field names and units; the conversion
to batch.yaml happens here.
"""
import hashlib
import http.client
import json
import math
import os
import re
import secrets
import shutil
import stat
import tempfile
import threading
import time
import webbrowser
from datetime import date as Date
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PIL import Image
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import DoubleQuotedScalarString, LiteralScalarString

PAGE_DIR = Path(__file__).resolve().parent / "review" / "local"
PAGE_TYPES = {"css": "text/css", "js": "text/javascript"}
SIZES = {"f": ("front", 1400), "b": ("back", 1400), "c": ("back", 1400), "t": ("front", 720)}
MAX_BODY = 1_000_000
MAX_TEXT = 10_000
ROTATIONS = (0, 90, 180, 270)
# https://operations.osmfoundation.org/policies/nominatim/: at most one request per
# second, a User-Agent of our own, cached results, no search while typing
NOMINATIM = "https://nominatim.openstreetmap.org/search"
AGENT = "local-photo-review/1.0"
TILE_HOST = "https://tile.openstreetmap.org"  # the page asks for tiles, not this server
TEXT_KEYS = {"place": "place", "event": "event", "note": "note", "origin": "origin",
             "text": "back_text"}
FLAG_KEYS = {"reviewed": "reviewed", "keepBack": "keep_back", "album": "archive_only"}


class Rejected(Exception):
    """Bad input: nothing was written."""


class Conflict(Exception):
    """The file on disk is not the one the page loaded: nothing was written."""


class Unreachable(Exception):
    """The place search did not answer."""


def need(condition, message):
    if not condition:
        raise Rejected(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def round_trip():
    yaml = YAML()
    yaml.preserve_quotes = True
    return yaml


def write_atomic(yaml, data, path):
    """Replace `path` with `data`. The file is the old one or the new one, never a part."""
    path = path.resolve()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with open(fd, "w", encoding="utf-8") as fh:
            yaml.dump(data, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, stat.S_IMODE(path.stat().st_mode))
        written = YAML(typ="safe").load(Path(tmp).read_bytes())
        if not isinstance(written, dict) or written.keys() != data.keys():
            raise OSError(f"the new {path.name} does not read back")
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


# ---------------------------------------------------------------- batch.yaml <-> page

def point_of(value):
    """[latitude, longitude] rounded to 6 decimals, or None if this is not a point."""
    if not isinstance(value, list) or len(value) != 2 or any(isinstance(v, bool) for v in value):
        return None
    try:
        lat, lon = (float(v) for v in value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):  # also false for nan
        return None
    return [round(lat, 6), round(lon, 6)]


def date_view(entry):
    text = str(entry.get("date") or "").strip()
    approx = str(entry.get("date_bound") or "") == "circa"
    if text.lower().startswith("circa "):
        approx, text = True, text[6:].strip()
    view = {"q": "aprox" if approx else "exacta", "y": "", "m": "", "d": "", "dec": False}
    if m := re.fullmatch(r"(\d{4})s", text):
        view.update(y=m[1], dec=True)
    elif m := re.fullmatch(r"(\d{4})(?:-(\d\d)(?:-(\d\d))?)?", text):
        view.update(y=m[1], m=str(int(m[2])) if m[2] else "", d=str(int(m[3])) if m[3] else "")
    elif text:
        view["raw"] = text  # a form this page cannot edit: shown as written
    return view


def date_text(value):
    """(date as batch.yaml writes it, precision) from the page's parts."""
    need(isinstance(value, dict) and value.get("q") in ("exacta", "aprox")
         and isinstance(value.get("dec"), bool)
         and all(isinstance(value.get(k), str) for k in "ymd"), "date: wrong shape")
    y, m, d = value["y"], value["m"], value["d"]
    if not y:
        need(not m and not d, "date: a month or day needs a year")
        return "", ""
    need(re.fullmatch(r"\d{4}", y) and 1800 <= int(y) <= Date.today().year, "date: bad year")
    if value["dec"]:
        need(not m and not d, "date: a decade has no month or day")
        return f"{int(y) // 10 * 10}s", "decade"
    if not m:
        need(not d, "date: a day needs a month")
        return y, "year"
    need(re.fullmatch(r"\d{1,2}", m) and re.fullmatch(r"\d{0,2}", d), "date: bad month or day")
    try:
        Date(int(y), int(m), int(d or 1))
    except ValueError as err:
        raise Rejected("date: no such day") from err
    return (f"{y}-{int(m):02}-{int(d):02}", "day") if d else (f"{y}-{int(m):02}", "month")


def face_view(face):
    """Fractions with x, y = top left -> percent with x, y = centre, as the page draws."""
    x, y, w, h = (float(face[k]) for k in "xywh")
    return {"x": round((x + w / 2) * 100, 3), "y": round((y + h / 2) * 100, 3),
            "w": round(w * 100, 3), "h": round(h * 100, 3), "who": str(face.get("person") or "")}


def span(centre, size):
    """(start, length) as fractions, kept inside the photo."""
    lo = round(max(0.0, (centre - size / 2) / 100), 4)
    hi = round(min(1.0, (centre + size / 2) / 100), 4)
    length = round(hi - lo, 4)
    return lo, length if lo + length <= 1 else round(length - 0.0001, 4)


def face_entry(face):
    out = CommentedMap()
    if face["who"]:
        out["person"] = face["who"]
    (out["x"], out["w"]), (out["y"], out["h"]) = span(face["x"], face["w"]), \
        span(face["y"], face["h"])
    out.fa.set_flow_style()
    return out


def file_faces(entry):
    return [f for f in entry.get("faces") or []
            if isinstance(f, dict) and all(isinstance(f.get(k), int | float) for k in "xywh")]


def doubt_view(entry):
    return [{"f": "general", "t": str(t), "state": state}
            for key, state in (("needs_check", ""), ("resolved_checks", "ok"))
            for t in entry.get(key) or []]


def print_view(entry, batch, tool):
    return {
        "date": date_view(entry),
        "place": str(entry.get("place") or ""),
        "point": point_of(entry.get("coordinates")),
        # written by hand and not readable as a point: kept in the file, the page is told
        "pointBad": bool(entry.get("coordinates"))
        and point_of(entry.get("coordinates")) is None,
        "event": str(entry.get("event") or ""),
        "people": [str(p) for p in entry.get("people") or []],
        "text": str(entry.get("back_text") or "").rstrip("\n"),
        "note": str(entry.get("note") or ""),
        "origin": str(entry.get("origin") or batch.get("origin") or ""),
        "rot": tool.entry_rotation(entry),
        "brot": tool.entry_rotation({"rotation": entry.get("back_rotation")}),
        "faces": [face_view(f) for f in file_faces(entry)],
        "reviewed": entry.get("reviewed") is True,
        "keepBack": entry.get("keep_back") is True,
        "album": entry.get("archive_only") is not True,
        "doubts": doubt_view(entry),
    }


def check_value(key, value, view, known):
    """The value in the form print_view gives it, or Rejected."""
    if key == "date":
        date_text(value)
    elif key in TEXT_KEYS:
        need(isinstance(value, str) and len(value) <= MAX_TEXT, f"{key}: must be text")
        return value.rstrip("\n") if key == "text" else value
    elif key in FLAG_KEYS:
        need(isinstance(value, bool), f"{key}: must be true or false")
    elif key in ("rot", "brot"):
        need(type(value) is int and value in ROTATIONS, f"{key}: must be 0, 90, 180 or 270")
    elif key == "point":
        if value is None:
            return None
        need(isinstance(value, list) and all(type(v) in (int, float) for v in value)
             and point_of(value) is not None, "point: must be [latitude, longitude]")
        return point_of(value)
    elif key == "people":
        need(isinstance(value, list) and all(isinstance(p, str) and p in known for p in value)
             and len(set(value)) == len(value), "people: unknown or repeated person")
    elif key == "faces":
        need(isinstance(value, list) and len(value) <= 100, "faces: must be a list")
        for face in value:
            need(isinstance(face, dict) and set(face) == set("xywh") | {"who"}
                 and all(type(face[k]) in (int, float) and math.isfinite(face[k])
                         and 0 <= face[k] <= 100 for k in "xywh")
                 and face["w"] > 0 and face["h"] > 0, "faces: bad box")
            need(face["who"] == "" or face["who"] in known, "faces: unknown person")
    elif key == "doubts":
        need(isinstance(value, list) and all(
            isinstance(d, dict) and isinstance(d.get("t"), str)
            and d.get("state") in ("", "ok", "fix") for d in value), "doubts: wrong shape")
        need(sorted(d["t"] for d in value) == sorted(d["t"] for d in view["doubts"]),
             "doubts: they cannot be added or removed here")
    else:
        raise Rejected(f"unknown field {key!r}")
    return value


# ---------------------------------------------------------------- editing the entry

def put(entry, key, value, added):
    """Set one field. `added` remembers new keys, so going back to empty removes them."""
    if key in entry:
        if (id(entry), key) in added and value in ("", False, 0, []):
            del entry[key]
            added.discard((id(entry), key))
            return
        if isinstance(entry[key], DoubleQuotedScalarString) and "\n" not in str(value) \
                and isinstance(value, str):
            value = DoubleQuotedScalarString(value)
        entry[key] = value
    elif value not in ("", False, []):
        # before the last key: what follows an entry (blank line, comment) hangs from it
        entry.insert(max(1, len(entry) - 1), key, value)
        added.add((id(entry), key))


def put_list(entry, key, items, tool, added):
    old = entry.get(key)
    if not isinstance(old, CommentedSeq) or ((id(entry), key) in added and not items):
        put(entry, key, tool.flow_list(items) if key == "people" else CommentedSeq(items), added)
        return
    if old.fa.flow_style() and old:
        old[:] = items
        return
    # keep whatever follows the list
    tail = old.ca.items.pop(len(old) - 1, None) if old else None
    if not old and key in entry.ca.items and entry.ca.items[key][2]:
        tail = [entry.ca.items.pop(key)[2], None, None, None]
    old.ca.items.clear()
    del old[:]
    old.extend(items)
    if items:
        old.fa.set_block_style()
    else:
        old.fa.set_flow_style()
    if tail and items:
        old.ca.items[len(items) - 1] = tail
    elif tail:
        entry.ca.items[key] = [None, None, tail[0], None]


def drop_key(entry, key):
    """Delete a key and keep the comment or blank line that followed it."""
    keys, value = list(entry), entry[key]
    tail = entry.ca.items.pop(key, [None] * 3)[2]
    if isinstance(value, CommentedSeq) and value.ca.items.get(len(value) - 1):
        tail = value.ca.items[len(value) - 1][0]
    del entry[key]
    if tail and (i := keys.index(key)):
        entry.ca.items.setdefault(keys[i - 1], [None] * 4)[2] = tail


def put_point(entry, point, tool, unread):
    """Set or clear `coordinates`. `unread` keeps a malformed value so that undo restores it."""
    old = entry.get("coordinates")
    if point is None:
        if id(entry) in unread:
            entry["coordinates"] = unread.pop(id(entry))
        elif "coordinates" in entry:
            drop_key(entry, "coordinates")
    elif point_of(old):
        old[0], old[1] = point  # item by item: the style and the comments stay
    elif "coordinates" in entry:
        if old:
            unread[id(entry)] = old
        entry["coordinates"] = tool.flow_list(point)
    else:
        entry.insert(max(1, len(entry) - 1), "coordinates", tool.flow_list(point))


def apply_field(entry, key, value, tool, added, unread):
    if key == "point":
        put_point(entry, value, tool, unread)
    elif key == "date":
        text, precision = date_text(value)
        put(entry, "date", DoubleQuotedScalarString(text), added)
        if precision or "date_precision" in entry:
            put(entry, "date_precision", precision, added)
        if text and value["q"] == "aprox":
            put(entry, "date_bound", "circa", added)
        elif "date_bound" in entry:
            put(entry, "date_bound", "exact" if text else "", added)
        put(entry, "date_source", "owner", added)
    elif key == "text":
        put(entry, "back_text", LiteralScalarString(value + "\n") if "\n" in value else value,
            added)
        put(entry, "read_by", "owner", added)
    elif key in TEXT_KEYS:
        put(entry, TEXT_KEYS[key], value, added)
    elif key in FLAG_KEYS:
        put(entry, FLAG_KEYS[key], not value if key == "album" else value, added)
    elif key == "rot":
        put(entry, "rotation", value, added)
        put(entry, "rotation_source", "owner", added)
    elif key == "brot":
        put(entry, "back_rotation", value, added)
    elif key == "people":
        put_list(entry, "people", value, tool, added)
    elif key == "faces":
        old = [(face_view(f), f) for f in file_faces(entry)]
        faces = CommentedSeq(next((f for view, f in old if view == face), None)
                             or face_entry(face) for face in value)
        put(entry, "faces", faces, added)
    elif key == "doubts":
        open_ = [d["t"] for d in value if not d["state"]]
        done = [d["t"] for d in value if d["state"]]
        # the order in the file stays for what did not move
        for name, now in (("needs_check", open_), ("resolved_checks", done)):
            before = [str(t) for t in entry.get(name) or []]
            if sorted(before) != sorted(now):
                put_list(entry, name, now, tool, added)


# ---------------------------------------------------------------- place search

def found_view(item):
    """One Nominatim result, or None. Its text is untrusted: the page shows it as text."""
    try:
        name, point = str(item["display_name"])[:300], point_of([item["lat"], item["lon"]])
    except (TypeError, KeyError):
        return None
    if point is None:
        return None
    box = item.get("boundingbox")  # south, north, west, east
    if isinstance(box, list) and len(box) == 4:
        corners = [point_of([box[0], box[2]]), point_of([box[1], box[3]])]
        box = corners if all(corners) else None
    else:
        box = None
    return {"name": name, "point": point, "box": box}


class PlaceSearch:
    """Sends the words of one query to OpenStreetMap, and nothing else."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cache = {}
        self.last = -math.inf

    def __call__(self, query):
        need(isinstance(query, str) and 0 < len(query.strip()) <= 200, "search: no words")
        query = query.strip()
        with self.lock:
            if query in self.cache:
                return self.cache[query]
            time.sleep(max(0.0, self.last + 1 - time.monotonic()))
            url = f"{NOMINATIM}?{urlencode({'q': query, 'format': 'jsonv2', 'limit': 5})}"
            request = Request(url, headers={"User-Agent": AGENT})  # noqa: S310 - fixed https
            try:
                with urlopen(request, timeout=10) as answer:  # noqa: S310
                    items = json.loads(answer.read(MAX_BODY))
                if not isinstance(items, list):
                    raise ValueError("not a list of places")
            except (OSError, ValueError, http.client.HTTPException) as err:
                raise Unreachable(str(err)) from err
            finally:
                self.last = time.monotonic()
            found = [view for item in items[:5] if (view := found_view(item))]
            if len(self.cache) >= 100:
                del self.cache[next(iter(self.cache))]
            self.cache[query] = found
            return found


# ---------------------------------------------------------------- one run

class Session:
    def __init__(self, folder, people_file, tool):
        self.folder = Path(folder)
        self.path = self.folder / "batch.yaml"
        self.people_file = Path(people_file) if people_file else None
        self.tool = tool
        self.lock = threading.Lock()
        self.search = PlaceSearch()
        self.yaml = round_trip()  # one object: put() tells new keys apart by entry identity
        self.added = set()
        self.unread = {}  # id(entry) -> malformed coordinates replaced in this run
        self.data = self.version = None
        self.backup = None
        self.cache = Path(tempfile.mkdtemp(prefix="photopipe-review-"))
        self.images = threading.Lock()
        self.scans = {}
        for path in sorted(self.folder.iterdir()):
            if m := tool.PAIR_RE.match(path.name):
                self.scans[m[1], m[2].lower()] = path
        _, data = self._read()
        self.known = {str(p) for e in data["prints"] for p in e.get("people") or []}
        self.known |= {str(f.get("person")) for e in data["prints"] for f in file_faces(e)
                       if f.get("person")}
        self.people()

    def close(self):
        shutil.rmtree(self.cache, ignore_errors=True)

    def _read(self):
        """(version, batch). The parsed batch is kept while the file does not change."""
        raw = self.path.read_bytes()
        if digest(raw) != self.version:
            data = self.yaml.load(raw.decode("utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("prints"), list):
                raise Rejected(f"{self.path} has no list of prints")
            self.data, self.version = data, digest(raw)
            self.added, self.unread = set(), {}
        return self.version, self.data

    def people(self):
        """(version, yaml, data) of the people list; version "" when there is none."""
        if not self.people_file:
            return "", None, {"people": []}
        raw = self.people_file.read_bytes()
        yaml, data, problems = self.tool.load_people(self.people_file)
        need(not problems, "; ".join(problems))
        bad = [p["id"] for p in data["people"] if not isinstance(p.get("relation", ""), str)]
        need(not bad, f"people list: relation must be text ({', '.join(bad)})")
        return digest(raw), yaml, data

    def _used(self):
        """Places, events and origins already written in this batch and its neighbours."""
        used = {"place": set(), "event": set(), "origin": set()}
        for path in self.folder.resolve().parent.glob("*/batch.yaml"):
            try:
                data = YAML(typ="safe").load(path.read_bytes())
                for entry in [data, *data["prints"]]:
                    for key, values in used.items():
                        if value := str(entry.get(key) or "").strip():
                            values.add(value)
            except Exception as err:  # a broken neighbour only loses its suggestions
                print(f"No suggestions from {path}: {err}")
        return {key: sorted(values) for key, values in used.items()}

    def _size(self, pid, side):
        if path := self.scans.get((pid, side)):
            with Image.open(path) as im:
                return list(im.size)
        return None

    def page(self):
        with self.lock:
            version, data = self._read()
            people_version, _, people = self.people()
            prints = []
            for entry in data["prints"]:
                pid = str(entry["id"])
                back = self._size(pid, "back")
                prints.append({"id": pid, "f": self._size(pid, "front") or [3, 2],
                               "b": back or [3, 2], "hasBack": bool(back),
                               **print_view(entry, data, self.tool)})
            return {
                "batch": str(data.get("batch") or self.folder.name),
                "origin": str(data.get("origin") or ""), "event": str(data.get("event") or ""),
                "prints": prints,
                "people": [{"id": p["id"], "name": str(p["name"]),
                            "al": [str(a) for a in p.get("aliases") or []],
                            "relation": str(p.get("relation") or "")}
                           for p in people["people"]],
                "used": self._used(), "version": version, "peopleVersion": people_version,
            }

    def _back_up(self):
        if self.backup:
            return
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        raw, n = self.path.read_bytes(), 1
        target = self.path.with_name(f"{self.path.name}.{stamp}.bak")
        while target.exists():
            n += 1
            target = self.path.with_name(f"{self.path.name}.{stamp}-{n}.bak")
        with target.open("xb") as fh:
            fh.write(raw)
        shutil.copystat(self.path, target)
        self.backup = target

    def save_print(self, version, pid, fields):
        """Write the fields that differ from the file. Returns the new version."""
        with self.lock:
            current, data = self._read()
            if version != current:
                raise Conflict(f"{self.path.name} changed on disk")
            entry = next((e for e in data["prints"] if str(e["id"]) == pid), None)
            need(entry is not None, "no such print")
            need(isinstance(fields, dict) and fields, "nothing to save")
            view = print_view(entry, data, self.tool)
            known = self.known | {p["id"] for p in self.people()[2]["people"]}
            changed = {}
            for key, value in fields.items():
                value = check_value(key, value, view, known)
                if key == "date":
                    same = (date_text(value)[0], value["q"]) == \
                        (date_text(view["date"])[0], view["date"]["q"])
                else:
                    same = value == view[key]
                if not same:
                    changed[key] = value
            if not changed:
                return current
            try:
                for key, value in changed.items():
                    apply_field(entry, key, value, self.tool, self.added, self.unread)
                self._back_up()
                write_atomic(self.yaml, data, self.path)
            except BaseException:
                self.version = None  # read the file again: memory may hold half a change
                raise
            self.version = digest(self.path.read_bytes())
            return self.version

    def add_person(self, version, person):
        with self.lock:
            current, yaml, data = self.people()
            need(self.people_file, self.tool.NO_PEOPLE_LIST)
            need(isinstance(person, dict) and set(person) <= {"id", "name", "aliases"},
                 "person: wrong shape")
            need(not self.tool.check_person(person, "person"), "person: bad id, name or aliases")
            same = next((p for p in data["people"] if p["id"] == person["id"]), None)
            if same and str(same["name"]) == person["name"].strip():
                return current  # a retry: already there
            if version != current:
                raise Conflict(f"{self.people_file.name} changed on disk")
            need(not same, "person: id is taken")
            self.tool.append_people(self.people_file, yaml, data, [person], write_atomic)
            return digest(self.people_file.read_bytes())

    def image(self, kind, pid):
        """A small copy of a scan, made once. The page turns it itself."""
        side, long_side = SIZES[kind]
        scan = self.scans.get((pid, side))
        if not scan:
            return None
        target = self.cache / f"{kind}-{pid}-{scan.stat().st_mtime_ns}.jpg"
        with self.images:
            if not target.exists():
                small = self.tool.load_small(scan, long_side)
                if kind == "c":
                    small = self.tool.flatten_paper(small)
                small.save(target, quality=85)
        return target


# ---------------------------------------------------------------- server

def make_server(session, port=0):
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, body, kind="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            # from the internet only the map tiles, and no other page may frame this one
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                             f"img-src 'self' data: {TILE_HOST}; frame-ancestors 'none'")
            # the tile policy asks for a Referer: only this address goes, never a path
            self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.end_headers()
            self.wfile.write(body)

        def our_host(self):
            port = self.server.server_port
            return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

        def do_GET(self):
            if not self.our_host():
                return self.send(403, {"error": "wrong host"})
            try:
                if self.path == "/":
                    data = json.dumps({**session.page(), "token": token}).replace("<", "\\u003c")
                    page = (PAGE_DIR / "index.html").read_text(encoding="utf-8")
                    return self.send(200, page.replace("__DATA__", data).encode(),
                                     "text/html; charset=utf-8")
                if (m := re.fullmatch(r"/img/([fbct])/(\d+)\.jpg", self.path)) \
                        and (path := session.image(m[1], m[2])):
                    return self.send(200, path.read_bytes(), "image/jpeg")
                if (m := re.fullmatch(r"/(css|js)/([a-z]+\.\1)", self.path)) \
                        and (PAGE_DIR / m[1] / m[2]).is_file():
                    return self.send(200, (PAGE_DIR / m[1] / m[2]).read_bytes(),
                                     f"{PAGE_TYPES[m[1]]}; charset=utf-8")
                if m := re.fullmatch(r"/vendor/leaflet/leaflet\.(css|js)", self.path):
                    return self.send(200, (PAGE_DIR / self.path[1:]).read_bytes(),
                                     f"{PAGE_TYPES[m[1]]}; charset=utf-8")
                return self.send(404, {"error": "not found"})
            except Exception as err:
                print(f"{self.path}: {err}")
                return self.send(500, {"error": str(err)})

        def do_POST(self):
            given = (self.headers.get("X-Token") or "").encode()
            if not (self.our_host() and secrets.compare_digest(given, token.encode())
                    and self.headers.get("Content-Type") == "application/json"):
                return self.send(403, {"error": "refused"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                need(0 < length <= MAX_BODY, "bad size")
                try:
                    body = json.loads(self.rfile.read(length))
                except ValueError as err:
                    raise Rejected("not JSON") from err
                need(isinstance(body, dict), "not an object")
                if self.path == "/api/search":
                    return self.send(200, {"results": session.search(body.get("q"))})
                if self.path == "/api/print":
                    version = session.save_print(body.get("version"), body.get("id"),
                                                 body.get("fields"))
                elif self.path == "/api/person":
                    version = session.add_person(body.get("version"), body.get("person"))
                else:
                    return self.send(404, {"error": "not found"})
                return self.send(200, {"version": version})
            except Unreachable as err:
                print(f"{self.path}: {err}")  # never the query
                return self.send(502, {"error": str(err)})
            except Conflict as err:
                return self.send(409, {"error": str(err)})
            except Rejected as err:
                return self.send(400, {"error": str(err)})
            except Exception as err:
                print(f"{self.path}: {err}")
                return self.send(500, {"error": str(err)})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.token = token
    return server


# Always the same, because the browser keeps language and sizes per address.
PORT = 8765


def serve(session, port=None, open_browser=True):
    try:
        server = make_server(session, PORT if port is None else port)
    except OSError:
        if port is not None:
            raise
        server = make_server(session)  # the usual port is busy: any free one
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Review page: {url}\nEvery change is saved into {session.path}. Ctrl+C stops.",
          flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
        session.close()
