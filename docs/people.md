# People list

How the `photopipe-batch` skill knows who is who across prints. The file itself is
private and lives outside this repo, next to the transcription guide (for example
`<private-root>/people.yaml`). Nothing from it goes into this repo, a commit, an issue
or a PR. Every name below is made up.

There is nothing to configure. The tool looks for `people.yaml` in the batch folder and
then in each folder above it (`Raw/b001`, `Raw`, the library folder), and uses the first
one it finds, so keep it in the library folder the owner picked at the start. `--people
FILE` overrides that, and `people match|add|alias` take `--batch FOLDER` to start the
search from a batch. `cards` and `apply-review` print which list they used. `cards` sends the review page each person's id,
name and aliases (no birth year, no note), so the owner can pick people there; the names
are in the review page's private data like the text of the backs.

The point is small: the same person is written many ways and photographed at many ages.
"Ana", "Ana P." and "Anita" on three backs, a baby in 1944 and an old woman in 2020, are
one entry. It is a flat list, not a family tree.

## Format

```yaml
people:
  - id: ana-perez            # stable, lowercase, never changes once used
    name: Ana Pérez          # the name to show
    born: "1943"             # year, month or day; "circa 1943" is fine; empty if unknown
    aliases: [Ana, Ana P., Anita]   # as they appear on backs, including misspellings
    note: "mother of Luis"   # free text: who she is to the family, nothing formal
  - id: luis-gomez
    name: Luis Gómez
    born: ""
    aliases: [Luis, Luisito]
    note: ""
```

`born` is only used to check a date (see below). Kinship stays in `note`, as text.

## Rules

- A print's `people` holds ids of people **named on the back** or told by the owner. A
  face the agent thinks it recognises is not a source.
- The skill keeps the list up to date by itself while it reads the backs; the owner does
  not fill it in per batch. `people match NAME` says whether a written name is an exact
  match (name or alias), `ambiguous` (two entries fit), `close` (a near spelling, like
  Peres for Pérez) or `none`. A close spelling is the same person when the back's
  context fits, and `people alias ID SPELLING` records it. A name that is none gets
  `people add` and a note saying where it came from. Only `ambiguous` that the back does
  not settle goes to `needs_check`.
- The owner can still add a person on the review page (name, birth year, aliases);
  `apply-review` appends them. Everything the skill added carries a note "added from
  <print>, check", so a cleanup now and then can find, merge or split them.
  Nobody merges two people on a guess: merging is the owner's cleanup.
- With a birth year and a print date, `cards` adds an implausible age to `needs_check`:
  a print dated before the birth year, or a person over 100. Decades, `circa` and
  `not-before` / `not-after` dates are judged by their widest range. A flag is a question,
  not a correction: the date is never changed because of an age. `--lang es` writes it in
  Spanish. It is added when the cards are built and not stored in `batch.yaml`.
- The list is backed up as `people.yaml.YYYY-MM-DD.bak` before the first change of each day,
  so cleanup can go back to the list as it was on any earlier day.
- Ids never change, so a later rename or a new alias does not break old prints.

## Where it goes next

- Filing writes the people into each print's sidecar so the photo library can search
  by name. How the library imports names, and whether it can attach them to detected
  faces, has not been tested. Test it with one file before building on it.
- The library's own face grouping splits one person into several as they age. This list
  is the source of truth for who is who; merging face groups there stays a separate job.
