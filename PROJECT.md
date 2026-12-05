# photopipe project

## North star

Every selected print becomes one upright JPEG, filed under `year/event`, with its
date and the text from its back. The original scans are kept untouched. Color
correction is a bonus.

These are defaults. Change one only with a reason written next to it. A print that
is scanned, dated and filed counts as done even if its color is not fixed.

Changed 2026-12-04: the target is a folder tree, not the photo library (Immich).
Reason: the owner browses by folder, and the library import can wait. The import is
still planned and comes after filing.

## Rules

1. Originals are never modified, and nothing is deleted. Everything else can be
   rebuilt from them.
2. Work in batches of about 50 prints. A batch is one scanning session. It is not a
   physical box and says nothing about where the prints came from. A batch is
   finished only when its prints are filed, and the next batch does not start before
   that.
3. Text is copied as written, and doubts are flagged in `needs_check`. Nothing is
   fixed silently.
4. A date has a value, a precision, a source and, when useful, a note with the
   evidence. Sources, from strongest to weakest:
   - `back`: written on the back.
   - `imprint`: printed on the photo. A printed date is a claim, because cameras
     were often set wrong. Flag it when it disagrees with the other prints in its
     batch.
   - `owner`: the owner looked at the print and decided.
   - `batch`: taken from the batch note. Flag it if the picture contradicts it.
   - `inferred`: Claude's suggestion from the picture (clothes, cars, film look).
     Always flagged in `needs_check` until the owner confirms it.

   Precision is `day`, `month`, `year` or `decade`. No source gives a date means the
   date stays empty.
5. Do not build what the photo library already does. No custom database, no face
   tagging.
6. After batch 1, decide whether to scale up, based on the minutes and tokens that
   one batch took.

## How a batch goes through

Who does it: **you** (the owner), **auto** (the tool), **Claude**.

1. **Choose** (you). Pick about 50 prints. Optionally write the batch note: era, place, event,
   origin (free text, a box number if there is one), and a default tone (`color` or
   `bw`).
2. **Scan** (you load the feeder, then auto). `photopipe.py scan` wraps `scanimage`
   into `Raw/<batch>/`. Settings: 600 dpi, Color, Auto Detect, duplex, JPEG,
   double-feed detection Thin, no blank-page skipping (it breaks the pairing). Feed
   the prints with the top edge down. Always Color, also for black-and-white prints
   (see Dropped ideas).
3. **Pair** (auto). `photopipe.py pair --apply`. The scanner sends the back first,
   then the front. The script decides which side is the photo and names the files.
   Planned naming: `b014-p007-f` and `b014-p007-b` (batch, print, side).
4. **Classify** (auto, you spot-check). `photopipe.py classify`. Each back is
   `blank`, `marked` or `review`. Blank backs get moved into a subfolder, not
   deleted. Spot-check some of the blank pile, because faint pencil can look like
   dirt.
5. **Read** (Claude). Claude reads the marked and review backs from the images, with
   no OCR, and writes `batch.yaml` with one entry per print: `back_text`, `date`
   (value, precision, source, note), `event`, `tone`, `read_by` and `needs_check`.
   Claude also proposes a date, event and tone for each print, using the back, any
   printed date, the batch note and the picture. Names and places come from a
   private `transcription-guide.md` outside this repo.
6. **Review** (you). Go through `batch.yaml`, mostly the `needs_check` items. Fix
   the readings, confirm or correct dates, name the events. A review page with
   thumbnails that enlarge is planned for later.
7. **Fix the image** (partly built). Rotation, and color on copies. Color prints
   get a per-channel levels stretch, tuned on real prints (not built). For black and
   white, `photopipe.py tone` is built: it analyses a small copy, then writes three
   gray candidates (`mild`, `strong`, `mid`) into `working/` and you pick one. It
   uses luma unless you pass `--channel`, and it only does global levels and gamma,
   so a local problem such as one washed-out corner stays. `tone: bw-keep-tint` only
   rotates and adjusts contrast (not built).
8. **File** (auto, not built). The finished JPEG goes to `<year>/<event>/`, with the
   exact date and the transcription in a sidecar next to it. Only the best known
   precision names the folder: `1987/`, or `1960s/` when only the decade is known.
   Dates that are unknown go to `undated/`, and a dated print without an event goes
   to `<year>/general/`. Placement happens once, after review. Filenames keep the
   stable id, `b014-p007.jpg`.

The batch and its sidecars are plain YAML, edited by hand in step 6. Dates are
quoted, so `1987` and `1980s` stay text.

## Date imprints on fronts (optional, per batch)

From about the 1990s some prints have a yellow or orange date printed on the photo,
usually in a bottom corner.

- `read-imprints: off` is the default. The fronts are not examined.
- `read-imprints: auto` goes in the batch note. The script looks in the four corners
  of every front for a yellow or orange patch, and only those crops are read.
- A calibration print scanned first can show the script the imprint color for that
  batch. It is optional.
- Copy the date as printed. If day and month could be swapped, flag it.

## Dropped ideas

- `tesseract` as an automatic reader. On test stamps it got phone and street digits
  wrong with no warning.
- A list of known stamps to repair faded ones. Revisit after the first batch, if the
  same stamps keep coming back.
- One calibration picture deciding whether a batch has imprints. A camera's date
  option was on for some rolls only.
- Scanning black-and-white prints in Gray mode. Old prints are yellowed or toned, so
  Color keeps the information and the gray conversion can be chosen per print
  afterwards. Gray applies to the backs too, and classify needs the color channels.
  Only the file size would improve. Revisit as an opt-in for all-B&W batches if a test
  on a real print says it is worth it.
- Date folders as a generated view over a batch-based store. The folders are the
  real store, and the owner prefers that.

## Not built yet

Batch note and `batch.yaml` (the skill and tool still use `box` and `notes.csv`),
the print naming above, rotation, the color fix, the `bw-keep-tint` tone, reading
`tone` from `batch.yaml`, local repairs (a washed-out area), crop-to-the-writing for
reading, imprint detection, the filing step, the review page, and the library import.

## Open decisions

- How files get into the library (external library or upload), and what the folder
  tree must look like for it. A file that moves after import is a new file there, so
  filing comes first.
- How the library shows a year-only date. Test with one file.
- Whether the scanner leaves a date in the scan file. The library could show the
  scan date for undated prints. Test with one scan.
- Whether the color fix looks good enough, judged on test prints.
- Where the originals live and how they are backed up.
- Whether a decade-precision date is stored as a year placeholder or only in the
  description and a keyword.
- Event names: free text, reused across years (`house`, `wedding`). Whether to keep
  a list so they stay consistent.
