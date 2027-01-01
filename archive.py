"""Turn one reviewed print into its finished photo: upright JPEG, facts inside, filed.

Pure helpers plus `write_finished`. It never imports photopipe: the caller passes data in.
"""
import json
import os
import re
import subprocess
import tempfile
from datetime import date as Date
from pathlib import Path

from PIL import Image

QUALITY = 95
DATE_RE = re.compile(r"^(\d{4}(-\d{2}(-\d{2})?)?|\d{3}0s)$")
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre")
BOUND_WORDS = {"circa": "aproximadamente ", "not-after": "no después de ",
               "not-before": "no antes de "}


def text(value):
    return str(value or "").strip()


def first_day(date):
    """The first possible day: 1968 -> 1968-01-01, 1960s -> 1960-01-01."""
    return "-".join(([*date.rstrip("s").split("-"), "01", "01"])[:3])


def date_words(date, bound=""):
    """The date as the description says it, doubts included."""
    if not date:
        return ""
    before = BOUND_WORDS.get(bound, "")
    if date.endswith("s"):
        return f"{before}década de {date[:-1]}"
    parts = date.split("-")
    if len(parts) == 1:
        return f"{before}{date}, solo el año"
    month = MONTHS[int(parts[1]) - 1]
    if len(parts) == 2:
        return f"{before}{month} de {parts[0]}, sin el día"
    return f"{before}{int(parts[2])} de {month} de {parts[0]}"


def plan(entry, batch, names, size):
    """(folder, exiftool tags, problems) for one print. `names`: person id -> full name.

    `size` is the upright photo in pixels. Faces are fractions of the upright photo:
    {person: id, x: left, y: top, w: width, h: height}.
    """
    problems = []
    if entry.get("rotation") not in (0, 90, 180, 270):
        problems.append("rotation is not set (0, 90, 180 or 270)")
    date, bound = text(entry.get("date")), text(entry.get("date_bound"))
    if date:
        try:
            if not DATE_RE.match(date):
                raise ValueError
            # fromisoformat also rejects month 13 and 30 February
            Date.fromisoformat(first_day(date))
        except ValueError:
            problems.append(f"date {date!r} is not YYYY, YYYY-MM, YYYY-MM-DD or YYY0s")
            date = ""

    def name_of(pid):
        if pid not in names:
            problems.append(f"{pid!r} is not in the people list")
        return names.get(pid, "")

    faces = entry.get("faces") or []
    people = list(dict.fromkeys(
        name_of(p) for p in [*(entry.get("people") or []), *(f.get("person") for f in faces)]))
    regions = []
    for face in faces:
        try:
            x, y, w, h = (float(face[k]) for k in "xywh")
        except (KeyError, TypeError, ValueError):
            problems.append("a face needs numbers x, y, w and h")
            continue
        if not (x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 1 and y + h <= 1):
            problems.append("a face is outside the photo (x, y, w, h are fractions of it)")
        regions.append({"Name": names.get(face.get("person"), ""), "Type": "Face",
                        "Area": {"X": x + w / 2, "Y": y + h / 2, "W": w, "H": h,
                                 "Unit": "normalized"}})

    event, place = text(entry.get("event")), text(entry.get("place"))
    origin = text(entry.get("origin") or batch.get("origin"))
    if event in (".", "..") or "/" in event:
        problems.append(f"event {event!r} cannot name a folder")
    lines = [("Evento", event), ("Personas", ", ".join(people)), ("Lugar", place),
             ("Fecha", date_words(date, bound)), ("Dorso", text(entry.get("back_text"))),
             ("Nota", text(entry.get("note"))), ("Origen", origin)]
    description = "\n".join(f"{label}: {value}" for label, value in lines if value)
    doubt = "sin fecha" if not date else (
        "fecha aproximada" if len(date) < 10 or bound in BOUND_WORDS else "")
    keywords = [k for k in (*people, place, event, origin, doubt) if k]

    tags = {"EXIF:ImageDescription": description, "XMP-dc:Description": description,
            "IPTC:Caption-Abstract": description, "XMP-dc:Subject": keywords,
            "XMP-digiKam:TagsList": keywords, "IPTC:Keywords": keywords,
            "XMP-iptcExt:PersonInImage": people, "XMP-iptcExt:Event": event,
            "XMP-photoshop:Source": origin, "IPTC:Source": origin,
            "XMP-iptcExt:LocationShown": [{"LocationName": place}] if place else ""}
    if date:
        # EXIF has no partial dates, and the photo library sorts by it. XMP says only
        # what is known.
        tags["EXIF:DateTimeOriginal"] = first_day(date).replace("-", ":") + " 00:00:00"
        if not date.endswith("s"):
            tags["XMP-photoshop:DateCreated"] = date.replace("-", ":")
    if regions:
        tags["XMP-mwg-rs:RegionInfo"] = {
            "AppliedToDimensions": {"W": size[0], "H": size[1], "Unit": "pixel"},
            "RegionList": regions}
    if entry.get("coordinates"):
        try:
            lat, lon = (float(v) for v in entry["coordinates"])
            if abs(lat) > 90 or abs(lon) > 180:
                raise ValueError
            tags.update({"EXIF:GPSLatitude": abs(lat), "EXIF:GPSLongitude": abs(lon),
                         "EXIF:GPSLatitudeRef": "N" if lat >= 0 else "S",
                         "EXIF:GPSLongitudeRef": "E" if lon >= 0 else "W"})
        except (TypeError, ValueError):
            problems.append("coordinates must be [latitude, longitude]")
    folder = Path(date[:4] + ("s" if date.endswith("s") else "") if date else "sin-fecha")
    return folder / event, {k: v for k, v in tags.items() if v not in ("", [])}, problems


def write_finished(front, degrees, tags, target):
    """Write the upright JPEG with its tags. The target appears complete or not at all."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".photopipe-") as tmp:
        photo, facts = Path(tmp) / target.name, Path(tmp) / "tags.json"
        with Image.open(front) as im:
            keep = {k: im.info[k] for k in ("dpi", "icc_profile") if im.info.get(k)}
            im.convert("RGB").rotate(-degrees, expand=True).save(
                photo, quality=QUALITY, subsampling=0, **keep)
        facts.write_text(json.dumps([{"SourceFile": "*", **tags}], ensure_ascii=False))
        subprocess.run(  # noqa: S603 - fixed program, no shell
            ["exiftool", "-q", "-m", "-struct", "-overwrite_original",  # noqa: S607
             "-charset", "iptc=UTF8", "-IPTC:CodedCharacterSet=UTF8", f"-json={facts}",
             str(photo)], check=True)
        os.replace(photo, target)
