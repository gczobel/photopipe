# photopipe

A small command-line tool for digitising batches of old prints with a duplex
sheet-fed scanner. It turns a batch of scans into front and back pairs, finds the
backs that have writing, and leaves the rest of the work (reading the notes,
color, dates, import into a photo library) to later steps.

Status: early. The commands below work, others are planned. See `PROJECT.md`.

## What it does today

- `photopipe.py scan <new-batch-folder> [--device NAME] [--apply]` runs `scanimage`
  on a loaded feeder: duplex, 600 dpi, color, auto-detected size, double-feed
  detection on, no blank-page skipping. It is a dry run until `--apply`, refuses a
  folder that already has scans, and takes the scanner from `--device` or the
  `PHOTOPIPE_SCANNER` environment variable (see `scanimage -L`). It needs
  `scanimage` (the SANE tools). `--add` scans more prints into a batch that is already
  paired, continuing the page numbers. `--prints N` fails the scan unless it has
  exactly `2N` pages, and `--mixed-sizes` turns off the size warning for prints of
  different sizes.
- `photopipe.py pair <folder> [--apply]` renames `page_NNNN.jpg` from a duplex
  batch into `NNNN_front.jpg` and `NNNN_back.jpg` and writes `manifest.csv`. It
  decides which side is the photo by brightness, so it does not depend on the order
  the scanner sends the sides. It stops without renaming anything if the page count
  is odd, if two sides were not scanned together, or if a file does not decode.
- `photopipe.py classify <folder> [--debug DIR]` labels each back `blank`, `marked`
  or `review`. It compares each pixel with the paper around it, ignores the blue
  channel because yellowing paper absorbs blue, drops dust by size, and looks for
  clusters of letter-sized marks. A back that looks blank gets a second pass for
  faint pencil, and is then labelled `review` and marked `FAINT writing`.
- `photopipe.py review <folder>` writes small copies of every back into
  `<folder>/working/review/`, with the paper tone divided out so faint writing shows,
  cropped to the writing, plus contact sheets of 12.
- `photopipe.py cards <folder>` reads `batch.yaml` and writes `<folder>/working/cards/`
  (`cards.json` and small front and back images, named like `b001-0007`) for the
  interactive review page `review/page.html`, which the `photopipe-batch` skill publishes
  as an artifact. It also measures each print (`size_cm`, in cm, from the scan resolution
  in the JPEG header, so it is only as good as the scanner's crop), adds it to `batch.yaml`
  when it is missing, and the page shows it. With the private people list (the
  `people.yaml` above the batch folder, or `--people FILE`, see `docs/people.md`) it also passes each print's `people` and the
  list to the page, and flags an implausible age in `needs_check` (`--lang es` for Spanish).
- `photopipe.py review-local <folder> [--people FILE] [--port N] [--no-open]` serves the
  review page on this computer only (127.0.0.1) and opens the browser. Every change is saved
  straight into `batch.yaml`, keeping its comments, with one timestamped backup per run
  (`batch.yaml.<date>-<time>.bak`); new people go into the people list. If the file changed
  on disk meanwhile, nothing is overwritten and the page offers to reload. The page's own
  settings (language, sizes) are kept by the browser for port 8765, the default. The page is in `review/local/`. Ctrl+C stops it.
  Next to a photo's place, a map sets one point for every photo with that same place text; it is
  saved as `coordinates: [latitude, longitude]`, which `archive` writes as GPS. The map uses
  OpenStreetMap: tiles are loaded only while the map is open, and pressing Search sends the words
  in the search box, nothing else, to Nominatim. Leaflet is vendored in `review/local/vendor/`.
- `photopipe.py apply-review <folder> --edits FILE` applies the owner's edits from that
  page to `batch.yaml`. It checks everything first, changes nothing if one edit is
  bad, keeps `batch.yaml.bak` and keeps the comments in the file. People the owner added
  on the page are appended to the people list (same option), with a dated backup (`people.yaml.YYYY-MM-DD.bak`).
- `photopipe.py archive <folder> --to DIR [--photo ID] [--originals DIR] [--apply]` turns
  every print marked `reviewed: true` (or only each `--photo`) into an upright JPEG with its
  facts inside, filed as `year/event/<batch>-<id>.jpg`. With `keep_back` the back goes beside
  it as `<batch>-<id>-dorso.jpg`, and `archive_only` adds the tag `solo archivo`. A person's
  `relation` appears in the description only. `--originals` also copies the scans, byte for
  byte, to `DIR/<batch>/` with `batch.yaml` and the people list, and never overwrites a scan.
  Dry run until `--apply`. It needs `exiftool`.
- `photopipe.py immich <archive> --mount PATH --url URL [--photo ID] [--apply]` puts archived
  photos into their event and origin albums (never a `solo archivo` one) and names the faces
  Immich detected. The API key is read from `~/.config/photopipe/immich-key`. Dry run until
  `--apply`.
- `photopipe.py people match NAME | add --name NAME | alias ID SPELLING...` looks up a written
  name in the private people list (exact, ambiguous, a close misspelling, or none), adds a
  new person, or records another spelling. The skill uses it to keep the list up to date
  while it reads the backs. Keeps the list's comments and a dated backup, one per day taken before that day's first change; see `docs/people.md`.
- `photopipe.py tone <folder> [--channel luma|red|green|blue] [--all] [--apply]` is for
  black-and-white fronts. It measures a small copy of each `NNNN_front.jpg`, sets the
  black and white points from percentiles, and marks `CHOOSE (dark|bright|flat)` on fronts
  that are too dark, too light or without contrast. For those only (`--all`: every front)
  it writes three gray candidates (`mild`, `strong`, `mid`) plus `tone_params.csv` into
  `<folder>/working/`, and `cards` shows them on the review page to pick one. Dry run until
  `--apply`. It warns when highlights are blown out, because levels cannot bring that
  detail back. Plain levels and gamma, nothing is invented. It runs on every front in
  the folder, so use it on a batch of black-and-white prints. It also prints a tint
  (mean red minus mean blue) and flags sepia fronts as `TINTED`.

Raw scans are only renamed, never rewritten. Nothing is deleted.

## Requirements

Python 3.12 or newer with `numpy`, `Pillow` and `ruamel.yaml`, installed in `.venv` from
`uv.lock` (`uv sync`). Run it from the repo folder as
`uv run python -I photopipe.py ...`. Without `uv`, `.venv/bin/python -I photopipe.py ...`
does the same once `.venv` exists. The system `python3` is not enough, because it lacks
`ruamel.yaml`.

## Privacy

The repo holds the tool only. Photos, scans, transcriptions and name lists live in
a separate private folder and are ignored by `.gitignore`.
