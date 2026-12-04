---
name: photopipe-box
description: Run one box of old prints through photopipe: scan, pair, classify, then read the backs into notes.csv. Use when the user wants to scan or process a box of prints, digitise a batch, or read the writing on the backs. Stops for the steps only a human can do.
---

# Run one box through photopipe

Read `PROJECT.md` first. It holds the rules and the reasons. This skill only
sequences the commands and says where to stop.

## Configuration, never hard-coded

Nothing private lives in this repo. Take locations from the user or the environment:

- **Box folder**: where the scans go, for example `<private-root>/Raw/<box>/`. Ask the
  user for it if you do not already know it. Never invent a path.
- **Scanner**: `PHOTOPIPE_SCANNER` or `--device`. `scanimage -L` lists devices.
- **Transcription guide** (optional): a private file with names, places and spelling
  conventions. Ask the user where it is. Read it for context. Never copy any of its
  contents into this repo, a commit, an issue or a PR.

Run commands as `python3 -I photopipe.py <command> <folder>`.

## Steps

1. **Scan** (a human loads the feeder).
   Ask the user to switch the scanner on and load the feeder. Never scan before they
   say it is loaded. Prints go in with the top edge down. Fragile, curled or taped
   prints do not go through the feeder.
   Run `scan <box>` and show the dry run. After they confirm, run it with `--apply`.
   "Document feeder out of documents" at the end is normal.

2. **Pair.**
   Run `pair <box>` (dry run) and show the result. If it says STOPPED, report the
   reasons and stop. Do not work around them. Add `--apply` only for a clean dry run.
   `pair --apply` is the only step that renames raw scans.

3. **Classify.**
   Run `classify <box>`. Report how many backs are `blank`, `marked` and `review`.
   Blank backs go into a subfolder and are never deleted. Ask the user to spot-check
   some of them, because faint pencil can look like dirt.

4. **Read the backs.**
   Look at each `marked` and `review` back image yourself. Do not use OCR.
   Write `notes.csv` in the box folder with the columns
   `id, back_text, date, read_by, needs_check`.

   - Copy text exactly as written. Do not correct, translate or complete it.
   - Flag every doubt in `needs_check` (illegible word, guessed letter, unclear
     abbreviation, possible name). Nothing is fixed silently.
   - `read_by` says who read it, for example `claude`.
   - Dates come from the back, from a date printed on the photo, or from the box.
     A printed date is a claim, because cameras were often set wrong. If it disagrees
     with the other prints in the box, flag it. If no source gives a date, leave it
     empty. Never guess.
   - If day and month could be swapped, flag it. Copy the date as printed.
   - Date imprints on fronts are read only when the box has a `box.txt` with
     `read-imprints: auto`. Default is off.

5. **Stop.**
   Report counts, how many rows have `needs_check`, and what needs the user. Fixing
   rotation and color, sorting and the library import are not built yet. The next box
   does not start before this one is finished.

## Privacy

- Scans, `notes.csv`, `manifest.csv`, `backs.csv`, the transcription guide and anything
  that identifies the owner's family stay out of git. Check `git diff --staged` before
  any commit.
- Never put a real print, a name from a print, or a private path in a test, an issue or
  a commit message. Tests use images generated in code.
