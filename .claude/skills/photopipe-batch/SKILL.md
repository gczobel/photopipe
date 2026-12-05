---
name: photopipe-batch
description: Run one batch of old prints through photopipe: batch note, scan, pair, classify, then read the backs into batch.yaml with proposed dates, events and tone. Use when the user wants to scan or process a batch (or box) of prints, digitise prints, or read the writing on the backs. Stops for the steps only a human can do.
---

# Run one batch through photopipe

Read `PROJECT.md` first. It holds the rules and the reasons. This skill only
sequences the work and says where to stop. A batch is about 50 prints scanned in one
session. It is not a physical box.

## Configuration, never hard-coded

Nothing private lives in this repo. Take locations from the user or the environment:

- **Batch folder**: where the scans go, for example `<private-root>/Raw/<batch>/`.
  Ask the user for it if you do not already know it. Never invent a path.
- **Scanner**: `PHOTOPIPE_SCANNER` or `--device`. `scanimage -L` lists devices.
- **Transcription guide** (optional): a private file with names, places and spelling
  conventions. Ask the user where it is. Read it for context. Never copy any of its
  contents into this repo, a commit, an issue or a PR.

Run commands as `python3 -I photopipe.py <command> <folder>`.

## Steps

0. **Batch note** (optional, ask first).
   Ask the user, in one message, for any of: the batch id (default: next number), the
   rough era, place, event, the origin in free text (a box number if they have one),
   whether the whole batch is black and white (`default_tone: bw`, otherwise
   `color`), and whether fronts carry printed date imprints (`read-imprints: auto`,
   default off). Every item can be skipped. Write the answers at the top of
   `batch.yaml` in the batch folder (format below). Never ask for family names here.

1. **Scan** (a human loads the feeder).
   Ask the user to switch the scanner on and load the feeder. Never scan before they
   say it is loaded. Prints go in with the top edge down. Always scan in Color, also
   for black-and-white prints. The tone is handled later.
   Run `scan <batch>` and show the dry run. After they confirm, run it with `--apply`.
   "Document feeder out of documents" at the end is normal.

2. **Pair.**
   Run `pair <batch>` (dry run) and show the result. If it says STOPPED, report the
   reasons and stop. Do not work around them. Add `--apply` only for a clean dry run.
   `pair --apply` is the only step that renames raw scans. Until the planned naming
   (`b014-p007-f`) is built, ids are the numbers `pair` writes.

3. **Classify.**
   Run `classify <batch>`. Report how many backs are `blank`, `marked` and `review`.
   Blank backs go into a subfolder and are never deleted. Ask the user to spot-check
   some of them, because faint pencil can look like dirt.

4. **Read the backs and propose.**
   Look at each `marked` and `review` back image yourself. Do not use OCR. Add one
   entry per print to `batch.yaml`. Prints with a blank back get an entry too, so the
   user can still give them a date and event. For those, look at the front only.

   - Copy text exactly as written. Do not correct, translate or complete it.
   - Flag every doubt in `needs_check` (illegible word, guessed letter, unclear
     abbreviation, possible name). Nothing is fixed silently.
   - `read_by` says who read it, for example `claude`.
   - Dates follow rule 4 in `PROJECT.md`. Give the value, the precision (`day`,
     `month`, `year`, `decade`), the source and a note with the evidence. Sources:
     `back`, `imprint`, `owner`, `batch`, `inferred`. A date you work out from the
     picture is `inferred`, and an `inferred` or `batch` date is always listed in
     `needs_check`. If no source gives a date, leave it empty. Never present a guess
     as read from the back.
   - A printed date is a claim. If it disagrees with the other prints in the batch,
     flag it. If day and month could be swapped, flag it. Copy the date as printed.
   - Front imprints are read only when the batch note has `read-imprints: auto`.
   - `event`: a short plain name, reused across years (`house`, `wedding`). Take it
     from the back or the batch note. If you only guess it from the picture, say so in
     `event_note` and list it in `needs_check`. Leave it empty rather than invent one.
   - `tone`: `color`, `bw` or `bw-keep-tint`. Propose `bw` for a print with almost no
     color. List sepia and strongly yellowed prints in `needs_check`, because the user
     chooses whether the tint stays. When unset, the batch `default_tone` applies.

5. **Tone check** (optional, only for black-and-white fronts).
   Ask the user whether this batch, or some prints in it, are black and white. The
   `tone` command runs on every front in the folder, so use it only on a batch of
   black-and-white prints (or a folder holding just those fronts).
   Run `tone <batch>` (dry run) and show the result. Report any print with blown-out
   highlights: levels cannot bring that detail back, and the user may want to rescan
   it with less exposure. After they confirm, run it with `--apply`, then look at the
   three candidates in `<batch>/working/` (`mild`, `strong`, `mid`) for a few prints
   and recommend one, or let the user choose. Say plainly if a print still has a
   local problem, such as one washed-out corner, because `tone` only does global
   levels and cannot fix that. Nothing is invented. The scans are never touched.

6. **Stop.**
   Report counts, how many entries have `needs_check`, and what needs the user. The
   user reviews `batch.yaml` next (a review page is planned). Rotation, the color fix,
   local repairs and filing into `year/event` are not built yet. The next batch does
   not start before this one is finished.

## batch.yaml

Plain YAML, edited by hand by the user. Quote every date so `1987` and `1980s` stay
text. Keep a `#` comment out of `back_text`. Example with made-up values:

```yaml
batch: b014
origin: ""             # free text, a box number if there is one
era: ""
place: ""
event: ""
default_tone: color    # or bw
read-imprints: off     # or auto
prints:
  - id: "0007"
    back_text: |
      first line as written
      second line as written
    date: "1974-08"
    date_precision: month
    date_source: back
    date_note: ""
    event: trip
    event_note: ""
    tone: bw
    read_by: claude
    needs_check:
      - "second letter of the place name unclear"
```

## Privacy

- Scans, `batch.yaml`, `manifest.csv`, `backs.csv`, the transcription guide and
  anything that identifies the owner's family stay out of git. Check
  `git diff --staged` before any commit.
- Never put a real print, a name from a print, or a private path in a test, an issue
  or a commit message. Tests use images generated in code.
