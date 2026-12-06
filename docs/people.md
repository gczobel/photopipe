# People list

How the `photopipe-batch` skill knows who is who across prints. The file itself is
private and lives outside this repo, next to the transcription guide (for example
`<private-root>/people.yaml`). Nothing from it goes into this repo, a commit, an issue
or a PR. Every name below is made up.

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
- A name matches only through `aliases`. If it fits two entries ("Luis" twice) or none,
  it is not guessed: it goes to `needs_check` and the owner decides.
- The agent proposes new people and aliases. The owner adds them (the review page will
  do it, see the issue for the people field). Nobody merges two people on a guess.
- With a birth year and a print date, an implausible age is flagged in `needs_check`.
  A flag is a question, not a correction: the date is never changed because of an age.
- Ids never change, so a later rename or a new alias does not break old prints.

## Where it goes next

- Filing writes the people into each print's sidecar so the photo library can search
  by name. How the library imports names, and whether it can attach them to detected
  faces, has not been tested. Test it with one file before building on it.
- The library's own face grouping splits one person into several as they age. This list
  is the source of truth for who is who; merging face groups there stays a separate job.
