#!/usr/bin/env python3
"""Family photo pipeline, stage 1 and 2.

  pair      Turn page_0001.jpg ... from a duplex batch into NNNN_front.jpg /
            NNNN_back.jpg pairs and write manifest.csv. Dry run unless --apply.
  classify  Look at every NNNN_back.jpg and decide: blank, marked or review.
  scan      Scan a loaded feeder (duplex, 600 dpi) into a new batch folder as
            page_NNNN.jpg. Dry run unless --apply. Device: --device or the
            PHOTOPIPE_SCANNER environment variable.
  review    Write small, contrast-boosted copies of every back (cropped to the
            writing) and contact sheets into <folder>/working/review/.
  cards     Read batch.yaml and write working/cards/: small front and back images
            (turned by each print's `rotation`)
            and cards.json, the data for the interactive review page, and
            publish-plan.json, the uploads and documents to publish it.
            The private people list: --people, or the people.yaml above the batch folder.
  review-local  Serve the review page on this computer. Every change is saved into
            batch.yaml (a timestamped backup first) and new people into the list.
  apply-review  Apply the owner's edits (a JSON file from the review page) to
            batch.yaml, and any new people to the people list. Checks everything
            first, keeps batch.yaml.bak and a dated people.yaml.<date>.bak.
  people    match / add / alias: look up a written name in the private people list, add a
            new person, or record another spelling of a listed one. Keeps comments and a .bak.
  rotate    Guess how far each front must turn to stand upright and record it as
            `rotation` in batch.yaml, marked as a guess. Dry run unless --apply.
  archive   Write the finished photo of one print: upright JPEG with its facts inside,
            in <to>/<year>/<event>/. Dry run unless --apply. Needs exiftool.
  immich    Put finished photos in their Immich albums and name their marked faces.
            Dry run unless --apply. Server: --url or PHOTOPIPE_IMMICH_URL.
  color-trial  Three color variants of one print in a single image, from a recipe
            (parameters in JSON). --around makes the next round around a pick.
  color-apply  Apply a chosen recipe to fronts: corrected copies in working/color/ and
            contact sheets. `cards` then shows the corrected front.
  tone      Black-and-white fronts: analyse a small copy of each NNNN_front.jpg,
            then write three gray candidates to <folder>/working/. Dry run
            unless --apply. Plain levels and gamma, nothing is invented.

Run it as:  python3 -I photopipe.py <command> <folder> [options]

Raw scans are only renamed, never rewritten. Nothing is deleted. `tone` writes
copies into working/ and never touches the scans.
"""
import argparse
import csv
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq
from ruamel.yaml.scalarstring import DoubleQuotedScalarString, LiteralScalarString

PAGE_RE = re.compile(r"^page_(\d+)\.jpe?g$", re.I)
PAIR_RE = re.compile(r"^(\d+)_(front|back)\.jpe?g$", re.I)

# pair: max seconds between the two sides of one print. Real gap was ~0.03 s,
# the gap between two prints was ~1.3 s or more.
MAX_PAIR_GAP_S = 0.5
# pair: minimum difference in mean brightness before I trust "darker = photo".
MIN_SIDE_DIFF = 0.08

# classify defaults (tuned on test_01..test_03, see README of the session)
WORK_LONG_SIDE = 1000      # px, long side of the working copy
MARGIN = 0.04              # ignore this fraction on each edge (shadows)
CLOSE_K = 15               # px, bigger than a pen stroke, smaller than a stain
INK_DROP = 0.12            # darker than local paper by this much (0..1)
MIN_SPECK_PX = 12          # smaller components are dust
SUBSTANTIAL_SIDE = 18      # px, a mark this long on one side can be a letter
SUBSTANTIAL_AREA = 30      # ink px
NEIGHBOUR_DIST = 90        # px, letters of one word or line sit this close
FAINT_INK_DROP = 0.05      # second pass for faint pencil, only on backs judged blank
FAINT_MIN_SCORE = 3        # text-like marks needed in the second pass
MARKED_SCORE = 3           # text-like marks needed to say "marked"
BLANK_MAX_SUBSTANTIAL = 2  # up to this many lone marks still counts as blank

# tone: analysis runs on a small copy, the levels are then applied to the full scan.
TONE_LONG_SIDE = 1000  # px, long side of the analysis copy
TONE_CHANNELS = ("luma", "red", "green", "blue")
# candidate name -> (low percentile, high percentile, move the median to mid-gray)
TONE_CANDIDATES = {
    "mild": (0.5, 99.5, False),
    "strong": (2.0, 98.0, False),
    "mid": (0.5, 99.5, True),
}
TONE_GAMMA_RANGE = (0.5, 2.0)  # keep the median move gentle
CLIP_WHITE = 250  # gray level at or above this counts as blown out
CLIP_BLACK = 5  # gray level at or below this counts as crushed
CLIP_WARN = 0.05  # warn when more than this fraction is clipped
TONE_DARK = 0.20  # fraction crushed to black above which a front counts as too dark
TONE_BRIGHT = 0.15  # fraction blown out above which a front counts as too bright
TONE_FLAT = 200  # black-to-white point range below which a front counts as flat
TINT_FLAG = 0.06  # mean red minus mean blue (0..1) above this is a tinted print (sepia)

# review: copies for reading the backs
REVIEW_LONG_SIDE = 1000  # px, long side of a review copy
REVIEW_INK_DROP = 0.04  # much lower than INK_DROP, to catch faint pencil
CROP_MARGIN = 0.06  # extra room around the writing, fraction of the crop size
CROP_TRIM_PCT = 0.5  # ignore this percent of ink pixels at each extreme (dust)
SHEET_COLS, SHEET_ROWS, SHEET_CELL = 4, 3, 480  # contact sheet grid, cell px

# scan: checks on the pages scanimage wrote.
DARK_PAGE_MEAN = 0.03  # mean brightness (0..1) below this is an all-black page
SIZE_OUTLIER = 0.5  # a page this far (fraction) from the median pixel count is odd


def load_small(path, long_side):
    im = Image.open(path)
    im.draft("RGB", (im.width // 2, im.height // 2))
    im = im.convert("RGB")
    f = long_side / max(im.size)
    if f < 1:
        im = im.resize((round(im.width * f), round(im.height * f)), Image.BOX)
    return im


def lum(im):
    a = np.asarray(im, dtype=np.float32) / 255.0
    return a @ np.array([0.299, 0.587, 0.114], dtype=np.float32)


def center(a, frac=0.8):
    h, w = a.shape
    dy, dx = int(h * (1 - frac) / 2), int(w * (1 - frac) / 2)
    return a[dy:h - dy, dx:w - dx]


# ---------------------------------------------------------------- pair

def cmd_pair(args):
    folder = Path(args.folder)
    pages = sorted(p for p in folder.iterdir() if PAGE_RE.match(p.name))
    if not pages:
        print(f"No page_*.jpg in {folder}; nothing to pair.")
        return 0
    problems = []
    if len(pages) % 2:
        problems.append(f"odd page count ({len(pages)}): a page is missing or "
                        "a print was fed single-sided. Not pairing anything.")
    # decode check
    for p in pages:
        try:
            with Image.open(p) as im:
                im.load()
        except Exception as e:
            problems.append(f"{p.name} does not decode: {e}")

    plan = []
    if not problems:
        start = 1 + max([int(m.group(1)) for p in folder.iterdir()
                         if (m := PAIR_RE.match(p.name))] or [0])
        for i in range(0, len(pages), 2):
            a, b = pages[i], pages[i + 1]
            gap = abs(a.stat().st_mtime_ns - b.stat().st_mtime_ns) / 1e9
            if gap > MAX_PAIR_GAP_S:
                problems.append(f"{a.name}/{b.name} are {gap:.2f}s apart, "
                                "probably not the same print")
                continue
            la = center(lum(load_small(a, 400))).mean()
            lb = center(lum(load_small(b, 400))).mean()
            if abs(la - lb) < MIN_SIDE_DIFF:
                problems.append(f"{a.name}/{b.name}: cannot tell the photo "
                                f"side (brightness {la:.2f} vs {lb:.2f})")
                continue
            front, back = (a, b) if la < lb else (b, a)
            n = start + i // 2
            plan.append(dict(id=f"{n:04d}", front=front, back=back,
                             order="front_first" if front is a else "back_first",
                             lum_front=min(la, lb), lum_back=max(la, lb)))
    if problems:
        print("STOPPED, nothing renamed:")
        for p in problems:
            print("  -", p)
        return 1

    for e in plan:
        print(f"{e['id']}  front={e['front'].name}  back={e['back'].name}  "
              f"({e['order']}, lum {e['lum_front']:.2f}/{e['lum_back']:.2f})")
    if not args.apply:
        print(f"\nDry run: {len(plan)} pairs. Add --apply to rename.")
        return 0

    manifest = folder / "manifest.csv"
    new = not manifest.exists()
    with manifest.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["id", "front_orig", "back_orig", "order",
                        "lum_front", "lum_back"])
        for e in plan:
            fr = folder / f"{e['id']}_front.jpg"
            bk = folder / f"{e['id']}_back.jpg"
            e["front"].rename(fr)
            e["back"].rename(bk)
            w.writerow([e["id"], e["front"].name, e["back"].name, e["order"],
                        f"{e['lum_front']:.3f}", f"{e['lum_back']:.3f}"])
    print(f"\nRenamed {len(plan)} pairs, manifest at {manifest}")
    return 0


# ---------------------------------------------------------------- classify

def ink_mask(small, drop_min=INK_DROP):
    """Pixels that are sharply darker than the paper around them.

    Closing (max then min) wipes out thin dark strokes, leaving the paper
    tone, stains included. Whatever is darker than that by INK_DROP in the red
    or green channel is ink. Blue is ignored on purpose. Yellowing and foxing
    on old paper absorb blue, while blue ink drops red, pink ink drops green
    and pencil drops both. Big soft stains end up in the background, so they
    do not show up as marks.
    """
    chans = small.split()[:2]
    drop = None
    for ch in chans:
        bg = ch.filter(ImageFilter.MaxFilter(CLOSE_K)).filter(
            ImageFilter.MinFilter(CLOSE_K)).filter(ImageFilter.GaussianBlur(4))
        d = (np.asarray(bg, np.float32) - np.asarray(ch, np.float32)) / 255.0
        drop = d if drop is None else np.maximum(drop, d)
    mask = drop > drop_min
    h, w = mask.shape
    my, mx = int(h * MARGIN), int(w * MARGIN)
    mask[:my], mask[h - my:], mask[:, :mx], mask[:, w - mx:] = 0, 0, 0, 0
    return mask


def components(mask):
    """8-connected components of a dilated mask. Returns list of (area, bbox)."""
    dil = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).filter(
        ImageFilter.MaxFilter(5))) > 0
    h, w = dil.shape
    labels = np.zeros((h, w), np.int32)
    out = []
    ys, xs = np.nonzero(dil)
    n = 0
    for y0, x0 in zip(ys, xs, strict=True):
        if labels[y0, x0]:
            continue
        n += 1
        labels[y0, x0] = n
        stack, pts = [(y0, x0)], []
        while stack:
            y, x = stack.pop()
            pts.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and dil[ny, nx] \
                            and not labels[ny, nx]:
                        labels[ny, nx] = n
                        stack.append((ny, nx))
        p = np.array(pts)
        area = int(mask[p[:, 0], p[:, 1]].sum())
        out.append((area, (p[:, 1].min(), p[:, 0].min(),
                           p[:, 1].max(), p[:, 0].max())))
    return out


def judge(mask):
    """Decide blank / marked / review from an ink mask. Returns (verdict, stats).

    A mark is "substantial" if it is big enough to be part of a letter. Text
    is substantial marks that have another substantial mark close by. A stain
    is usually one lone blob and dust is below the size limit.
    """
    comps = components(mask)
    kept = [c for c in comps if c[0] >= MIN_SPECK_PX]
    sub = []
    for area, (x0, y0, x1, y1) in kept:
        if max(x1 - x0, y1 - y0) >= SUBSTANTIAL_SIDE and area >= SUBSTANTIAL_AREA:
            sub.append(((x0 + x1) / 2, (y0 + y1) / 2))
    score = 0
    for i, (cx, cy) in enumerate(sub):
        if any(j != i and (cx - ox) ** 2 + (cy - oy) ** 2 <= NEIGHBOUR_DIST ** 2
               for j, (ox, oy) in enumerate(sub)):
            score += 1
    h, w = mask.shape
    inner = (h - 2 * int(h * MARGIN)) * (w - 2 * int(w * MARGIN))
    if score >= MARKED_SCORE:
        verdict = "marked"
    elif score == 0 and len(sub) <= BLANK_MAX_SUBSTANTIAL:
        verdict = "blank"
    else:
        verdict = "review"
    stats = dict(verdict=verdict, text_score=score, substantial=len(sub),
                 components=len(kept), specks=len(comps) - len(kept),
                 ink_frac=round(sum(c[0] for c in kept) / inner, 5))
    return stats, comps


def classify_back(path, debug_dir=None):
    small = load_small(path, WORK_LONG_SIDE)
    stats, comps = judge(ink_mask(small))
    stats["faint"] = False
    if stats["verdict"] == "blank":
        # Second look with a much lower threshold, for faint pencil. A back that
        # only shows writing here is never "blank": the owner must look at it.
        faint_stats, faint_comps = judge(ink_mask(small, FAINT_INK_DROP))
        if faint_stats["text_score"] >= FAINT_MIN_SCORE:
            stats = dict(faint_stats, verdict="review", faint=True)
            comps = faint_comps
    if debug_dir:
        from PIL import ImageDraw
        dbg = small.copy()
        d = ImageDraw.Draw(dbg)
        for area, (x0, y0, x1, y1) in comps:
            col = (255, 0, 0) if area >= MIN_SPECK_PX else (0, 160, 255)
            d.rectangle((x0, y0, x1, y1), outline=col, width=2)
        d.text((8, 8), f"{path.name[:4]} {stats['verdict']} "
               f"score={stats['text_score']} sub={stats['substantial']} "
               f"n={stats['components']}", fill=(255, 0, 0))
        Path(debug_dir).mkdir(parents=True, exist_ok=True)
        dbg.save(Path(debug_dir) / f"{path.parent.name}_{path.stem}_debug.jpg")
    return dict(file=path.name, **stats)


def cmd_classify(args):
    folder = Path(args.folder)
    backs = sorted(p for p in folder.iterdir()
                   if (m := PAIR_RE.match(p.name)) and m.group(2) == "back")
    if not backs:
        print(f"No NNNN_back.jpg in {folder}. Run 'pair --apply' first.")
        return 1
    rows = [classify_back(p, args.debug) for p in backs]
    for r in rows:
        print(f"{r['file']}  {r['verdict']:7} score={r['text_score']:3} "
              f"substantial={r['substantial']:3} components={r['components']:3} "
              f"specks={r['specks']:3} ink_frac={r['ink_frac']}"
              f"{'  FAINT writing' if r['faint'] else ''}")
    out = folder / "backs.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nWrote {out}")
    return 0


# ---------------------------------------------------------------- review

def flatten_paper(small):
    """Divide out the paper tone so faint writing gets more contrast.

    The background is estimated like in ink_mask (closing, then a blur). Each
    channel is divided by its own background, then stretched. Colour is kept.
    """
    out = []
    for ch in small.split():
        bg = ch.filter(ImageFilter.MaxFilter(CLOSE_K)).filter(
            ImageFilter.MinFilter(CLOSE_K)).filter(ImageFilter.GaussianBlur(4))
        ratio = np.asarray(ch, np.float32) / np.maximum(np.asarray(bg, np.float32), 1.0)
        out.append(np.clip((ratio - 0.55) / 0.45, 0.0, 1.0))
    return Image.fromarray((np.dstack(out) * 255).astype(np.uint8), "RGB")


def writing_box(small):
    """Box (x0, y0, x1, y1) around the ink of a back, or None if there is none."""
    mask = ink_mask(small, REVIEW_INK_DROP)
    ys, xs = np.nonzero(mask)
    if len(xs) < MIN_SPECK_PX:
        return None
    x0, x1 = np.percentile(xs, [CROP_TRIM_PCT, 100 - CROP_TRIM_PCT])
    y0, y1 = np.percentile(ys, [CROP_TRIM_PCT, 100 - CROP_TRIM_PCT])
    mx, my = (x1 - x0) * CROP_MARGIN + 10, (y1 - y0) * CROP_MARGIN + 10
    return (max(0, int(x0 - mx)), max(0, int(y0 - my)),
            min(small.width, int(x1 + mx)), min(small.height, int(y1 + my)))


def review_copy(path):
    """A flattened copy of a back, cropped to the writing (whole page if none)."""
    small = load_small(path, REVIEW_LONG_SIDE)
    box = writing_box(small)
    flat = flatten_paper(small)
    return flat.crop(box) if box else flat, box is not None


def contact_sheets(copies):
    """Grids of labelled thumbnails. `copies` is a list of (label, image)."""
    from PIL import ImageDraw
    per = SHEET_COLS * SHEET_ROWS
    sheets = []
    for start in range(0, len(copies), per):
        sheet = Image.new("RGB", (SHEET_COLS * SHEET_CELL, SHEET_ROWS * SHEET_CELL),
                          (255, 255, 255))
        d = ImageDraw.Draw(sheet)
        for i, (label, im) in enumerate(copies[start:start + per]):
            thumb = im.copy()
            thumb.thumbnail((SHEET_CELL - 8, SHEET_CELL - 28))
            x, y = (i % SHEET_COLS) * SHEET_CELL, (i // SHEET_COLS) * SHEET_CELL
            sheet.paste(thumb, (x + 4, y + 24))
            d.text((x + 6, y + 6), label, fill=(200, 0, 0))
        sheets.append(sheet)
    return sheets


def cmd_review(args):
    folder = Path(args.folder)
    backs = sorted(p for p in folder.iterdir()
                   if (m := PAIR_RE.match(p.name)) and m.group(2) == "back")
    if not backs:
        print(f"No NNNN_back.jpg in {folder}. Run 'pair --apply' first.")
        return 1
    out = folder / "working" / "review"
    out.mkdir(parents=True, exist_ok=True)
    copies = []
    for path in backs:
        im, found = review_copy(path)
        im.save(out / path.name, quality=90)
        copies.append((path.name[:4], im))
        note = "cropped to the writing" if found else "no writing found, whole page"
        print(f"{path.name}  {note}")
    for n, sheet in enumerate(contact_sheets(copies), 1):
        sheet.save(out / f"contact_{n:02d}.jpg", quality=90)
    print(f"\nWrote {len(copies)} review copies and contact sheets into {out}. "
          "The scans are untouched.")
    return 0


# ---------------------------------------------------------------- review page

FRONT_LONG_SIDE = 800  # px, long side of a front on the review page
DATE_RE = re.compile(r"^(\d{4}(-\d{2}(-\d{2})?)?|\d{3}0s)?$")
EDIT_ENUMS = {
    "date_precision": {"", "day", "month", "year", "decade"},
    "date_bound": {"", "exact", "circa", "not-after", "not-before"},
    "tone": {"", "color", "bw", "bw-keep-tint"},
    "tone_candidate": {"", "mild", "strong", "mid"},
    "rotation": {"0", "90", "180", "270"},
}
EDIT_TEXT = {"back_text", "date", "date_note", "event", "event_note", "place", "note"}
EDIT_FIELDS = EDIT_TEXT | set(EDIT_ENUMS) | {"confirmed", "people"}
CARD_FIELDS = ("back_text", "date", "date_precision", "date_bound", "date_source", "date_note",
               "event", "event_note", "place", "note", "tone", "tone_candidate", "size_cm",
               "rotation", "rotation_source", "needs_check")


def entry_rotation(entry):
    """Degrees clockwise that turn the scan upright: 0, 90, 180 or 270 (0 when unset)."""
    try:
        deg = int(entry.get("rotation") or 0)
    except (TypeError, ValueError):
        return 0
    return deg if deg in (0, 90, 180, 270) else 0


def rotate_upright(im, degrees):
    """Return a copy turned `degrees` clockwise. Only ever used on small copies."""
    return im.rotate(-degrees, expand=True) if degrees else im


def load_batch(folder):
    path = Path(folder) / "batch.yaml"
    if not path.exists():
        return None, None, path
    yaml = YAML()
    yaml.preserve_quotes = True
    with path.open() as fh:
        return yaml, yaml.load(fh), path


def print_size_cm(path):
    """Physical size of a scanned print as "short x long" in cm, or None.

    The scanner crops to the print's edge and writes its resolution into the
    JPEG header, so size = pixels / dpi. It is only as good as the crop.
    """
    with Image.open(path) as im:
        dpi = im.info.get("dpi")
        if not dpi or not dpi[0] or not dpi[1]:
            return None
        w, h = im.width / dpi[0] * 2.54, im.height / dpi[1] * 2.54
    short, long_ = sorted((w, h))
    return f"{short:.1f} x {long_:.1f}"


TONE_THUMB = 600  # px, long side of a gray candidate on the review page


def tone_choices(folder):
    """Print id -> why it needs a gray choice, from the last `tone --apply`."""
    path = Path(folder) / "working" / "tone_params.csv"
    if not path.exists():
        return {}
    with path.open(newline="") as fh:
        return {r["file"].split("_")[0]: r.get("issue", "") for r in csv.DictReader(fh)}


def print_card_id(batch_data, entry):
    return f"{batch_data.get('batch', 'batch')}-{entry['id']}"


# ---------------------------------------------------------------- people
# The private list (docs/people.md) lives outside this repo. Its location is
# found as people.yaml in the batch folder or the nearest folder above it (the
# library folder, next to Raw/), or given with --people FILE.

PEOPLE_FILE = "people.yaml"
NEW_PEOPLE_KEY = "new-people"  # the review page keeps new people in edits/new-people
PERSON_ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
PEOPLE_HELP = f"private people list (default: the nearest {PEOPLE_FILE} above the batch)"
NO_PEOPLE_LIST = f"no people list: no {PEOPLE_FILE} in the batch folder or above it; pass --people"


def people_path(args):
    """--people, else the nearest people.yaml from the batch folder upwards, else None."""
    given = getattr(args, "people", None)
    if given:
        return Path(given).expanduser()
    start = getattr(args, "folder", None) or getattr(args, "batch", None)
    if not start:
        return None
    start = Path(start).expanduser().resolve()
    for folder in (start, *start.parents):
        if (folder / PEOPLE_FILE).is_file():
            return folder / PEOPLE_FILE
    return None


def check_person(person, where):
    """Problems with one entry of the people list (empty when it is fine)."""
    if not isinstance(person, dict):
        return [f"{where}: a person must be an object"]
    problems = []
    pid = person.get("id")
    if not isinstance(pid, str) or not PERSON_ID_RE.match(pid):
        problems.append(f"{where}: id {pid!r} must be lowercase letters, digits and hyphens")
    if not isinstance(person.get("name"), str) or not person["name"].strip():
        problems.append(f"{where}: name must be text")
    aliases = person.get("aliases", [])
    if not isinstance(aliases, list) or not all(isinstance(a, str) for a in aliases):
        problems.append(f"{where}: aliases must be a list of text")
    for key in ("born", "note", "relation"):
        if key in person and not isinstance(person[key], str):
            problems.append(f"{where}: {key} must be text")
    return problems


def load_people(path):
    """Read the people list. Returns (yaml, data, problems); data is None on problems."""
    if not path.exists():
        return None, None, [f"people list {path} does not exist"]
    yaml = YAML()
    yaml.preserve_quotes = True
    try:
        with path.open() as fh:
            data = yaml.load(fh)
    except Exception as err:  # a YAML syntax error says where
        return None, None, [f"people list {path} is not valid YAML: {err}"]
    if not isinstance(data, dict) or not isinstance(data.get("people"), list):
        return None, None, [f"people list {path} needs a top-level `people:` list"]
    problems, seen = [], set()
    for i, person in enumerate(data["people"], 1):
        problems += check_person(person, f"people list entry {i}")
        pid = person.get("id") if isinstance(person, dict) else None
        if pid in seen:
            problems.append(f"people list: id {pid!r} appears twice")
        seen.add(pid)
    return (yaml, data, []) if not problems else (None, None, problems)


def flow_list(items):
    seq = CommentedSeq(items)
    seq.fa.set_flow_style()
    return seq


def today():
    return date.today().isoformat()


def back_up_people(path):
    """Copy the list to people.yaml.YYYY-MM-DD.bak before the day's first change.

    Later changes the same day leave it alone, so it holds the list as it was before that
    day's edits; one file per day makes a history the cleanup can go back to.
    """
    backup = path.with_name(f"{path.name}.{today()}.bak")
    if not backup.exists():
        shutil.copy2(path, backup)
    return backup


def append_people(path, yaml, data, new, write=None):
    """Add new people to the private list, keeping its comments and a dated backup."""
    back_up_people(path)
    for person in new:
        entry = CommentedMap()
        entry["id"] = person["id"]
        entry["name"] = person["name"].strip()
        entry["born"] = DoubleQuotedScalarString(str(person.get("born") or "").strip())
        entry["aliases"] = flow_list([a.strip() for a in person.get("aliases", []) if a.strip()])
        entry["note"] = DoubleQuotedScalarString(str(person.get("note") or "").strip())
        data["people"].append(entry)
    if write:
        write(yaml, data, path)
        return
    with path.open("w") as fh:
        yaml.dump(data, fh)


# Implausible ages (docs/people.md): a question for the owner, never a change to a date.
MAX_AGE = 100  # older than this on a print is worth a second look
CIRCA_YEARS = 3  # "circa" is this many years either way
AGE_FLAG = {
    "en": {"before": "{name} is on this print, but the date {date} is before their birth "
                     "year ({born}): check the date or the person",
           "old": "{name} would be over {age} in {date} (born {born}): check the date or "
                  "the person"},
    "es": {"before": "{name} está en esta foto, pero la fecha {date} es anterior a su año de "
                     "nacimiento ({born}): revisa la fecha o la persona",
           "old": "{name} tendría más de {age} años en {date} (nació en {born}): revisa la "
                  "fecha o la persona"},
}


def print_year_range(entry):
    """(first, last) year a print can have been taken, from its date; None if it has none.

    "not-after" leaves the start open and "not-before" the end; circa widens both.
    """
    date = str(entry.get("date") or "").strip()
    match = re.match(r"^(\d{4})(s?)", date)
    if not match:
        return None
    lo = hi = int(match.group(1))
    if match.group(2):
        hi = lo + 9
    bound = str(entry.get("date_bound") or "")
    if bound == "circa":
        lo, hi = lo - CIRCA_YEARS, hi + CIRCA_YEARS
    elif bound == "not-after":
        lo = float("-inf")
    elif bound == "not-before":
        hi = float("inf")
    return lo, hi


def age_flags(entry, people, lang="en"):
    """needs_check lines for people on this print whose birth year does not fit its date."""
    years = print_year_range(entry)
    if years is None:
        return []
    text = AGE_FLAG.get(lang, AGE_FLAG["en"])
    by_id = {p["id"]: p for p in people}
    out = []
    for pid in entry.get("people") or []:
        person = by_id.get(str(pid))
        born = re.search(r"\d{4}", str(person.get("born") or "")) if person else None
        if not born:
            continue
        year = int(born.group())
        fields = {"name": person["name"], "date": str(entry["date"]).strip(), "born": year,
                  "age": MAX_AGE}
        if years[1] < year:
            out.append(text["before"].format(**fields))
        elif years[0] - year > MAX_AGE:
            out.append(text["old"].format(**fields))
    return out


def norm_name(text):
    """Lowercase without accents or surrounding space, for comparing written names."""
    plain = unicodedata.normalize("NFD", str(text or ""))
    return "".join(c for c in plain if not unicodedata.combining(c)).lower().strip()


def person_slug(name, taken):
    base = re.sub(r"[^a-z0-9]+", "-", norm_name(name)).strip("-") or "person"
    pid, n = base, 2
    while pid in taken:
        pid, n = f"{base}-{n}", n + 1
    return pid


def person_spellings(person):
    return [person["name"], *(person.get("aliases") or [])]


CLOSE_CUTOFF = 0.78  # similarity above which a misspelling is offered as "close"


def match_name(written, people):
    """How a name written on a back fits the list: (kind, [(id, spelling)]).

    kind is "match" (one person), "ambiguous" (several), "close" (a near spelling of
    someone: Peres for Pérez) or "none". Close is a suggestion, never an automatic match.
    """
    want = norm_name(written)
    exact = [p["id"] for p in people if want in {norm_name(s) for s in person_spellings(p)}]
    if len(exact) == 1:
        return "match", [(exact[0], written)]
    if exact:
        return "ambiguous", [(i, written) for i in exact]
    pieces = {want, *want.split()}
    best = []
    for person in people:
        words = {norm_name(s) for s in person_spellings(person)}
        words |= {w for s in list(words) for w in s.split()}
        score, spelling = max(
            ((difflib.SequenceMatcher(None, a, b).ratio(), b) for a in pieces for b in words
             if len(a) > 2 and len(b) > 2), default=(0, ""))
        if score >= CLOSE_CUTOFF:
            best.append((score, person["id"], spelling))
    best.sort(reverse=True)
    return ("close", [(i, sp) for _, i, sp in best]) if best else ("none", [])


def cmd_people(args):
    path = people_path(args)
    if not path:
        print(NO_PEOPLE_LIST)
        return 1
    yaml, data, problems = load_people(path)
    if problems:
        print("STOPPED, people list:")
        for problem in problems:
            print("  -", problem)
        return 1
    people = data["people"]
    if args.action == "match":
        kind, found = match_name(args.name, people)
        print(kind if kind == "none" else " ".join([kind] + [f"{i}" if kind != "close"
              else f"{i} ({sp})" for i, sp in found]))
        return 0
    if args.action == "add":
        name = args.name.strip()
        if not name:
            print("A person needs a name.")
            return 1
        kind, found = match_name(name, people)
        if kind in ("match", "ambiguous") and not args.force:
            print(f"{name!r} is already in the list as {', '.join(i for i, _ in found)}. "
                  "Use that id, or --force if it is another person with the same name.")
            return 1
        pid = person_slug(name, {p["id"] for p in people})
        append_people(path, yaml, data, [{"id": pid, "name": name, "born": args.born,
                                          "aliases": args.alias, "note": args.note}])
        print(pid)
        return 0
    person = next((p for p in people if p["id"] == args.id), None)  # alias
    if person is None:
        print(f"No person {args.id!r} in {path.name}.")
        return 1
    mine = {norm_name(s) for s in person_spellings(person)}
    new = []
    for spelling in args.spelling:
        key = norm_name(spelling)
        if not key or key in mine:
            continue
        for other in people:
            if other is not person and key in {norm_name(s) for s in person_spellings(other)}:
                print(f"{spelling!r} is already written for {other['id']}: "
                      "not added, it would make two people look alike.")
                return 1
        mine.add(key)
        new.append(spelling.strip())
    if new:
        back_up_people(path)
        if person.get("aliases") is None:
            person["aliases"] = flow_list([])
        person["aliases"].extend(new)
        with path.open("w") as fh:
            yaml.dump(data, fh)
    print(f"{person['id']}: added {len(new)} spellings")
    return 0


PLAN_UPLOADS_PER_CALL = 10  # upload_asset takes this many files a call
PLAN_WRITES_PER_CALL = 50  # db_write takes this many documents a call


def build_publish_plan(cards_dir, meta, cards):
    """The uploads and documents the review artifact needs, with URLs left to fill in.

    Every `{{url:NAME}}` is the /_blob/<id> that upload_asset returns for the file NAME.
    """
    def ph(name):
        return "{{url:" + name + "}}"

    names, docs = [], []
    for order, card in enumerate(cards, 1):
        data = {k: v for k, v in card.items()
                if k not in ("front_image", "back_image", "tone_options")}
        data["order"] = order
        for side in ("back", "front"):
            if card.get(f"{side}_image"):
                names.append(card[f"{side}_image"])
                data[f"{side}_url"] = ph(card[f"{side}_image"])
        if card.get("tone_options"):
            data["tone_urls"] = {k: ph(v) for k, v in card["tone_options"].items()}
            names.extend(card["tone_options"].values())
        docs.append({"path": f"cards/{card['id']}", "data": data})
    title = f"FILL: {meta.get('batch', '')} and a word"
    first = {"path": "batch/meta", "data": {"lang": "FILL: en or es", "title": title, **meta}}
    docs = [first, *docs, {"path": "status/review", "data": {"state": "open"}}]
    files = [{"path": str(Path(cards_dir) / n), "name": n} for n in names]
    n_up, n_wr = PLAN_UPLOADS_PER_CALL, PLAN_WRITES_PER_CALL
    return {
        "how": "Upload each group with upload_asset, replace every {{url:NAME}} in documents "
               "with the /_blob/<id> returned for NAME, then write each group of documents "
               "with db_write. Fill the two FILL values in batch/meta.",
        "uploads": [files[i:i + n_up] for i in range(0, len(files), n_up)],
        "documents": [docs[i:i + n_wr] for i in range(0, len(docs), n_wr)],
    }


def cmd_cards(args):
    folder = Path(args.folder)
    yaml, data, path = load_batch(folder)
    if data is None or not data.get("prints"):
        print(f"No prints in {path}. Write batch.yaml first (see the skill).")
        return 1
    people = None
    people_file = people_path(args)
    if people_file:
        _, pdata, problems = load_people(people_file)
        if problems:
            print("STOPPED, people list:")
            for problem in problems:
                print("  -", problem)
            return 1
        people = pdata["people"]
        print(f"People list: {people_file} ({len(people)} people)")
    else:
        print(f"No {PEOPLE_FILE} in {folder} or above it: cards carry no people.")
    out = folder / "working" / "cards"
    out.mkdir(parents=True, exist_ok=True)
    meta = {k: str(data.get(k) or "") for k in ("batch", "origin", "era", "place", "event",
                                                   "default_tone")}
    if people is not None:  # only what the page needs: no birth years, no notes
        meta["people"] = [{"id": p["id"], "name": str(p["name"]),
                           "aliases": [str(a) for a in p.get("aliases") or []]} for p in people]
    cards, sized = [], 0
    choices = tone_choices(folder)
    for entry in data["prints"]:
        cid = print_card_id(data, entry)
        card = {"id": cid, "print": str(entry["id"])}
        for field in CARD_FIELDS:
            value = entry.get(field)
            card[field] = [str(v) for v in value or []] if field == "needs_check" else str(
                value or "")
        card["people"] = [str(i) for i in entry.get("people") or []]
        if people:  # asked of the owner in this round; batch.yaml is not touched
            card["needs_check"] += [f for f in age_flags(entry, people, args.lang)
                                    if f not in card["needs_check"]]
        rot = entry_rotation(entry)
        card["rotation"] = str(rot)
        front = folder / f"{entry['id']}_front.jpg"
        if front.exists() and not entry.get("size_cm"):
            size = print_size_cm(front)
            if size:
                entry["size_cm"] = size  # measured, so it is kept in batch.yaml
                sized += 1
                card["size_cm"] = size
        if str(entry["id"]) in choices:
            options = {}
            for name in TONE_CANDIDATES:
                src = folder / "working" / f"{entry['id']}_front_{name}.jpg"
                if src.exists():
                    thumb = rotate_upright(load_small(src, TONE_THUMB), rot)
                    thumb.save(out / f"{cid}_tone_{name}.jpg", quality=85)
                    options[name] = f"{cid}_tone_{name}.jpg"
            if options:
                card["tone_options"] = options
                card["tone_issue"] = choices[str(entry["id"])]
        for side in ("front", "back"):
            src = folder / f"{entry['id']}_{side}.jpg"
            fixed = folder / "working" / "color" / f"{entry['id']}_front.jpg"
            if side == "front" and fixed.exists():
                src = fixed  # the color fix is the default; the scan itself is untouched
                card["color_fixed"] = "yes"
            if src.exists():
                if side == "back":
                    im, _ = review_copy(src)
                else:
                    im = load_small(src, FRONT_LONG_SIDE)
                im = rotate_upright(im, rot)  # back and front turn together
                im.save(out / f"{cid}_{side}.jpg", quality=85)
                card[f"{side}_image"] = f"{cid}_{side}.jpg"
        cards.append(card)
    (out / "cards.json").write_text(json.dumps({"meta": meta, "cards": cards}, indent=1))
    (out / "publish-plan.json").write_text(
        json.dumps(build_publish_plan(out, meta, cards), indent=1))
    if sized:  # only ever adds a missing size_cm; keeps the comments in the file
        shutil.copy2(path, path.with_name("batch.yaml.bak"))
        with path.open("w") as fh:
            yaml.dump(data, fh)
        print(f"Added size_cm to {sized} prints in {path} (previous file: batch.yaml.bak).")
    print(f"Wrote {len(cards)} cards and their images into {out}. Scans untouched.")
    return 0


def edits_touch_people(edits):
    return isinstance(edits, dict) and any(
        cid == NEW_PEOPLE_KEY or (isinstance(f, dict) and "people" in f)
        for cid, f in edits.items())


def new_people_in(edits):
    """The people the owner created on the review page, as a list (may be malformed)."""
    block = edits.get(NEW_PEOPLE_KEY)
    return block.get("people") if isinstance(block, dict) else None


def validate_edits(edits, batch_data, people=None):
    """Return a list of problems with an edits object; empty means it is safe to apply.

    `people` is the private list (a list of entries), or None when it is not configured.
    """
    known = {print_card_id(batch_data, e) for e in batch_data["prints"]}
    problems = []
    if not isinstance(edits, dict):
        return ["the edits file must be a JSON object of card id to fields"]
    known_people = {p["id"] for p in people or []}
    listed = {p["id"]: str(p["name"]).strip() for p in people or []}
    if NEW_PEOPLE_KEY in edits:
        new = new_people_in(edits)
        if not isinstance(new, list):
            problems.append(f"{NEW_PEOPLE_KEY}: must hold a list called people")
        elif people is None:
            problems.append(f"{NEW_PEOPLE_KEY}: {NO_PEOPLE_LIST}")
        else:
            for i, person in enumerate(new, 1):
                found = check_person(person, f"{NEW_PEOPLE_KEY} {i}")
                problems += found
                if found:
                    continue
                # the same person again is fine: a reused review keeps its new people
                if person["id"] in known_people and listed.get(person["id"]) != \
                        person["name"].strip():
                    problems.append(f"{NEW_PEOPLE_KEY} {i}: id {person['id']!r} is taken")
                known_people.add(person["id"])
                listed.setdefault(person["id"], person["name"].strip())
    for cid, fields in edits.items():
        if cid == NEW_PEOPLE_KEY:
            continue
        if cid not in known:
            problems.append(f"{cid}: no such print in this batch")
            continue
        if not isinstance(fields, dict):
            problems.append(f"{cid}: edits must be an object")
            continue
        for name, value in fields.items():
            if name not in EDIT_FIELDS:
                problems.append(f"{cid}: unknown field {name}")
            elif name == "confirmed":
                if not isinstance(value, bool):
                    problems.append(f"{cid}: confirmed must be true or false")
            elif name == "people":
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    problems.append(f"{cid}: people must be a list of ids")
                elif people is None:
                    problems.append(f"{cid}: {NO_PEOPLE_LIST}")
                else:
                    for pid in value:
                        if pid not in known_people:
                            problems.append(f"{cid}: no person {pid!r} in the people list")
            elif not isinstance(value, str):
                problems.append(f"{cid}: {name} must be text")
            elif name in EDIT_ENUMS and value not in EDIT_ENUMS[name]:
                problems.append(f"{cid}: {name} cannot be {value!r}")
            elif name == "date" and not DATE_RE.match(value.strip()):
                problems.append(f"{cid}: date {value!r} is not YYYY, YYYY-MM, YYYY-MM-DD or YYYYs")
    return problems


def apply_edits(batch_data, edits):
    """Apply validated edits. Returns the number of prints changed."""
    changed = 0
    for entry in batch_data["prints"]:
        fields = edits.get(print_card_id(batch_data, entry))
        if not fields:
            continue
        for name, value in fields.items():
            if name == "confirmed":
                if value:
                    entry["needs_check"] = []
                continue
            if name == "people":
                if [str(i) for i in entry.get("people") or []] != value:
                    entry["people"] = flow_list(value)
                continue
            value = value.strip() if name != "back_text" else value.rstrip("\n")
            if str(entry.get(name) or "") == value:
                continue
            if name == "rotation":
                entry["rotation_source"] = "owner"
                value = int(value)
            elif name == "date":
                entry["date_source"] = "owner"
                value = DoubleQuotedScalarString(value)
            elif name == "back_text":
                entry["read_by"] = "owner"
                if "\n" in value:
                    value = LiteralScalarString(value + "\n")
            entry[name] = value
        changed += 1
    return changed


def cmd_apply_review(args):
    folder = Path(args.folder)
    yaml, data, path = load_batch(folder)
    if data is None:
        print(f"No batch.yaml in {folder}.")
        return 1
    edits = json.loads(Path(args.edits).read_text())
    people_file = people_path(args) if edits_touch_people(edits) else None
    pyaml = pdata = None
    problems = []
    if people_file:
        pyaml, pdata, problems = load_people(people_file)
        if not problems:
            print(f"People list: {people_file}")
    if not problems:
        problems = validate_edits(edits, data, pdata["people"] if pdata else None)
    if problems:
        print("STOPPED, nothing changed:")
        for problem in problems:
            print("  -", problem)
        return 1
    listed = {p["id"] for p in pdata["people"]} if pdata else set()
    new = []
    for person in new_people_in(edits) or []:
        if person["id"] not in listed:
            listed.add(person["id"])
            new.append(person)
    if new:  # first: a print must never point at a person who is not in the list
        append_people(people_file, pyaml, pdata, new)
    shutil.copy2(path, path.with_name("batch.yaml.bak"))
    changed = apply_edits(data, edits)
    with path.open("w") as fh:
        yaml.dump(data, fh)
    print(f"Applied edits to {changed} prints. Previous file kept as batch.yaml.bak.")
    if new:
        print(f"Added {len(new)} people to {people_file} (previous file: "
              f"a dated {people_file.name}.<date>.bak).")
    return 0


# ---------------------------------------------------------------- rotate

ROTATE_LONG_SIDE = 600  # px, long side of the analysis copy
IMPRINT_BAND = 0.25  # fraction of the print, from each edge, searched for an imprint
IMPRINT_MIN_PX = 40  # orange pixels needed in a band before it counts as a signal
IMPRINT_ASPECT = 1.5  # the imprint must be this many times longer than it is thick
# The edge where the imprint sits is the bottom of the upright print. Turning the scan
# clockwise by this many degrees moves that edge to the bottom.
IMPRINT_EDGE_ROTATION = {"bottom": 0, "right": 90, "top": 180, "left": 270}
DEFAULT_ROTATION = 180  # prints are fed top edge down


def imprint_edge(path):
    """The edge of a front (as scanned) that carries an orange or yellow imprint, or None.

    The imprint is a line of text, so it is long and thin and sits along one edge, but
    not always touching it. Take the orange pixels in the outer frame, find the long
    axis of their bounding box (that picks top/bottom or left/right) and the half of
    the print they sit in (that picks the edge). An ambiguous or square cluster is
    no signal. Gray or faded imprints are not found: the reading of each print decides.
    """
    a = np.asarray(load_small(path, ROTATE_LONG_SIDE)).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    orange = (r > 170) & (r - b > 90) & (g > 60) & (r - g > 15) & (g - b > 25)
    h, w = orange.shape
    bh, bw = max(1, int(h * IMPRINT_BAND)), max(1, int(w * IMPRINT_BAND))
    frame = np.zeros_like(orange)
    frame[:bh], frame[-bh:], frame[:, :bw], frame[:, -bw:] = True, True, True, True
    ys, xs = np.nonzero(orange & frame)
    if len(ys) < IMPRINT_MIN_PX:
        return None
    lo_y, hi_y = np.percentile(ys, [2, 98])
    lo_x, hi_x = np.percentile(xs, [2, 98])
    span_y, span_x = hi_y - lo_y + 1, hi_x - lo_x + 1
    if span_x >= IMPRINT_ASPECT * span_y:  # a line running across: top or bottom
        return "bottom" if ys.mean() > h / 2 else "top"
    if span_y >= IMPRINT_ASPECT * span_x:  # a line running down: left or right
        return "right" if xs.mean() > w / 2 else "left"
    return None


def guess_rotation(path):
    """(degrees clockwise, note) for one front. Always a guess, never a fact."""
    edge = imprint_edge(path)
    if edge:
        return IMPRINT_EDGE_ROTATION[edge], f"guess: date imprint found on the {edge} edge"
    return DEFAULT_ROTATION, "guess: no signal, prints are fed top edge down"


def cmd_rotate(args):
    folder = Path(args.folder)
    yaml, data, path = load_batch(folder)
    if data is None or not data.get("prints"):
        print(f"No prints in {path}. Write batch.yaml first (see the skill).")
        return 1
    todo = []
    for entry in data["prints"]:
        front = folder / f"{entry['id']}_front.jpg"
        has_value = entry.get("rotation") not in (None, "")
        if not front.exists():
            print(f"{entry['id']}: no front, skipped")
        elif entry.get("rotation_source") == "owner" or (has_value and not args.redo):
            print(f"{entry['id']}: rotation {entry.get('rotation')} already set, kept")
        else:
            todo.append((entry, *guess_rotation(front)))
    for entry, deg, note in todo:
        print(f"{entry['id']}: rotation {deg}  ({note})")
    blind = [e["id"] for e, _, note in todo if "no signal" in note]
    if blind:
        print(f"\nNo signal for {len(blind)} prints ({', '.join(blind)}): look at each front "
              "and set `rotation` from what you see. The default is only a start.")
    if not args.apply:
        print(f"\nDry run: {len(todo)} guesses, batch.yaml not changed. "
              "Add --apply to record them.")
        return 0
    if todo:
        shutil.copy2(path, path.with_name("batch.yaml.bak"))
        for entry, deg, note in todo:
            entry["rotation"] = deg
            entry["rotation_source"] = "guess"
            entry["rotation_note"] = note
        with path.open("w") as fh:
            yaml.dump(data, fh)
    print(f"\nRecorded {len(todo)} rotation guesses in {path} (previous file: batch.yaml.bak). "
          "They are guesses: the owner confirms them in the review. Scans untouched.")
    return 0


# ---------------------------------------------------------------- archive

SCAN_SUFFIXES = (".jpg", ".jpeg", ".png")


def print_scans(folder, photo, side):
    return sorted(p for p in folder.glob(f"{photo}_{side}.*")
                  if p.suffix.lower() in SCAN_SUFFIXES)


def archive_print(archive, job, entry, photo):
    """One reviewed print. Returns what was done; raises ValueError with its problems."""
    folder, root = job["folder"], job["root"]
    fronts = print_scans(folder, photo, "front")
    backs = print_scans(folder, photo, "back")
    keep_back = entry.get("keep_back") is True
    if len(fronts) != 1:
        raise ValueError("needs exactly one front scan")
    with Image.open(fronts[0]) as im:
        size = im.size if entry_rotation(entry) in (0, 180) else im.size[::-1]
    where, tags, problems = archive.plan(entry, job["batch"], job["names"], size,
                                         job["relations"])
    card = print_card_id(job["batch"], entry)
    outputs = [(fronts[0], entry.get("rotation"), tags, root / where / f"{card}.jpg")]
    back = root / where / f"{card}{archive.BACK_SUFFIX}.jpg"
    notes = []
    if keep_back:
        turn = entry.get("back_rotation") or 0
        if len(backs) != 1:
            problems.append("keep_back is set: it needs exactly one back scan")
        elif turn not in (0, 90, 180, 270):
            problems.append("back_rotation must be 0, 90, 180 or 270")
        else:
            outputs.append((backs[0], turn, archive.plan_back(card, entry, tags), back))
    else:
        notes = [f"keep_back is off but {p} exists: left there" for p in root.rglob(back.name)]
    for *_, target in outputs:
        problems += [f"already archived in another folder: {p}"
                     for p in root.rglob(target.name) if p != target]
    originals = [(scan, job["originals"] / scan.name) for scan in [*fronts, *backs]
                 ] if job["originals"] else []
    problems += [f"a different file is already in the originals: {copy}"
                 for scan, copy in originals if archive.copy_conflicts(scan, copy)]
    if problems:
        raise ValueError(*problems)
    if job["apply"]:
        for scan, copy in originals:
            archive.copy_verified(scan, copy)
        for scan, degrees, facts, target in outputs:
            archive.write_finished(scan, degrees, facts, target)
    return outputs, notes


def cmd_archive(args):
    # `python -I` leaves this folder out of the import path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import archive

    folder, root = Path(args.folder), Path(args.to).expanduser()
    _, data, path = load_batch(folder)
    entries = (data or {}).get("prints") or []
    if not entries:
        print(f"No prints in {path}.")
        return 1
    originals = None
    if args.originals:
        batch_id = str(data.get("batch") or folder.resolve().name)
        if batch_id in (".", "..") or "/" in batch_id:
            print(f"batch id {batch_id!r} cannot name a folder")
            return 1
        originals = Path(args.originals).expanduser() / batch_id
    # Nothing may be written into the scans, and originals are not archive photos.
    if root.resolve().is_relative_to(folder.resolve()) or (originals and any(
            originals.resolve().is_relative_to(p.resolve()) for p in (folder, root))):
        print("--to and --originals must be outside the batch folder, "
              "and --originals outside --to")
        return 1
    names, relations, people_file = {}, {}, people_path(args)
    if people_file:
        _, people, problems = load_people(people_file)
        if problems:
            print("\n".join(problems))
            return 1
        names = {p["id"]: p["name"] for p in people["people"]}
        relations = {p["id"]: p.get("relation", "") for p in people["people"]}
    if args.apply and not shutil.which("exiftool"):
        print("exiftool is not installed")
        return 1
    job = {"folder": folder, "root": root, "originals": originals, "batch": data,
           "names": names, "relations": relations, "apply": args.apply}

    by_id = {}
    for entry in entries:
        by_id.setdefault(str(entry.get("id")), []).append(entry)
    wanted = list(dict.fromkeys(args.photo or by_id))
    single = len(wanted) == 1
    skipped, failed, backs, folders = [], [], 0, {}
    for photo in wanted:
        found = by_id.get(photo, [])
        if len(found) == 1 and found[0].get("reviewed") is not True:
            skipped.append(photo)
            continue
        try:
            if len(found) != 1:
                raise ValueError(f"needs one entry in {path}, found {len(found)}")
            outputs, notes = archive_print(archive, job, found[0], photo)
        except Exception as err:  # one bad print must not stop the others
            failed.append(photo)
            for problem in err.args if isinstance(err, ValueError) else [err]:
                print(f"{photo}: problem: {problem}")
            continue
        backs += len(outputs) - 1
        where = outputs[0][3].parent.relative_to(root).as_posix()
        folders[where] = folders.get(where, 0) + 1
        for note in notes:
            print(f"{photo}: {note}")
        for doubt in found[0].get("needs_check") or []:
            print(f"{photo}: needs check: {doubt}")
        if single:
            for scan, _, tags, target in outputs:
                print(f"{scan} -> {target}\n{json.dumps(tags, ensure_ascii=False, indent=2)}")

    for where, count in sorted(folders.items()):
        print(f"{root / where}: {count} photos")
    if skipped:
        print(f"Skipped, not reviewed ({len(skipped)}): {', '.join(skipped)}")
    done = sum(folders.values())
    print(f"{done} photos and {backs} backs {'archived' if args.apply else 'ready'}, "
          f"{len(skipped)} skipped, {len(failed)} with problems"
          + (f" ({', '.join(failed)})" if failed else ""))

    data_ok = True
    if originals and args.apply:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        for source in filter(None, [path, people_file]):
            try:
                archive.copy_verified(source, originals / source.name, keep_old=stamp)
            except OSError as err:
                print(f"{source.name}: problem: {err}")
                data_ok = False
    if not args.apply:
        print("\nDry run: nothing written. Add --apply to write it.")
    return 0 if data_ok and not failed else 1


def cmd_review_local(args):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import review_local

    folder = Path(args.folder).expanduser()
    if not (folder / "batch.yaml").is_file():
        print(f"No batch.yaml in {folder}.")
        return 1
    people_file = people_path(args)
    try:
        session = review_local.Session(folder, people_file, sys.modules[__name__])
    except review_local.Rejected as err:
        print(err)
        return 1
    print(f"People list: {people_file}" if people_file else NO_PEOPLE_LIST)
    review_local.serve(session, args.port, not args.no_open)
    return 0


IMMICH_KEY_FILE = Path("~/.config/photopipe/immich-key")


def cmd_immich(args):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import immich

    root = Path(args.archive).expanduser()
    key_file = Path(args.key_file).expanduser()
    names = [args.photo, args.photo + "-dorso"] if args.photo else ["*"]
    photos = sorted({p for name in names for p in root.rglob(name + ".jpg")})
    if not args.url or not key_file.is_file() or not photos:
        print("Needs --url (or PHOTOPIPE_IMMICH_URL), the API key in "
              f"{key_file}, and at least one finished photo in {root}")
        return 1
    call, failed = immich.connect(args.url, key_file.read_text().strip()), 0
    try:
        people = immich.all_people(call)
        for photo in photos:
            relative = photo.relative_to(root)
            origin, regions, archive_only = immich.read_facts(photo)
            if photo.stem.endswith("-dorso"):
                regions = []  # there are no faces to name on the back of a print
            lines, ok = immich.sync_photo(
                call, f"{args.mount.rstrip('/')}/{relative.as_posix()}",
                immich.album_names(relative, origin), regions, people, args.apply,
                archive_only)
            failed += not ok
            print("\n  ".join([str(relative), *lines]))
    except (RuntimeError, OSError) as err:
        print(f"Immich: {err}")
        return 1
    if not args.apply:
        print("\nDry run: nothing changed in Immich. Add --apply to do it.")
    return 1 if failed else 0


# ---------------------------------------------------------------- scan

def build_scan_command(device, folder, start=1):
    """The scanimage command for one batch. Settings are in PROJECT.md.

    No blank-page skipping on purpose: it breaks the front/back pairing.
    """
    return ["scanimage", "-d", device,
            "--source", "ADF", "--duplex=yes", "--mode", "Color",
            "--resolution", "600", "--scan-area", "Auto Detect",
            "--double-feed-detection", "Thin",
            "--format=jpeg", f"--batch={Path(folder) / 'page_%04d.jpg'}",
            f"--batch-start={start}", "--batch-print"]


def check_scanned_pages(folder, pages, mixed_sizes=False):
    """Warnings about pages that look like a feeder misfeed.

    An all-black page, or a page whose size is far from the median one, is
    reported. Nothing is moved or changed. Prints differ in size, so a size
    outlier is only a reason to look, not proof.
    """
    warnings, sizes = [], {}
    for name in pages:
        with Image.open(Path(folder) / name) as im:
            sizes[name] = im.width * im.height
            mean = float(lum(load_small(Path(folder) / name, 200)).mean())
        if mean < DARK_PAGE_MEAN:
            warnings.append(f"{name} is almost black (brightness {mean:.3f}): "
                            "probably a misfeed. Look at it before pairing.")
    median = float(np.median(list(sizes.values())))
    for name, px in ({} if mixed_sizes else sizes).items():
        if abs(px - median) > SIZE_OUTLIER * median:
            warnings.append(f"{name} is {px / median:.1f}x the usual size: "
                            "check it before pairing.")
    return warnings


def cmd_scan(args):
    folder = Path(args.folder)
    device = args.device or os.environ.get("PHOTOPIPE_SCANNER")
    if not device:
        print("No scanner device. Pass --device or set PHOTOPIPE_SCANNER "
              "(see `scanimage -L`).")
        return 1
    existing = list(folder.iterdir()) if folder.is_dir() else []
    if any(PAGE_RE.match(p.name) for p in existing) or (
            not args.add and any(PAIR_RE.match(p.name) for p in existing)):
        print(f"{folder} already has scans. Use a new folder for a new batch, or "
              "pair the loose pages and use --add; nothing was scanned.")
        return 1
    if args.add and not any(PAIR_RE.match(p.name) for p in existing):
        print(f"{folder} has no paired scans, so there is nothing to add to; "
              "nothing was scanned.")
        return 1
    done = len({m.group(1) for p in existing if (m := PAIR_RE.match(p.name))})
    cmd = build_scan_command(device, folder, start=2 * done + 1)
    print("Command:", " ".join(cmd))
    if args.prints:
        print(f"Expecting {args.prints} prints = {2 * args.prints} pages.")
    if not args.apply:
        print("\nDry run. Load the feeder, then add --apply to scan.")
        return 0
    if not shutil.which("scanimage"):
        print("scanimage not found. Install the sane-backends tools.")
        return 1
    created = not folder.exists()
    folder.mkdir(parents=True, exist_ok=True)
    # "Document feeder out of documents" at the end of a batch is normal and
    # exits 0, so any non-zero code is a real failure.
    result = subprocess.run(cmd, check=False)  # noqa: S603
    pages = sorted(p.name for p in folder.iterdir() if PAGE_RE.match(p.name))
    if created and not pages:
        folder.rmdir()  # the device never opened: leave no empty folder behind
    if result.returncode != 0:
        print(f"scanimage failed with exit code {result.returncode}.")
        return 1
    if not pages:
        print("scanimage finished but wrote no pages. Is the feeder loaded?")
        return 1
    for warning in check_scanned_pages(folder, pages, args.mixed_sizes):
        print("WARNING:", warning)
    if args.prints and len(pages) != 2 * args.prints:
        print(f"Expected {2 * args.prints} pages for {args.prints} prints but got "
              f"{len(pages)}: a print was missed or fed twice. Look at the new pages "
              "before pairing.")
        return 1
    print(f"\nScanned {len(pages)} pages into {folder}. Next: pair {folder}")
    return 0


# ---------------------------------------------------------------- color

COLOR_DEFAULT = {"r": 1.0, "g": 1.0, "b": 1.0, "gamma": 1.0, "red_desat": 0.0}
COLOR_AXES = ("warmth", "tint", "red", "gamma")
COLOR_STEP = 0.06  # default size of one step between variants
COLOR_THUMB = 700  # px, long side of one variant on a trial image
RED_HUE_WIDTH = 40  # PIL hue units (0..255) around red/magenta that are desaturated


def read_recipe(path, pick=None):
    """A recipe from a JSON file: one recipe, or a trial file with A/B/C and `pick`."""
    data = json.loads(Path(path).read_text())
    if pick:
        data = data[pick.upper()]
    unknown = set(data) - set(COLOR_DEFAULT)
    if unknown:
        raise ValueError(f"unknown recipe fields: {sorted(unknown)}")
    return {**COLOR_DEFAULT, **{k: float(v) for k, v in data.items()}}


def apply_recipe(im, recipe):
    """Return a color-corrected copy. Per-channel gains, gamma, and a separate
    desaturation of red and magenta hues (never mixed into the white balance)."""
    a = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    a = np.clip(a * np.array([recipe["r"], recipe["g"], recipe["b"]], dtype=np.float32), 0, 1)
    if recipe["gamma"] != 1.0:
        a = a ** (1.0 / recipe["gamma"])
    out = Image.fromarray((a * 255 + 0.5).astype(np.uint8))
    if recipe["red_desat"]:
        hsv = np.asarray(out.convert("HSV")).copy()
        hue = hsv[..., 0].astype(np.float32)
        dist = np.minimum(hue, 255 - hue)  # distance from red, wrapping around
        weight = np.clip(1 - dist / RED_HUE_WIDTH, 0, 1)
        hsv[..., 1] = (hsv[..., 1] * (1 - recipe["red_desat"] * weight)).astype(np.uint8)
        out = Image.fromarray(hsv, "HSV").convert("RGB")
    return out


def vary_recipe(base, axis, step):
    """Three recipes A, B, C around `base`: one step down, the base, one step up."""
    out = {}
    for letter, k in zip("ABC", (-1, 0, 1), strict=True):
        r = dict(base)
        if axis == "warmth":  # red up and blue down is warmer
            r["r"], r["b"] = base["r"] * (1 + k * step), base["b"] * (1 - k * step)
        elif axis == "tint":  # green up is greener, down is magenta
            r["g"] = base["g"] * (1 + k * step)
        elif axis == "red":  # less red and magenta saturation going up
            r["red_desat"] = min(1.0, max(0.0, base["red_desat"] + k * step))
        else:
            r["gamma"] = base["gamma"] * (1 + k * step)
        out[letter] = {key: round(v, 4) for key, v in r.items()}
    return out


def label_image(im, text):
    from PIL import ImageDraw
    im = im.copy()
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 0, 40, 30), fill=(0, 0, 0))
    draw.text((12, 8), text, fill=(255, 255, 255))
    return im


def cmd_color_trial(args):
    folder = Path(args.folder)
    front = folder / f"{args.photo}_front.jpg"
    if not front.exists():
        print(f"No {front.name} in {folder}.")
        return 1
    _yaml, data, _ = load_batch(folder)
    entry = next((e for e in (data or {}).get("prints") or []
                  if str(e["id"]) == args.photo), {})
    base = dict(COLOR_DEFAULT)
    if args.around:
        try:
            base = read_recipe(args.around, args.pick)
        except (OSError, ValueError, KeyError) as err:
            print(f"Cannot read the recipe: {err}")
            return 1
    variants = vary_recipe(base, args.axis, args.step)
    # Always the upright print, so any region the owner points at is where they see it.
    small = rotate_upright(load_small(front, COLOR_THUMB), entry_rotation(entry))
    tiles = [label_image(apply_recipe(small, rec), letter) for letter, rec in variants.items()]
    sheet = Image.new("RGB", (sum(t.width for t in tiles) + 8 * (len(tiles) - 1), small.height),
                      (255, 255, 255))
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 0))
        x += t.width + 8
    out = folder / "working" / "color"
    out.mkdir(parents=True, exist_ok=True)
    n = 1 + max([int(m.group(1)) for p in out.glob("trial_*.json")
                 if (m := re.match(r"trial_(\d+)\.json$", p.name))] or [0])
    sheet.save(out / f"trial_{n:02d}.jpg", quality=90)
    (out / f"trial_{n:02d}.json").write_text(json.dumps(variants, indent=1))
    for letter, rec in variants.items():
        print(f"{letter}: {json.dumps(rec)}")
    print(f"\nWrote {out / f'trial_{n:02d}.jpg'} and {out / f'trial_{n:02d}.json'}. "
          "For the next round: --around that json --pick <letter>. Scans untouched.")
    return 0


def cmd_color_apply(args):
    folder = Path(args.folder)
    try:
        recipe = read_recipe(args.recipe, args.pick)
    except (OSError, ValueError, KeyError) as err:
        print(f"Cannot read the recipe: {err}")
        return 1
    _yaml, data, path = load_batch(folder)
    if data is None or not data.get("prints"):
        print(f"No prints in {path}. Write batch.yaml first (see the skill).")
        return 1
    wanted = {i.strip() for i in args.prints.split(",")} if args.prints else None
    todo = [e for e in data["prints"]
            if (wanted is None or str(e["id"]) in wanted)
            and (folder / f"{e['id']}_front.jpg").exists()]
    ids = [str(e["id"]) for e in todo]
    print(f"Recipe {json.dumps(recipe)} on {len(todo)} fronts: {', '.join(ids)}")
    if wanted and wanted - set(ids):
        print(f"Not found: {', '.join(sorted(wanted - set(ids)))}")
        return 1
    if not args.apply:
        print("\nDry run. Add --apply to write corrected copies into working/color/.")
        return 0
    out = folder / "working" / "color"
    out.mkdir(parents=True, exist_ok=True)
    pairs = []
    for entry in todo:
        src = folder / f"{entry['id']}_front.jpg"
        with Image.open(src) as im:
            dpi = im.info.get("dpi")
            fixed = apply_recipe(im, recipe)
        kwargs = {"dpi": dpi} if dpi else {}
        fixed.save(out / f"{entry['id']}_front.jpg", quality=95, **kwargs)
        rot = entry_rotation(entry)
        pairs.append((rotate_upright(load_small(src, 300), rot),
                      rotate_upright(load_small(out / f"{entry['id']}_front.jpg", 300), rot)))
    (out / "recipe.json").write_text(json.dumps(recipe, indent=1))
    per = 6  # print pairs per contact sheet row group
    for n, i in enumerate(range(0, len(pairs), per), 1):
        group = pairs[i:i + per]
        cell = 300
        sheet = Image.new("RGB", (2 * cell + 8, (cell + 8) * len(group)), (255, 255, 255))
        for row, (orig, fixed) in enumerate(group):
            sheet.paste(orig, (0, row * (cell + 8)))
            sheet.paste(fixed, (cell + 8, row * (cell + 8)))
        sheet.save(out / f"contact_{n:02d}.jpg", quality=85)
    print(f"\nWrote {len(todo)} corrected fronts and contact sheets (original left, corrected "
          f"right) into {out}. `cards` now shows the corrected front. Scans untouched.")
    return 0


# ---------------------------------------------------------------- tone


def channel_image(im, channel):
    """One gray image from an RGB image: luma (default) or a single channel."""
    if channel == "luma":
        return im.convert("L")
    return im.getchannel({"red": "R", "green": "G", "blue": "B"}[channel])


def tone_levels(gray, low_pct, high_pct, to_mid=False):
    """Black point, white point and gamma for an 8-bit gray array.

    The points are percentiles, so a few specks of dust or a bright edge do
    not set them. With to_mid the gamma moves the median of the stretched
    picture to mid-gray, within TONE_GAMMA_RANGE.
    """
    lo, hi = (float(v) for v in np.percentile(gray, [low_pct, high_pct]))
    gamma = 1.0
    if to_mid and hi - lo >= 1:
        m = (float(np.median(gray)) - lo) / (hi - lo)
        if 0.0 < m < 1.0:
            gamma = float(np.clip(np.log(0.5) / np.log(m), *TONE_GAMMA_RANGE))
    return lo, hi, gamma


def levels_lut(lo, hi, gamma):
    """A 256-entry table: stretch lo..hi to 0..255, then apply gamma."""
    if hi - lo < 1:
        return list(range(256))
    x = np.clip((np.arange(256) - lo) / (hi - lo), 0.0, 1.0) ** gamma
    return [int(v) for v in np.rint(x * 255)]


def clipped(gray):
    """Fractions of pixels at or beyond the white and black clip levels."""
    return float((gray >= CLIP_WHITE).mean()), float((gray <= CLIP_BLACK).mean())


def analyse_tone(path, channel):
    small = channel_image(load_small(path, TONE_LONG_SIDE), channel)
    gray = np.asarray(small)
    white, black = clipped(gray)
    rgb = np.asarray(load_small(path, TONE_LONG_SIDE), np.float32) / 255.0
    core = center(rgb[..., 0] - rgb[..., 2])
    tint = float(core.mean())
    levels = {
        name: tone_levels(gray, lo, hi, mid) for name, (lo, hi, mid) in TONE_CANDIDATES.items()
    }
    lo, hi, _ = levels["mild"]
    issues = [name for name, bad in (("dark", black > TONE_DARK),
                                     ("bright", white > TONE_BRIGHT),
                                     ("flat", hi - lo < TONE_FLAT)) if bad]
    return dict(file=path.name, channel=channel, white=white, black=black,
                tint=tint, levels=levels, issue=",".join(issues))


def cmd_tone(args):
    folder = Path(args.folder)
    fronts = sorted(
        p for p in folder.iterdir() if (m := PAIR_RE.match(p.name)) and m.group(2) == "front"
    )
    if not fronts:
        print(f"No NNNN_front.jpg in {folder}. Run 'pair --apply' first.")
        return 1
    rows = []
    for path in fronts:
        info = analyse_tone(path, args.channel)
        rows.append(info)
        lo, hi, _ = info["levels"]["mild"]
        print(
            f"{info['file']}  {args.channel}  black point {lo:.0f}  white point {hi:.0f}  "
            f"white-clipped {info['white']:.1%}  black-clipped {info['black']:.1%}  "
            f"tint {info['tint']:+.3f}{'  TINTED' if info['tint'] > TINT_FLAG else ''}"
            f"{'  CHOOSE (' + info['issue'] + ')' if info['issue'] else ''}"
        )
        if info["white"] > CLIP_WARN:
            print(
                "    Highlights are blown out. Levels cannot bring that detail back; "
                "a rescan with less exposure can."
            )
    chosen = [r for r in rows if r["issue"] or args.all]
    if not args.apply:
        print(
            f"\nDry run: {len(fronts)} fronts, {len(chosen)} need a choice. Add --apply to "
            f"write {len(TONE_CANDIDATES)} candidates for each of them into "
            f"{folder / 'working'}."
        )
        return 0

    out = folder / "working"
    out.mkdir(exist_ok=True)
    with (out / "tone_params.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "channel", "candidate", "black_point", "white_point", "gamma",
                    "tint", "issue"])
        for path, info in zip(fronts, rows, strict=True):
            if info not in chosen:
                continue
            with Image.open(path) as im:
                gray = channel_image(im.convert("RGB"), args.channel)
            for name, (lo, hi, gamma) in info["levels"].items():
                fixed = gray.point(levels_lut(lo, hi, gamma))
                fixed.save(out / f"{path.stem}_{name}.jpg", quality=95)
                w.writerow(
                    [path.name, args.channel, name, f"{lo:.1f}", f"{hi:.1f}", f"{gamma:.3f}",
                     f"{info['tint']:.3f}", info["issue"]]
                )
    print(
        f"\nWrote {len(chosen) * len(TONE_CANDIDATES)} candidates for {len(chosen)} fronts "
        f"and tone_params.csv "
        f"into {out}. The scans are untouched."
    )
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pair")
    p.add_argument("folder")
    p.add_argument("--apply", action="store_true")
    p.set_defaults(fn=cmd_pair)
    c = sub.add_parser("classify")
    c.add_argument("folder")
    c.add_argument("--debug", help="write overlay images to this folder")
    c.set_defaults(fn=cmd_classify)
    r = sub.add_parser("review")
    r.add_argument("folder")
    r.set_defaults(fn=cmd_review)
    rl = sub.add_parser("review-local",
                        help="review in the browser; every change is saved into batch.yaml")
    rl.add_argument("folder")
    rl.add_argument("--people", help=PEOPLE_HELP)
    rl.add_argument("--port", type=int, help="default: 8765, or a free one if it is busy")
    rl.add_argument("--no-open", action="store_true", help="do not open the browser")
    rl.set_defaults(fn=cmd_review_local)
    cd = sub.add_parser("cards")
    cd.add_argument("folder")
    cd.add_argument("--people", help=PEOPLE_HELP)
    cd.add_argument("--lang", choices=sorted(AGE_FLAG), default="en",
                    help="language of the notes `cards` writes itself (default %(default)s)")
    cd.set_defaults(fn=cmd_cards)
    ar = sub.add_parser("apply-review")
    ar.add_argument("folder")
    ar.add_argument("--edits", required=True, help="JSON file of card id to edited fields")
    ar.add_argument("--people", help=PEOPLE_HELP)
    ar.set_defaults(fn=cmd_apply_review)
    pe = sub.add_parser("people", help="look up, add and extend the private people list")
    pe_sub = pe.add_subparsers(dest="action", required=True)
    pm = pe_sub.add_parser("match", help="how a written name fits the list")
    pm.add_argument("name")
    pa = pe_sub.add_parser("add", help="add a person; prints the new id")
    pa.add_argument("--name", required=True)
    pa.add_argument("--born", default="")
    pa.add_argument("--alias", action="append", default=[])
    pa.add_argument("--note", default="")
    pa.add_argument("--force", action="store_true",
                    help="add even if the name is already listed (another person, same name)")
    pl = pe_sub.add_parser("alias", help="record other ways a listed person is written")
    pl.add_argument("id")
    pl.add_argument("spelling", nargs="+")
    for each in (pm, pa, pl):
        each.add_argument("--batch", help=f"a batch folder: use the {PEOPLE_FILE} found above it")
        each.add_argument("--people", help=PEOPLE_HELP)
    pe.set_defaults(fn=cmd_people)
    ro = sub.add_parser("rotate")
    ro.add_argument("folder")
    ro.add_argument("--redo", action="store_true",
                    help="replace earlier guesses (a value the owner set is always kept)")
    ro.add_argument("--apply", action="store_true")
    ro.set_defaults(fn=cmd_rotate)
    av = sub.add_parser("archive")
    av.add_argument("folder")
    av.add_argument("--photo", action="append",
                    help="print id, for example 0009; repeatable (default: every print)")
    av.add_argument("--to", required=True, help="archive folder")
    av.add_argument("--originals",
                    help="also copy the scans untouched into <folder>/<batch id>/")
    av.add_argument("--people", help=PEOPLE_HELP)
    av.add_argument("--apply", action="store_true")
    av.set_defaults(fn=cmd_archive)
    im = sub.add_parser("immich")
    im.add_argument("archive", help="archive folder, as seen from this computer")
    im.add_argument("--photo", help="one finished photo, for example b014-0007 (default: all)")
    im.add_argument("--mount", required=True, help="the archive folder as Immich sees it")
    im.add_argument("--url", default=os.environ.get("PHOTOPIPE_IMMICH_URL"))
    im.add_argument("--key-file", default=str(IMMICH_KEY_FILE))
    im.add_argument("--apply", action="store_true")
    im.set_defaults(fn=cmd_immich)
    sc = sub.add_parser("scan")
    sc.add_argument("folder", help="new batch folder, e.g. Raw/b001")
    sc.add_argument("--device", help="scanimage device name")
    sc.add_argument("--add", action="store_true",
                    help="scan more prints into a batch that is already paired")
    sc.add_argument("--prints", type=int,
                    help="how many prints are in the feeder; the scan fails if the "
                         "page count is not twice this")
    sc.add_argument("--mixed-sizes", action="store_true",
                    help="prints differ in size: skip the size-outlier warning")
    sc.add_argument("--apply", action="store_true")
    sc.set_defaults(fn=cmd_scan)
    t = sub.add_parser("tone")
    t.add_argument("folder")
    t.add_argument("--channel", choices=TONE_CHANNELS, default="luma",
                   help="gray source: luma (default) or one color channel")
    t.add_argument("--all", action="store_true",
                   help="write candidates for every front, not only the unclear ones")
    t.add_argument("--apply", action="store_true")
    t.set_defaults(fn=cmd_tone)
    ct = sub.add_parser("color-trial")
    ct.add_argument("folder")
    ct.add_argument("--photo", required=True, help="print id, for example 0009")
    ct.add_argument("--around", help="recipe JSON (or an earlier trial JSON with --pick)")
    ct.add_argument("--pick", help="letter A, B or C of a trial JSON")
    ct.add_argument("--axis", choices=COLOR_AXES, default="warmth")
    ct.add_argument("--step", type=float, default=COLOR_STEP,
                    help="size of one step between variants (default %(default)s)")
    ct.set_defaults(fn=cmd_color_trial)
    ca = sub.add_parser("color-apply")
    ca.add_argument("folder")
    ca.add_argument("--recipe", required=True, help="recipe JSON (or a trial JSON with --pick)")
    ca.add_argument("--pick", help="letter A, B or C of a trial JSON")
    ca.add_argument("--prints", help="comma-separated print ids (default: every front)")
    ca.add_argument("--apply", action="store_true")
    ca.set_defaults(fn=cmd_color_apply)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
