"""Albums and faces in Immich for finished photos, through its API.

The facts come from the photo itself. Nothing is ever deleted, and running it again
changes nothing. Face import in Immich stays off: this names the face Immich detected.
"""
import json
import subprocess
import urllib.error
import urllib.parse
import urllib.request

from archive import ARCHIVE_ONLY

MIN_OVERLAP = 0.30  # hand-drawn boxes overlapped the detected face by 0.33 to 0.63


def connect(url, key):
    """A function (method, path, body) -> parsed answer."""
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"not a web address: {url!r}")

    def call(method, path, body=None):
        request = urllib.request.Request(  # noqa: S310 - scheme checked above
            url.rstrip("/") + "/api" + path, method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"x-api-key": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310
                return json.loads(answer.read() or "null")
        except urllib.error.HTTPError as err:
            detail = err.read().decode(errors="replace")[:300]
            raise RuntimeError(f"{method} {path}: {err.code} {detail}") from err
    return call


def read_facts(photo):
    """(origin, face regions, archive only) written in a finished photo."""
    out = subprocess.run(  # noqa: S603 - fixed program, no shell
        ["exiftool", "-j", "-struct", "-XMP-photoshop:Source",  # noqa: S607
         "-XMP-mwg-rs:RegionInfo", "-XMP-digiKam:TagsList", str(photo)],
        check=True, capture_output=True, text=True)
    tags = json.loads(out.stdout)[0]
    keywords = tags.get("TagsList") or []
    return (str(tags.get("Source", "")), (tags.get("RegionInfo") or {}).get("RegionList", []),
            ARCHIVE_ONLY in (keywords if isinstance(keywords, list) else [keywords]))


def album_names(relative, origin):
    """year/event/photo.jpg -> its event album, plus one for the origin."""
    parts = relative.parts
    return ([f"{parts[0]} · {parts[1]}"] if len(parts) == 3 else []) + (
        [f"Origen · {origin}"] if origin else [])


def all_people(call):
    """Name -> list of ids, over every page."""
    people, page = {}, 1
    while True:
        answer = call("GET", f"/people?withHidden=true&size=1000&page={page}")
        for person in answer["people"]:
            people.setdefault(person["name"], []).append(person["id"])
        if not answer.get("hasNextPage"):
            return people
        page += 1


def overlap(area, face):
    """Intersection over union of a marked area and a detected face."""
    w, h = face["imageWidth"], face["imageHeight"]
    ax1, ax2 = (area["X"] - area["W"] / 2) * w, (area["X"] + area["W"] / 2) * w
    ay1, ay2 = (area["Y"] - area["H"] / 2) * h, (area["Y"] + area["H"] / 2) * h
    fx1, fx2 = face["boundingBoxX1"], face["boundingBoxX2"]
    fy1, fy2 = face["boundingBoxY1"], face["boundingBoxY2"]
    both = max(0, min(ax2, fx2) - max(ax1, fx1)) * max(0, min(ay2, fy2) - max(ay1, fy1))
    union = (ax2 - ax1) * (ay2 - ay1) + (fx2 - fx1) * (fy2 - fy1) - both
    return both / union if union else 0


def sync_photo(call, path, albums, regions, people, apply, archive_only=False):
    """Bring one photo's albums and faces up to date. Returns (report lines, ok).

    An archive-only photo is added to no album, and one it is already in is reported.
    """
    hits = call("POST", "/search/metadata",
                {"filter": {"originalPath": {"eq": path}}})["assets"]["items"]
    if len(hits) != 1:
        return [f"found {len(hits)} times in Immich, expected once (scan the library?)"], False
    asset, lines, ok = hits[0]["id"], [], True
    if archive_only and albums:
        inside = {a["albumName"] for a in call("GET", f"/albums?assetId={asset}")}
        for name in albums:
            if name in inside:
                lines.append(f"album {name!r}: has this {ARCHIVE_ONLY!r} photo, left there")
                ok = False
        albums = []
    for name in albums:
        found = [a for a in call("GET", "/albums?name=" + urllib.parse.quote(name))
                 if a["albumName"] == name]
        if len(found) > 1:
            lines.append(f"album {name!r}: there are {len(found)}, left alone")
            ok = False
            continue
        lines.append(f"album {name!r}: {'add' if found else 'create'}")
        if not apply:
            continue
        if found:
            result = call("PUT", f"/albums/{found[0]['id']}/assets", {"ids": [asset]})[0]
            if not result.get("success") and result.get("error") != "duplicate":
                lines.append(f"album {name!r}: failed, {result.get('error')}")
                ok = False
        else:
            call("POST", "/albums", {"albumName": name, "assetIds": [asset]})
    faces = call("GET", f"/faces?id={asset}") if regions else []
    for region in regions:
        name = region["Name"]
        face = max(faces, key=lambda f, a=region["Area"]: overlap(a, f), default=None)
        current = ((face or {}).get("person") or {}).get("name")
        if face is None or overlap(region["Area"], face) < MIN_OVERLAP:
            lines.append(f"face {name!r}: Immich detected no face there (yet?)")
            ok = False
        elif current == name:
            lines.append(f"face {name!r}: already named")
        elif current or len(people.get(name, [])) > 1:
            why = f"it is named {current!r}" if current else "several people have that name"
            lines.append(f"face {name!r}: {why}, left alone")
            ok = False
        else:
            lines.append(f"face {name!r}: name it{'' if name in people else ' (new person)'}")
            if apply:
                if name not in people:
                    people[name] = [call("POST", "/people", {"name": name})["id"]]
                call("PUT", f"/faces/{people[name][0]}", {"id": face["id"]})
    return lines, ok
