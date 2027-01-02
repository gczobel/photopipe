"""Turn one reviewed print into its finished photo: upright JPEG, facts inside, filed.

Pure helpers plus `write_finished`. It never imports photopipe: the caller passes data in.
"""
import hashlib
import json
import os
import re
import shutil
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
ARCHIVE_ONLY = "solo archivo"  # the tag that keeps a photo out of every album
BACK_TAG = "dorso"
BACK_SUFFIX = "-dorso"
# What a back shares with its photo, besides its own description, tags and time
SHARED_TAGS = ("XMP-iptcExt:Event", "XMP-photoshop:Source", "IPTC:Source",
               "XMP-iptcExt:LocationShown", "XMP-photoshop:DateCreated", "EXIF:GPSLatitude",
               "EXIF:GPSLongitude", "EXIF:GPSLatitudeRef", "EXIF:GPSLongitudeRef")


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


def date_doubt(date, bound):
    if not date:
        return "sin fecha"
    return "fecha aproximada" if len(date) < 10 or bound in BOUND_WORDS else ""


def tag_list(*words):
    """Keywords, without empty or repeated ones. A "/" would split a tag in two levels."""
    return list(dict.fromkeys(re.sub(r"\s*/\s*", " - ", w).strip() for w in words if w))


def describe(tags, description, keywords):
    """`tags` plus the description and keywords, each in every place that is read."""
    return {**tags, "EXIF:ImageDescription": description, "XMP-dc:Description": description,
            "IPTC:Caption-Abstract": description, "XMP-dc:Subject": keywords,
            "XMP-digiKam:TagsList": keywords, "IPTC:Keywords": keywords}


def plan(entry, batch, names, size, relations=None):
    """(folder, exiftool tags, problems) for one print. `names`: person id -> full name,
    `relations`: person id -> who they are to the family (only the description says it).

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
    ids = list(dict.fromkeys(
        [*(entry.get("people") or []), *(f.get("person") for f in faces)]))
    people = list(dict.fromkeys(name_of(p) for p in ids))
    told = [names.get(p, "") + (f" ({r})" if (r := text((relations or {}).get(p))) else "")
            for p in ids]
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
    lines = [("Evento", event), ("Personas", ", ".join(dict.fromkeys(told))), ("Lugar", place),
             ("Fecha", date_words(date, bound)), ("Dorso", text(entry.get("back_text"))),
             ("Nota", text(entry.get("note"))), ("Origen", origin)]
    description = "\n".join(f"{label}: {value}" for label, value in lines if value)
    keywords = tag_list(*people, place, event, origin, date_doubt(date, bound),
                        ARCHIVE_ONLY if entry.get("archive_only") is True else "")

    tags = describe({
        "XMP-iptcExt:PersonInImage": people, "XMP-iptcExt:Event": event,
        "XMP-photoshop:Source": origin, "IPTC:Source": origin,
        "XMP-iptcExt:LocationShown": [{"LocationName": place}] if place else ""},
        description, keywords)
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


def plan_back(card_id, entry, front_tags):
    """exiftool tags of the back of a print, from the tags `plan` made for its photo."""
    description = "\n".join(filter(None, [f"Dorso de la foto {card_id}",
                                          text(entry.get("back_text"))]))
    keywords = tag_list(front_tags.get("XMP-iptcExt:Event"),
                        front_tags.get("XMP-photoshop:Source"),
                        date_doubt(text(entry.get("date")), text(entry.get("date_bound"))),
                        BACK_TAG, ARCHIVE_ONLY if entry.get("archive_only") is True else "")
    tags = {k: v for k, v in front_tags.items() if k in SHARED_TAGS}
    if when := front_tags.get("EXIF:DateTimeOriginal"):
        tags["EXIF:DateTimeOriginal"] = when[:-2] + "01"  # sorts right after its photo
    return describe(tags, description, keywords)


def write_finished(source, degrees, tags, target):
    """Write the upright JPEG with its tags. The target appears complete or not at all.

    A target that already has exactly these bytes is not touched.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".photopipe-") as tmp:
        photo, facts = Path(tmp) / target.name, Path(tmp) / "tags.json"
        with Image.open(source) as im:
            keep = {k: im.info[k] for k in ("dpi", "icc_profile") if im.info.get(k)}
            im.convert("RGB").rotate(-degrees, expand=True).save(
                photo, quality=QUALITY, subsampling=0, **keep)
        facts.write_text(json.dumps([{"SourceFile": "*", **tags}], ensure_ascii=False))
        subprocess.run(  # noqa: S603 - fixed program, no shell
            ["exiftool", "-q", "-m", "-struct", "-overwrite_original",  # noqa: S607
             "-charset", "iptc=UTF8", "-IPTC:CodedCharacterSet=UTF8", f"-json={facts}",
             str(photo)], check=True)
        if not (target.is_file() and sha256(target) == sha256(photo)):
            os.replace(photo, target)


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def copy_conflicts(source, target):
    """True when `target` exists with other bytes than `source`."""
    return os.path.lexists(target) and not (target.is_file() and sha256(target) == sha256(source))


def copy_verified(source, target, keep_old=""):
    """Copy byte for byte, with the file times. An identical target is left alone.

    A different target is never overwritten: it raises, or with `keep_old` (a timestamp)
    it is first renamed to `<name>.<keep_old>.bak`.
    """
    differs = copy_conflicts(source, target)
    if not differs and target.exists():
        return
    if differs and not keep_old:
        raise FileExistsError(f"{target} exists with different contents")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".photopipe-") as tmp:
        copy = Path(tmp) / target.name
        shutil.copyfile(source, copy)
        times = os.stat(source)
        os.utime(copy, ns=(times.st_atime_ns, times.st_mtime_ns))
        if sha256(copy) != sha256(source):
            raise OSError(f"{target}: the copy does not match the original")
        if differs:
            backup, n = target.with_name(f"{target.name}.{keep_old}.bak"), 1
            while os.path.lexists(backup):
                backup, n = target.with_name(f"{target.name}.{keep_old}-{n}.bak"), n + 1
            os.replace(target, backup)
        os.replace(copy, target)
