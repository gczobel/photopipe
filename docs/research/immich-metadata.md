# What Immich reads from photo files and sidecars

Research for deciding what a tool that digitises old prints should write into each JPEG.

Date: 2026-12-26. Version studied: Immich v3.4.2.

## Summary

- Immich imports faces only from named MWG regions, in the file or its sidecar, and the setting is off by default. It never writes names or faces back.
- A date needs both day and time. Date-only, year-only and approximate dates are ignored or cannot be expressed.
- Description: EXIF `ImageDescription` wins over XMP. Tags come from one field (`TagsList`, else `HierarchicalSubject`, else `Keywords`), not a merge.
- Turning face import on for an already processed library needs extra jobs and can lose hand-given names; v3.4.2 also has a `face_search_pkey` failure.
- Finish orientation and metadata before import and keep file names stable. None of this was run on an Immich server.

## Scope and method

- Immich version read: tag `v3.4.2` (commit `b6b4b80df113`, 2026-11-18).
- Libraries: `exiftool-vendored` 39.0.1 (`pnpm-lock.yaml`), which bundles ExifTool 13.59.
- Documentation: read from `docs/docs/` at the same tag. The live pages at docs.immich.app may describe a newer release.
- Local experiments: ExifTool 13.55 on blank synthetic JPEGs, with arguments that approximate Immich's read command. The Node layer and an Immich server were **not** run.
- Newer releases exist (v3.4.3, v4.0.0, v4.0.1). Their code was not read.

Evidence labels: **[docs]** documented, **[code]** read in code, **[maintainer]** stated by a maintainer, **[issue]** user report on GitHub (not confirmed by a maintainer), **[tested]** ExifTool experiment, **[inferred]** reasoning from code, not run.

Short link prefixes used below:

- `IM` = https://github.com/immich-app/immich/blob/v3.4.2
- `EV` = https://github.com/photostructure/exiftool-vendored.js/blob/39.0.1/src
- `IS` = https://github.com/immich-app/immich/issues

## 1. Faces

| Point | Finding | Evidence |
|---|---|---|
| Imports MWG regions | Yes, from the file and from a linked XMP sidecar (tags of both are merged). | [code] IM/server/src/services/metadata.service.ts#L401-L403, #L576-L623 |
| Setting | `metadata.faces.import`, UI label "Enable face import", **default off**. | [code] IM/server/src/dtos/config.dto.ts#L699-L701, IM/i18n/en.json#L260-L261 |
| Required structure | `RegionInfo` with `AppliedToDimensions` **and** a non-empty `RegionList`. Without `AppliedToDimensions` nothing is imported. Regions without a name are skipped. | [code] metadata.service.ts#L830-L834, #L938-L941 |
| Type "Face" | Not checked. Any named region is imported as a face (Pet, Focus, etc. too). | [code] metadata.service.ts#L938-L976 |
| `RegionInfoMP`, `PersonInImage` | Not read. No reference in the server source. | [code] search of `server/src` |
| Name matching | Case-insensitive exact match (`toLowerCase`) among the named people of the asset's owner, hidden ones included. No trimming, accent folding or Unicode normalisation. | [code] metadata.service.ts#L927-L944, IM/server/src/repositories/person.repository.ts#L647-L656 |
| Duplicates | A new name that appears twice in one photo creates two people. Concurrent extraction (default concurrency 5) can create the same new name several times. | [inferred] from metadata.service.ts#L927-L984; matches IS/33241 [issue], open |
| Merges and renames | Matching is by name only. A person renamed or merged in Immich is re-created from the old name in the file on the next extraction. | [inferred]; IS/34418 [issue], reported on v4.0.1, closed as duplicate |

**Embeddings and recognition.**

- Import itself stores no embedding (metadata.service.ts#L951-L962). [code]
- The face detection job runs ML on the preview. A detection overlapping an imported face (IoU > 0.5, coordinates normalised) attaches its embedding to that face instead of creating a second one (IM/server/src/services/person.service.ts#L409-L443). [code]
- Recognition assigns only ML faces (person.service.ts#L575), but its neighbour search covers every face that has an embedding (IM/server/src/repositories/search.repository.ts#L361-L395). So imported faces with an embedding **do** help recognise the person elsewhere. [code]
- Neighbour search skips people whose birth date is later than the photo's date, so a wrong date can block a match (search.repository.ts#L378-L391). [code]
- An imported region that the ML detector does not match gets no embedding. [code]
- The overlap bug described in IS/32076 (duplicates on large originals) was fixed by https://github.com/immich-app/immich/pull/32486, merged 2026-10-29. The v3.4.2 code normalises both boxes. The issue is still marked open. [code]

**Orientation.** Immich treats region coordinates as relative to the **stored** pixels and transforms X, Y, W, H (and swaps `AppliedToDimensions`) for EXIF orientations 2 to 8 (metadata.service.ts#L836-L910; tests in `metadata.service.spec.ts` around L1576). A program that wrote regions relative to the displayed, already rotated image would import misplaced boxes. [code] / [inferred]

## 2. Enabling import on an existing library

- Turning the setting on does nothing by itself. Run **Metadata extraction > All**. "Missing" only processes assets never extracted (IM/server/src/repositories/asset-job.repository.ts#L366-L379, IM/web/src/routes/admin/queues/QueuePanel.svelte). [code]
- Then run **Face detection > Refresh** to give the imported faces embeddings. "Missing" skips assets already processed; "All" metadata extraction does not queue detection (job.service.ts, person.service.ts#L358-L382, asset-job.repository.ts#L446-L452). [code]
- People named by hand: a person with the same name (ignoring case) is reused. A different spelling creates a second person. [code]
- Existing faces: extraction deletes and re-creates only faces of source `exif`. ML and manual faces stay, so until detection refresh there are two boxes per face (metadata.service.ts#L994-L1007). [code]
- On refresh, an ML face that overlaps an imported face is removed, **including any name assigned to it by hand** (person.service.ts#L417-L446). A person left with no faces is deleted by the cleanup job, with its birth date and other settings (person.service.ts#L344-L348). [inferred]
- Every later extraction re-creates `exif` faces with new ids: manual reassignment of an imported face is lost, a deleted imported face can come back, and the embedding is gone until detection runs again. [inferred]
- Removing all regions from a file does not remove previously imported faces (metadata.service.ts#L401). [code]; IS/33783 [issue], open
- **Known failure in v3.4.2:** running detection again on a manual or imported face that already has an embedding raises `duplicate key ... face_search_pkey`, and that asset's whole update fails (person.repository.ts#L810-L835). IS/26373, reproduced on v3.4.2 in its comments. Fixed by https://github.com/immich-app/immich/pull/33834, merged 2026-12-03, which is **not** in v3.4.3. [code] [issue]

## 3. Description

- Value: `ImageDescription`, else `Description`, trimmed (metadata.service.ts#L307-L308). [code]
- ExifTool runs with the MWG module (IM/server/src/repositories/metadata.repository.ts#L89-L115), so `Description` is the MWG composite of EXIF `ImageDescription`, IPTC `Caption-Abstract` and XMP `dc:description`. [code] [tested]
- When EXIF and XMP differ, EXIF `ImageDescription` wins. [tested]
- **A sidecar containing only `dc:description` does not override an embedded EXIF `ImageDescription`**, because the embedded tag is still present after the merge and is read first. [tested] for the tags, [inferred] for the merge. Immich's own sidecar writes both tags, so its edits are not affected.
- Line breaks, accented Latin letters and Hebrew survive in EXIF and XMP. [tested]
- IPTC written without a UTF-8 character set turns Hebrew into `????`. [tested]
- No length limit found: the column is `text` (IM/server/src/schema/tables/asset-exif.table.ts#L78) and the DTO sets no maximum. [code]
- Searchable: case- and accent-insensitive substring match (IM/server/src/utils/database.ts#L522-L525). The web view keeps line breaks (`DetailPanelDescription.svelte`, `whitespace-pre-line`). [code]

## 4. Tags

- **First present field wins, they are not merged:** `TagsList` (digiKam), else `HierarchicalSubject` (lr), else `Keywords` (metadata.service.ts#L631-L655). [code]; [docs] IM/docs/docs/features/xmp-sidecars.md
- With MWG, `Keywords` also covers XMP `dc:subject`. [tested] If any `HierarchicalSubject` exists, flat `dc:subject` entries that are not repeated there do not become tags. [inferred]
- Hierarchy: `|` in `HierarchicalSubject` becomes a parent/child level. `/` also splits levels in `TagsList` and `Keywords` (IM/server/src/utils/tag.ts#L10-L22). [code]
- Extraction **replaces** the asset's tags with those from the file (metadata.service.ts#L657-L667). [code]
- Tag view must be enabled per user. [docs] IM/docs/docs/features/tags.md

## 5. Dates

Priority (metadata.service.ts#L44-L57) [code]:
`SubSecDateTimeOriginal`, `SubSecCreateDate`, `DateTimeOriginal`, `CreationDate`, `CreateDate`, `MediaCreateDate`, `DateTimeCreated`, `GPSDateTime`, `DateTimeUTC`, `SonyDateTime2`, `SourceImageCreateTime`.
With MWG, `DateTimeOriginal` also covers XMP `photoshop:DateCreated`. [tested] A sidecar that has any of these replaces all of them from the file (metadata.service.ts#L582-L600). [code]

| Case | Result | Evidence |
|---|---|---|
| Full date **and time** | Used. | [code] |
| Date without time (`1955:06:15`) | **Ignored.** The library parses it as `ExifDate`, and Immich accepts only `ExifDateTime` or a date-time string. | [code] EV/ReadTask.ts#L424-L455, metadata.service.ts#L59-L82; [tested] for ExifTool output |
| Year only, or year and month | Ignored. | [code] [tested] for output |
| `1955:00:00 00:00:00` | ExifTool refuses to write month 00. | [tested] |
| Before 1970 or before 1900 | Accepted by the parser; years 0 and 1 are rejected (EV/ExifDateTime.ts#L177). UI rendering of pre-1900 dates not verified. | [code] |
| No usable date | Falls back to the earliest of the stored creation date and the file's birth/modification time. For a library file, that means the **file date**. | [code] metadata.service.ts#L1059-L1072, library.service.ts#L418-L420 |
| Approximate ("circa") | No field or display support found. | [code] (absence) |

Time zones: a value without offset, in a file without GPS, is kept as wall-clock time (stored as UTC, no zone), and the web panel renders `localDateTime` in UTC, so no previous-day shift (metadata.service.ts#L1046-L1057, `web/.../DetailPanelDate.svelte`). With GPS tags, a zone is derived from the coordinates and applied to the same wall-clock time (metadata.repository.ts#L89-L99). Noon is a safe time for other software. [code] / [inferred]

The documentation table lists a somewhat different set of date tags from the code. Trust the code.

## 6. Sidecars

- Names: `photo.jpg.xmp` first, then `photo.xmp`. [docs] xmp-sidecars.md, [code] metadata.service.ts#L536-L554
- Precedence: sidecar tags override embedded tags of the same name (metadata.service.ts#L622-L624), with the description caveat in section 3. [code]
- Written by Immich, and only for fields edited in Immich: `Description`, `ImageDescription`, `DateTimeOriginal`, `GPSLatitude`, `GPSLongitude`, `Rating`, `TagsList` (metadata.service.ts#L482-L534). Target: the linked sidecar, else `<original>.xmp` next to the file. The original is not modified. [code]
- **Person names and faces are never written** to files or sidecars. An export feature was proposed in https://github.com/immich-app/immich/pull/30704, which was closed without merging. [code]
- A library scan compares only the media file's modification time, so a sidecar added or changed later needs **Sidecar > Discover** or **Sync** (library.service.ts#L571-L607). [code]

**Read-only external library.** The write fails, only a warning is logged, the property is unlocked anyway and extraction runs again, so the edit reverts to the file's value (metadata.repository.ts#L142-L152, metadata.service.ts#L525-L533, job.service.ts `SidecarWrite`). [code]

- [docs] "metadata edits will silently fail" (xmp-sidecars.md); the FAQ says these fields cannot be edited.
- [maintainer] In https://github.com/immich-app/immich/issues/10538 (open) maintainers explain that extraction overwrites the database with file values, for date, location and tags.

## 7. External libraries

| Event | Effect | Evidence |
|---|---|---|
| Move or rename, found by scan | Old asset goes offline (trashed), new asset is created. Albums, hand-given names and edits do not follow. Embedded names are imported again if import is on. | [docs] libraries.md; [code] library.service.ts#L407-L426 |
| Move or rename, with file watching on | The old asset record is **removed immediately**, not trashed (library.service.ts#L680-L692). Watching is off by default and marked experimental. | [code] |
| Content or metadata changed in place | Detected only if the modification time differs. Same asset, so albums stay. Metadata is re-read, `exif` faces are replaced, thumbnails and detection run again. ML faces no longer matched by a detection (for example after rotating the pixels) are removed with their assignments. | [code] library.service.ts#L601-L605, person.service.ts#L411-L446; [inferred] for the rotation case |
| File offline | Trashed. After the trash period (default 30 days) the record and its Immich-only data are deleted; the file is not touched. | [docs] libraries.md; [code] asset.service.ts#L279-L312 |
| Exclusion patterns | Yes, case-insensitive globs. Defaults cover `@eaDir`, `._*`, `#recycle`, `#snapshot`, `.stversions`, `.stfolder`. | [docs] libraries.md; [code] library.service.ts#L241-L248 |

A scan runs daily at midnight by default (config.dto.ts#L782-L790). Deleting a library deletes all its assets. [docs] An external library belongs to one user, fixed at creation; names are matched per owner. [docs] / [code]

## 8. Orientation

- No automatic detection of wrong orientation was found in the server or ML service. Immich applies EXIF `Orientation` when making previews (IM/server/src/repositories/media.repository.ts#L200-L201). [code] (absence)
- Rotate, mirror and crop are non-destructive: stored in the database, rendered as new derived images, original untouched, download gives the edited version by default. [docs] IM/docs/docs/features/editing.mdx; [code] asset.service.ts `editAsset`. This therefore works on read-only libraries in the sense that no write to the file is needed (not tested).
- Detection prefers the edited preview when one exists (asset-job.repository.ts#L246). How that interacts with faces stored in original coordinates was not analysed.

## 9. Persistence and backup

- Face boxes, embeddings and names live in PostgreSQL (`asset_face`, `face_search`, `person`). [code]
- Docs: the database holds file paths and user metadata and must be backed up, together with the files in `UPLOAD_LOCATION`. Dumps contain no photos. External library folders must be backed up and mounted at the same paths. [docs] IM/docs/docs/administration/backup-and-restore.md
- Automatic dump: on by default, daily at 02:00, 14 kept, in `UPLOAD_LOCATION/backups` (config.dto.ts#L588-L593). [code] [docs] Copying it elsewhere is up to the administrator.

## Implications for what to write into each JPEG [inferred]

1. Upright pixels with EXIF `Orientation` = 1, rotated **before** the file reaches the library.
2. `DateTimeOriginal` with a full date and a time (for example 12:00:00), also for approximate dates. Keep the real precision ("circa 1950s") in the description and in a tag, because Immich cannot express it.
3. The same description in EXIF `ImageDescription` and XMP `dc:description`, UTF-8.
4. One complete tag list in `TagsList`, or in `HierarchicalSubject` (`Event|...`, `People|...`), mirrored in `dc:subject` for other programs.
5. Person names without face boxes can only be tags: Immich creates a person only from a named region. Use exactly the same spelling and Unicode form as existing people.
6. If regions are written: MWG `RegionInfo` with `AppliedToDimensions`, stored-pixel coordinates, Type `Face`.
7. Treat the files as the source of truth and finish them before import; keep names stable.

## Unverified

- The end-to-end date behaviour of `exiftool-vendored` (only the code and ExifTool output were checked).
- Display and timeline behaviour for pre-1900 dates in web and mobile, especially with GPS-derived zones (local mean time offsets).
- The read-only edit revert, the face re-import effects and the duplicate creation on a running v3.4.2 server.
- How well the ML detector finds faces in scanned old prints, and whether desktop-written regions overlap enough (IoU > 0.5).
- Whether regions written by other photo programs carry `AppliedToDimensions`, and which coordinate convention those programs use.
- Detection and face boxes on assets edited (rotated) inside Immich.

## Smallest hands-on test

A disposable Immich v3.4.2 instance (face import is a server-wide setting), one external library mounted read-only, about ten synthetic JPEGs. Face steps need synthetic photorealistic faces, since blank images produce no detections.

1. Date variants: date only, date and noon, 1890 with and without GPS, no date. Check timeline position and panel.
2. Description with line breaks, accents and Hebrew; search for an accented word without the accent. Add a sidecar with only `dc:description`, run Sidecar Sync.
3. `HierarchicalSubject` plus an extra `dc:subject` word. Check which tags appear.
4. The same new name in several photos, with differing case; a region without `AppliedToDimensions`; one file with Orientation 6.
5. Enable import on already detected photos, one face named by hand under another spelling. Run Metadata All, then Face detection Refresh twice. Check duplicates, the hand-given name and `face_search_pkey` in the logs.
6. Add a new photo of an imported person without region; run recognition and see whether it is assigned.
7. Edit a description in the UI (read-only mount) and reload after a minute.
8. Rename one file, rotate another in place, rescan; compare albums and names.
