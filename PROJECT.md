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
   - `batch`: taken from the batch note, only when the note names a precise date for
     every print. A rough era or a long span is context, not a date: leave the date
     empty and let the owner set it in the review.
   - `inferred`: Claude's suggestion from the picture (clothes, cars, film look).
     Always flagged in `needs_check` until the owner confirms it.

   Precision is `day`, `month`, `year` or `decade`. No source gives a date means the
   date stays empty.

   `date_bound` says how firm the value is: `exact` (default), `circa`, `not-after`
   ("or earlier") or `not-before`. Reason: the owner often knows only "about 1975"
   or "no later than 1980", and a decade cannot say that.
5. Do not build what the photo library already does. No custom database, no face
   tagging.
6. After batch 1, decide whether to scale up, based on the minutes and tokens that
   one batch took.

## How a batch goes through

The steps live in one place: `.claude/skills/photopipe-batch/SKILL.md`. This file keeps
the rules and the reasons behind them. The order is: batch note, scan, pair, classify,
read and propose, review, tone and image fixes, file.

Reasons that are easy to lose:

- Always scan in Color, also black-and-white prints. Old prints are yellowed or toned,
  so Color keeps the information and the gray conversion is chosen per print later.
  Blank-page skipping is off because it breaks the front/back pairing.
- Which side comes first from the feeder varies, so `pair` decides the photo side from
  the pictures, not from the order.
- Claude reads the backs from the images, with no OCR (see Dropped ideas), and
  proposes the date, event and tone. The owner reviews. Names and places come from a
  private `transcription-guide.md` outside this repo.
- Tone: `tone` only does global levels and gamma, so a local problem such as one
  washed-out corner stays. Color prints get a per-channel levels stretch tuned on
  real prints with the owner, in rounds of 3 variants (see `docs/color-tuning.md`).
  The method is written; the `color-trial` command is not built.
- Filing happens once, after review. The finished JPEG goes to `<year>/<event>/`
  with the exact date and the transcription in a sidecar. Only the best known
  precision names the folder: `1987/`, or `1960s/` when only the decade is known.
  Unknown dates go to `undated/`, a dated print without an event to
  `<year>/general/`. Filenames keep the stable id, `b014-p007.jpg`.
- The batch and its sidecars are plain YAML. Dates are quoted, so `1987` and `1980s`
  stay text.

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

Reading and writing `batch.yaml` in the tool (the skill writes it by hand today),
the print naming above, turning the finished JPEG upright when filing (only the small review copies are turned today), the `color-trial` command, the `bw-keep-tint` tone, reading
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
