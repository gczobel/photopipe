# photopipe project

## North star

Every selected print becomes one upright, color-corrected JPEG in a photo library
(Immich) with its date and the text from its back. The original scans are kept
untouched.

These are defaults. Change one only with a reason written next to it. Color
correction is a bonus. A print that is scanned, dated and in the library counts as
done even if its color is not fixed.

## Rules

1. Originals are never modified, and nothing is deleted. Everything else can be
   rebuilt from them.
2. Work in boxes of about 50 prints. A box is finished only when it is in the
   library, and the next box does not start before that.
3. Text is copied as written, and doubts are flagged in `needs_check`. Nothing is
   fixed silently.
4. Dates come from the back, from a date printed on the photo, or from the box.
   A printed date is a claim, because cameras were often set wrong. Flag it when it
   disagrees with the other prints in its box. No date from those sources means the
   date stays empty.
5. Do not build what the photo library already does. No custom database, no face
   tagging.
6. After box 1, decide whether to scale up, based on the minutes and tokens that
   one box took.

## How a box goes through

1. Scan with `scanimage` into `Raw/<box>/`. Settings: 600 dpi, Color, Auto Detect,
   duplex, JPEG, double-feed detection Thin, no blank-page skipping (it breaks the
   pairing). Feed the prints with the top edge down. Fragile, curled or taped prints
   do not go through the feeder.
2. Pair with `photopipe.py pair --apply`. The scanner sends the back first, then the
   front. The script decides which side is the photo and names the files.
3. Classify with `photopipe.py classify`. Each back is `blank`, `marked` or
   `review`. Blank backs get moved into a subfolder, not deleted. Spot-check some
   of the blank pile, because faint pencil can look like dirt.
4. Read the marked and review backs. Claude reads them from the images, with no
   OCR, and writes `notes.csv` (id, back_text, date, read_by, needs_check). Names
   and places come from a private `transcription-guide.md` outside this repo.
5. Fix and sort (not built yet). Rotation and color on copies, dates into the
   metadata, folders by year or decade, import into the library.

## Date imprints on fronts (optional, per box)

From about the 1990s some prints have a yellow or orange date printed on the photo,
usually in a bottom corner.

- `read-imprints: off` is the default. The fronts are not examined.
- `read-imprints: auto` goes in a `box.txt` in the box folder. The script looks in
  the four corners of every front for a yellow or orange patch, and only those crops
  are read.
- A calibration print scanned first can show the script the imprint color for that
  box. It is optional.
- Copy the date as printed. If day and month could be swapped, flag it.

## Dropped ideas

- `tesseract` as an automatic reader. On test stamps it got phone and street digits
  wrong with no warning.
- A list of known stamps to repair faded ones. Revisit after the first box, if the
  same stamps keep coming back.
- One calibration picture deciding whether a box has imprints. A camera's date
  option was on for some rolls only.

## Not built yet

Rotation and color fix, crop-to-the-writing for reading, imprint detection, a
`scan` command, the metadata and sorting step, the library import, and the skill
that runs a box in one go.

## Open decisions

- How files get into the library: external library or upload.
- What date to give a print that has only a year.
- Whether the color fix looks good enough, judged on test prints.
- Where the originals live and how they are backed up.
- Whether the physical order of a box means anything.
