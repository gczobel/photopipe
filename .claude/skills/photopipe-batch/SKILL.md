---
name: photopipe-batch
description: Run one batch of old family prints through photopipe: scan, pair, classify, then read the writing on the backs into batch.yaml with dates, events and people. Make sure to use this whenever the user says "nuevo lote", "lote nuevo", "new batch", or talks about scanning, digitising or processing a batch, box or pile of old photos or prints (fotos impresas, escanear, el alimentador, las espaldas), even if they give no folder or details. Not for fixing one image, editing people.yaml alone, CI or code questions, or cleaning folders. Stops for the steps only a human can do.
---

# Run one batch through photopipe

Read `PROJECT.md` first. It holds the rules and the reasons. This skill is the only
place the steps are written. It sequences the work and says where to stop. A batch is about 50 prints scanned in one
session. It is not a physical box.

## Start with no setup from the user

"New batch", "scan a batch" or any description of prints is the whole request. Work out
the rest yourself and ask only for what you cannot find. Do not ask for paths or
conventions that are written here.

- **Library folder**: the private folder that holds `Raw/`, `people.yaml` and
  `transcription-guide.md`. Find it among the folders this session was given access to
  (the one with a `Raw/` inside). If there is exactly one, use it without asking. If there
  are none or several, ask once, and for a first run offer to create `Raw/` there.
- **Batch id and folder**: `<library>/Raw/<next id>/`, where the next id continues the
  numbering already in `Raw/` (`b003` after `b002`). Say which you chose.
- **Transcription guide and people list**: `transcription-guide.md` and `people.yaml` in
  the library folder. Read both if they exist. Never ask where they are; if one is
  missing, carry on without it. For a missing people list, ask before creating an empty one in the
  library folder.
- **What the owner already said** (era, size, colour, place, how many prints) goes into
  the batch note as given. Do not ask it again.

Nothing private lives in this repo. Locations come from the folders above or the user:

- **Batch folder**: where the scans go. Scan settings are in `build_scan_command` in
  `photopipe.py`.
- **Scanner**: `--device`, or `PHOTOPIPE_SCANNER` if the owner has set it. Otherwise run
  `scanimage -L` and ignore the `airscan` backend (it scans but has no `--duplex`). If one
  device is left, name it and ask the owner to confirm before scanning. Never pick one
  silently.
- **Transcription guide** (optional): a private file with names, places and spelling
  conventions. Read it before step 4, so names on
  the backs can be resolved. Never copy any of its
  contents into this repo, a commit, an issue or a PR.
- **People list** (optional): a private `people.yaml`, kept next to the guide, one entry per
  person with the ways their name is written on the backs. The owner fills it once; from then on you maintain it (step 4, `people`).
  Format and rules: `docs/people.md`. It is found by itself: the tool uses the
  nearest `people.yaml` above the batch folder, so it belongs in the library folder (next
  to `Raw/`). `--people <file>` overrides (never put a path in the repo). If there is none,
  ask before creating one there. It is what lets "Ana", "Ana P." and
  "Anita" on different prints be recognised as one person. Same privacy rule as the
  guide: nothing from it goes into the repo.

## Steps

0. **Batch note** (optional, ask first).
   Take the batch note from what the owner already said. Ask, in one short message, only
   for what is still missing among: the rough era, place, event, the origin in free text
   (a box number if they have one), whether the whole batch is black and white
   (`default_tone: bw`, otherwise `color`) and whether fronts carry printed date imprints
   (`read-imprints: auto`, default off). Every item can be skipped, and "colour, about
   1967" is enough. **Folder access**: a session can only write in the folders
   it was given. Before scanning, ask the user to run `/add-dir <batch folder>`, or the
   first upload or write fails after all the work is done. Write the answers at the top of
   `batch.yaml` in the batch folder (format below). Never ask for family names here.

1. **Scan** (a human loads the feeder).
   Ask the user to switch the scanner on and load the feeder. Never scan before they
   say it is loaded. Prints go in with the top edge down. Always scan in Color, also
   for black-and-white prints. The tone is handled later.
   Run `scan <batch>` and show the dry run. After they confirm, run it with `--apply`.
   "Document feeder out of documents" at the end is normal. `scan` refuses a folder
   that already has scans and warns about almost-black or odd-sized pages (a misfeed).
   More prints for a batch that is already paired (a mini-set, often of other sizes):
   ask how many prints are in the feeder, then run
   `scan <batch> --add --prints N --mixed-sizes`. `--add` continues the numbering and
   never touches the old scans, `--prints N` fails the scan unless there are exactly
   `2N` pages (a missed or double-fed print), and `--mixed-sizes` silences the size
   warning. It still refuses a folder with unpaired pages: pair them first. Then
   continue with `pair`, `classify` and the steps below for the new prints only.
   A print left in the feeder is a mini-set of one.

2. **Pair.**
   Run `pair <batch>` (dry run) and show the result. If it says STOPPED, report the
   reasons and stop. Do not work around them. Add `--apply` only for a clean dry run.
   Either side may come first from the feeder, so do not assume an order.
   `pair --apply` is the only step that renames raw scans. Until the planned naming
   (`b014-p007-f`) is built, ids are the numbers `pair` writes.

3. **Classify.**
   Run `classify <batch>`. Report how many backs are `blank`, `marked` and `review`.
   The tool only reports; it moves and deletes nothing. `blank` is a guess, and it has
   missed faint pencil and ink before, so step 4 looks at every back.

4. **Read the backs and propose.**
   Look at every back image yourself, the `blank` ones too. Do not use OCR. Add one
   entry per print to `batch.yaml`, including prints whose back is really blank, so
   the user can still give them a date and event.

   - Copy text exactly as written. Do not correct, translate or complete it.
   - Flag every doubt in `needs_check` (illegible word, guessed letter, unclear
     abbreviation, possible name). Nothing is fixed silently.
   - `read_by` says who read it, for example `claude`.
   - Dates follow rule 4 in `PROJECT.md`. Give the value, the precision (`day`,
     `month`, `year`, `decade`), the source and a note with the evidence. Sources:
     `back`, `imprint`, `owner`, `batch`, `inferred`. `date_bound` says `exact`
     (default), `circa`, `not-after` ("or earlier") or `not-before`. A date you work out from the
     picture is `inferred`, and an `inferred` or `batch` date is always listed in
     `needs_check`. If no source gives a date, leave it empty. Never present a guess
     as read from the back.
   - **Batch era is context, not a date.** When the batch note gives only a rough era
     or the batch spans a long time, do not copy it into each print (no `batch` source,
     no `circa` filler). Leave `date` empty and let the owner date the print in the
     review page. Only a back, an imprint or the owner gives a date.
   - A printed date is a claim. If it disagrees with the other prints in the batch,
     flag it. If day and month could be swapped, flag it. Copy the date as printed.
   - Front imprints are read only when the batch note has `read-imprints: auto`.
   - `people`: ids from the people list for everyone named on the back (not for faces
     you think you recognise). **You keep the list up to date yourself; the owner does
     not fill it in batch by batch.** For each name you read on a back, run
     `people match "<name>"` (with `--batch <batch folder>`, also for `add` and `alias`), then decide with the
     whole back in front of you (relation words, surname, other names, the era):
     - `match <id>`: use that id.
     - `close <id> (<spelling>)`: a misspelling of a listed name (`Peres` for `Pérez`)
       is the same person when the context fits. Use the id and record the new spelling
       with `people alias <id> "<spelling as written>"`. `back_text` stays as written;
       the list holds the correct writing.
     - `none`: a new person. Run `people add --name "<name as written, with a surname if
       the back gives one>" --note "added from <print id>, check"` and use the id it
       prints. If the back gives only a relation ("Abuela", "Tío") and no name, do not
       add anyone: say in `people_note` and `needs_check` which relation it is.
     - `ambiguous <id> <id>`: two entries fit. Pick one only if the back settles it
       (a surname, a relation, who is next to whom); otherwise leave the name out of
       `people` and put it in `needs_check`. This is the only case you ask about.
     A bare first name that is already listed once is that person unless the back gives
     a different surname or relation, in which case add a new person with the same name
     (`--force`). Mistakes are cheap: the owner cleans the list up now and then, merging
     or splitting people. A face you think you recognise is never a source. If the list
     gives a birth year and the print has a date, `cards` flags an implausible age; do not
     change the date because of it.
   - `event`: a short plain name, reused across years (`house`, `wedding`). Take it
     from the back or the batch note. If you only guess it from the picture, say so in
     `event_note` and list it in `needs_check`. Leave it empty rather than invent one.
   - `tone`: `color`, `bw` or `bw-keep-tint`. Propose `bw` for a print with almost no
     color. List sepia and strongly yellowed prints in `needs_check`, because the user
     chooses whether the tint stays. When unset, the batch `default_tone` applies.
   - `rotation`: degrees clockwise that turn the scan upright (0, 90, 180, 270). Run
     `rotate <batch>` (dry run), then `--apply`, for a first guess from the date imprint,
     falling back to 180 because prints are fed top edge down. It is only a starting
     value, marked `rotation_source: guess`. It finds orange imprints only, and has missed
     gray ones and imprints away from the edge. **Your reading of each front decides**:
     look at every front the dry run lists as "no signal", and at a sample of the others,
     and set `rotation` yourself (leave `rotation_source` empty) wherever it is wrong.
     Run it before the first `cards`: the first review must not show turned prints. The
     owner corrects the rest with the button on the review page.

5. **Review in the artifact page** (the owner answers there, not in the chat).
   Language: use the language the user is writing in, English (`en`) or Spanish
   (`es`). Write every note you add (`needs_check`, `date_note`, `event_note`) in it.
   Text copied from a back stays as written.

   1. Run `cards <batch>` (with `--lang es` if the owner writes Spanish, and the people
      list as above). It writes `<batch>/working/cards/`: `cards.json` and one small
      cropped back and one front per print, turned by `rotation`, named with the batch-qualified id
      (`b001-0007`). The ids restart at 1 in every batch, so always use the qualified one.
   2. `cards` also writes `working/cards/publish-plan.json`: the uploads (groups of 10)
      and the documents (groups of 50) with `{{url:NAME}}` where an image URL goes. Use
      it for steps 2 and 3 instead of writing them by hand.
      Publish `review/page.html` from this repo with `publish_files` (title: the batch id
      plus a word for the page, in the user's language) if there is no review artifact for
      this batch yet, then `declare_capabilities` with `{"db": {}, "user": {}, "assets": {}}`.
      For a later round, reuse the same artifact.
   3. Upload each group of the plan with `upload_asset`, put the `/_blob/<id>` it returns
      in place of each `{{url:NAME}}`, fill the two `FILL` values and write each group with
      `db_write`. The plan holds `batch/meta` (`lang`, `title` = the batch id and its name, `batch`,
      `origin`, `era`, `place`, `event`), one `cards/<id>` per card (the card from
      `cards.json` plus `order`, `back_url`, `front_url` = `/_blob/<id>`, and `tone_urls` =
      `{mild, strong, mid}` of `/_blob/<id>` for a card that has `tone_options`) and
      `status/review` = `{"state": "open"}`. Never put private text in the artifact title.
   4. **Look at it before you tell anyone.** Open the page in a browser (the Chrome tool
      or `terminal-browser`) and check one card: back and front the right way up and the
      same size class, no overflow, the tone choice and corrected color showing where
      they should. There is no automated test of the page. Fix it before the user sees it.
      Then tell the user the link and that the page saves as they type and has a button
      "Done". Do not ask the questions in the chat. Put every open question in the
      cards (`needs_check`) so the page asks it once.
   5. Wait. This session is not woken by a database write, so check `status/review`
      (`db_get`) every 1 to 2 minutes with `ScheduleWakeup`, or when the user says they
      are done. Stop waiting after the user answers in the chat instead.
   6. When the state is `done`, read `edits` with `db_query` and save a JSON object of
      document id to document data in `<batch>/working/cards/edits.json`. Run
      `apply-review <batch> --edits <that file>` (with the people list when the owner
      added anyone: the page keeps new people in the document `new-people`, which
      `apply-review` appends to the private list with a dated backup). If it says STOPPED, show the reasons and
      fix the data, never `batch.yaml` by hand. Report how many prints changed and carry on.

   Keep a list of what the user has already answered, and never ask it again. Anything
   still open goes into the next round of cards, once.

6. **Color fix** (color fronts only, after `rotate` is checked, before step 5's `cards`).
   Old color prints drift with age and with the lab. Fix them from two sources: an AI
   reading of the colors of a test photo, given its date, saying which drift is expected
   for that era; and the owner's eye, which decides how it looks on screen.
   Ask the owner for a test photo, unless they prefer to skip the step. Show one round of
   3 variants in a single image. The owner picks one and you make another round of 3
   around the pick, as many rounds as needed. The step ends when the owner says
   "this one". Then apply the fix to the batch, check a contact sheet with originals and
   corrected side by side, and make the corrected one the default on the review page.
   The scans are never touched. Commands: `color-trial <batch> --photo <id>` writes
   3 variants in one image and a JSON of their recipes (`--axis warmth|tint|red|gamma`,
   `--step`); the next round is `--around <trial json> --pick <letter>`. When the owner
   says "this one", `color-apply <batch> --recipe <trial json> --pick <letter> --prints
   <ids>` (dry run, then `--apply`) writes the corrected fronts and contact sheets, and
   `cards` then shows the corrected front. Method, pitfalls and what went wrong in b002
   are in `docs/color-tuning.md`. Read it before the first round.

7. **Tone check** (only for black-and-white fronts, and before step 5's `cards`).
   Ask the user whether this batch, or some prints in it, are black and white. The
   `tone` command runs on every front in the folder, so use it only on a batch of
   black-and-white prints (or a folder holding just those fronts).
   Run `tone <batch>` (dry run) and show the result. It marks `CHOOSE (dark|bright|flat)`
   on fronts that are too dark, too light or without contrast. Only those get gray
   candidates (`--all` makes them for every front). Report any print with blown-out
   highlights: levels cannot bring that detail back, and the user may want to rescan it
   with less exposure. Run it with `--apply`; `cards` then adds the three versions
   (`mild`, `strong`, `mid`) to the cards of the marked prints, and the owner picks one on
   the review page. It lands in `tone_candidate` (empty means keep the original). Clear
   prints get no choice. A print can still have a local problem, such as one washed-out
   corner, because `tone` only does global levels. Nothing is invented. The scans are
   never touched. The tint (sepia) question stays in `needs_check`.

8. **Stop.**
   Report counts, how many entries have `needs_check`, and what needs the user. The
   user reviews `batch.yaml` next (a review page is planned). Local repairs and filing into `year/event` are not built yet. People: the owner picks
   them on the review page and adds new ones there (see `docs/people.md`). The next batch does
   not start before this one is finished.

## Ideas from the owner

When the owner proposes a step or a change to the workflow (a calibration print, a new
check), record it at once as a GitHub issue, or in `PROJECT.md` if it is a decision,
with its state (proposed, accepted, dropped and why). Do not leave it in the chat.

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
    date_bound: exact      # or circa, not-after, not-before
    date_note: ""
    event: trip
    people: [ana-perez]    # ids from people.yaml; names as written stay in back_text
    people_note: ""        # who is who, when the back is not enough
    event_note: ""
    place: ""
    note: ""               # free note by the owner
    tone: bw
    tone_candidate: ""     # mild, strong or mid, after the tone check
    rotation: 180          # degrees clockwise to stand upright; `rotate` guesses it
    rotation_source: guess # guess or owner; the owner's value is never replaced
    rotation_note: ""
    size_cm: "6.5 x 8.9"    # short x long side of the print, measured by `cards`; do not write it yourself
    read_by: claude
    needs_check:
      - "second letter of the place name unclear"
```
