"""Server-side privacy gate: nothing that identifies the family may be tracked.

Runs in CI as part of the required `test` check, so it applies to every commit
from any client, whatever local hooks or ignore rules were bypassed.
"""

import subprocess
from pathlib import PurePosixPath

PRIVATE_SUFFIXES = {
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".heic",
    ".gif",
    ".webp",
    ".bmp",
    ".xmp",
}
PRIVATE_NAMES = {
    "box.txt",
    "notes.csv",
    "manifest.csv",
    "backs.csv",
    "batch.yaml",
    "transcription-guide.md",
}
PRIVATE_DIRS = {"Raw", "Photos"}


def tracked_files():
    out = subprocess.run(
        ["git", "ls-files", "-z"],  # noqa: S607
        capture_output=True,
        check=True,
    ).stdout.decode()
    return [PurePosixPath(p) for p in out.split("\0") if p]


def is_private(path):
    return (
        path.suffix.lower() in PRIVATE_SUFFIXES
        or path.name in PRIVATE_NAMES
        or bool(PRIVATE_DIRS & set(path.parts))
    )


def test_no_private_file_is_tracked():
    bad = [str(p) for p in tracked_files() if is_private(p)]
    assert not bad, f"private data must never be committed: {bad}"


def test_the_detector_catches_private_paths():
    assert is_private(PurePosixPath("scans/0001_front.JPG"))
    assert is_private(PurePosixPath("Raw/box1/page_0001.tif"))
    assert is_private(PurePosixPath("notes.csv"))
    assert is_private(PurePosixPath("batch.yaml"))
    assert is_private(PurePosixPath("1987/trip/0007.jpg.xmp"))
    assert not is_private(PurePosixPath("photopipe.py"))
    assert not is_private(PurePosixPath("test/test_photopipe.py"))
