"""Tests use synthetic images generated here. Never a real print."""

import os

import numpy as np
import pytest
from PIL import Image, ImageDraw

import photopipe

PAPER = (225, 215, 190)


def make_page(path, *, dark, size=(400, 300), mtime_ns=None):
    """Write a plain jpeg: dark = photo side, otherwise light paper side."""
    colour = (60, 70, 80) if dark else PAPER
    Image.new("RGB", size, colour).save(path, quality=95)
    if mtime_ns is not None:
        os.utime(path, ns=(mtime_ns, mtime_ns))


def make_back(path, *, strokes):
    """A paper back with `strokes` short dark marks in a text-like line."""
    im = Image.new("RGB", (1000, 700), PAPER)
    d = ImageDraw.Draw(im)
    for i in range(strokes):
        x = 200 + i * 40
        d.rectangle((x, 300, x + 8, 340), fill=(40, 40, 120))
    im.save(path, quality=95)


# ---------------------------------------------------------------- pair

def test_pair_dry_run_changes_nothing(tmp_path, capsys):
    make_page(tmp_path / "page_0001.jpg", dark=False, mtime_ns=1_000_000_000)
    make_page(tmp_path / "page_0002.jpg", dark=True, mtime_ns=1_030_000_000)
    assert photopipe.main(["pair", str(tmp_path)]) == 0
    assert "Dry run: 1 pairs" in capsys.readouterr().out
    assert (tmp_path / "page_0001.jpg").exists()
    assert not (tmp_path / "manifest.csv").exists()


def test_pair_apply_picks_the_darker_side_as_front(tmp_path):
    make_page(tmp_path / "page_0001.jpg", dark=False, mtime_ns=1_000_000_000)
    make_page(tmp_path / "page_0002.jpg", dark=True, mtime_ns=1_030_000_000)
    assert photopipe.main(["pair", str(tmp_path), "--apply"]) == 0
    front = np.asarray(Image.open(tmp_path / "0001_front.jpg"))
    back = np.asarray(Image.open(tmp_path / "0001_back.jpg"))
    assert front.mean() < back.mean()
    manifest = (tmp_path / "manifest.csv").read_text()
    assert "back_first" in manifest


def test_pair_stops_on_odd_page_count(tmp_path, capsys):
    for n in (1, 2, 3):
        make_page(tmp_path / f"page_000{n}.jpg", dark=n == 2)
    assert photopipe.main(["pair", str(tmp_path), "--apply"]) == 1
    assert "odd page count" in capsys.readouterr().out
    assert (tmp_path / "page_0001.jpg").exists()


def test_pair_stops_when_sides_were_not_scanned_together(tmp_path, capsys):
    make_page(tmp_path / "page_0001.jpg", dark=False, mtime_ns=1_000_000_000)
    make_page(tmp_path / "page_0002.jpg", dark=True, mtime_ns=3_000_000_000)
    assert photopipe.main(["pair", str(tmp_path), "--apply"]) == 1
    assert "probably not the same print" in capsys.readouterr().out
    assert (tmp_path / "page_0002.jpg").exists()


def test_pair_stops_when_both_sides_look_alike(tmp_path, capsys):
    make_page(tmp_path / "page_0001.jpg", dark=False, mtime_ns=1_000_000_000)
    make_page(tmp_path / "page_0002.jpg", dark=False, mtime_ns=1_030_000_000)
    assert photopipe.main(["pair", str(tmp_path), "--apply"]) == 1
    assert "cannot tell the photo side" in capsys.readouterr().out


def test_pair_stops_on_undecodable_file(tmp_path, capsys):
    make_page(tmp_path / "page_0001.jpg", dark=False)
    (tmp_path / "page_0002.jpg").write_bytes(b"not a jpeg")
    assert photopipe.main(["pair", str(tmp_path), "--apply"]) == 1
    assert "does not decode" in capsys.readouterr().out


def test_pair_numbers_continue_after_existing_pairs(tmp_path):
    make_page(tmp_path / "0007_front.jpg", dark=True)
    make_page(tmp_path / "page_0001.jpg", dark=False, mtime_ns=1_000_000_000)
    make_page(tmp_path / "page_0002.jpg", dark=True, mtime_ns=1_030_000_000)
    assert photopipe.main(["pair", str(tmp_path), "--apply"]) == 0
    assert (tmp_path / "0008_front.jpg").exists()


# ---------------------------------------------------------------- classify

def test_classify_blank_back(tmp_path):
    make_back(tmp_path / "0001_back.jpg", strokes=0)
    assert photopipe.classify_back(tmp_path / "0001_back.jpg")["verdict"] == "blank"


def test_classify_marked_back(tmp_path):
    make_back(tmp_path / "0001_back.jpg", strokes=12)
    assert photopipe.classify_back(tmp_path / "0001_back.jpg")["verdict"] == "marked"


def test_classify_writes_csv_and_debug_overlay(tmp_path):
    make_back(tmp_path / "0001_back.jpg", strokes=0)
    make_back(tmp_path / "0002_back.jpg", strokes=12)
    debug = tmp_path / "dbg"
    assert photopipe.main(["classify", str(tmp_path), "--debug", str(debug)]) == 0
    rows = (tmp_path / "backs.csv").read_text().splitlines()
    assert len(rows) == 3
    assert len(list(debug.glob("*_debug.jpg"))) == 2


def test_classify_without_backs_fails(tmp_path, capsys):
    assert photopipe.main(["classify", str(tmp_path)]) == 1
    assert "Run 'pair --apply' first" in capsys.readouterr().out


def test_originals_are_never_rewritten(tmp_path):
    make_back(tmp_path / "0001_back.jpg", strokes=12)
    before = (tmp_path / "0001_back.jpg").read_bytes()
    photopipe.main(["classify", str(tmp_path)])
    assert (tmp_path / "0001_back.jpg").read_bytes() == before


@pytest.mark.parametrize("cmd", ["pair", "classify"])
def test_commands_are_registered(cmd):
    with pytest.raises(SystemExit) as e:
        photopipe.main([cmd, "--help"])
    assert e.value.code == 0


# ---------------------------------------------------------------- scan

class FakeRun:
    """Stands in for subprocess.run: records the command, writes fake pages."""

    def __init__(self, pages=2, returncode=0):
        self.pages, self.returncode, self.calls = pages, returncode, []

    def __call__(self, cmd, **_kwargs):
        self.calls.append(cmd)
        batch = next(a for a in cmd if a.startswith("--batch="))
        start = int(next(a for a in cmd if a.startswith("--batch-start=")).split("=")[1])
        for n in range(start, start + self.pages):
            make_page(batch.removeprefix("--batch=") % n, dark=n % 2 == 0)
        return type("R", (), {"returncode": self.returncode})()


@pytest.fixture
def fake_scanner(monkeypatch):
    run = FakeRun()
    monkeypatch.setattr(photopipe.subprocess, "run", run)
    monkeypatch.setattr(photopipe.shutil, "which", lambda _name: "/usr/bin/scanimage")
    monkeypatch.delenv("PHOTOPIPE_SCANNER", raising=False)
    return run


def test_scan_command_uses_the_documented_settings(tmp_path):
    cmd = photopipe.build_scan_command("dev:1", tmp_path)
    for expected in ("-d", "dev:1", "--duplex=yes", "--double-feed-detection", "Thin"):
        assert expected in cmd
    assert cmd[cmd.index("--resolution") + 1] == "600"
    assert cmd[cmd.index("--scan-area") + 1] == "Auto Detect"
    assert cmd[cmd.index("--mode") + 1] == "Color"
    assert not any("skip-blankpages" in a for a in cmd)  # it breaks the pairing
    assert f"--batch={tmp_path}/page_%04d.jpg" in cmd


def test_scan_is_a_dry_run_unless_applied(tmp_path, fake_scanner, capsys):
    box = tmp_path / "box1"
    assert photopipe.main(["scan", str(box), "--device", "dev:1"]) == 0
    assert fake_scanner.calls == []
    assert not box.exists()
    assert "Dry run" in capsys.readouterr().out


def test_scan_apply_runs_scanimage_into_the_box(tmp_path, fake_scanner):
    box = tmp_path / "box1"
    assert photopipe.main(["scan", str(box), "--device", "dev:1", "--apply"]) == 0
    assert len(fake_scanner.calls) == 1
    assert sorted(p.name for p in box.iterdir()) == ["page_0001.jpg", "page_0002.jpg"]


def test_scan_reads_the_device_from_the_environment(tmp_path, fake_scanner, monkeypatch):
    monkeypatch.setenv("PHOTOPIPE_SCANNER", "env:dev")
    assert photopipe.main(["scan", str(tmp_path / "b"), "--apply"]) == 0
    assert "env:dev" in fake_scanner.calls[0]


def test_scan_needs_a_device(tmp_path, fake_scanner, capsys):
    assert photopipe.main(["scan", str(tmp_path / "b"), "--apply"]) == 1
    assert "PHOTOPIPE_SCANNER" in capsys.readouterr().out
    assert fake_scanner.calls == []


def test_scan_refuses_a_box_that_already_has_scans(tmp_path, fake_scanner, capsys):
    make_page(tmp_path / "page_0001.jpg", dark=False)
    assert photopipe.main(["scan", str(tmp_path), "--device", "d", "--apply"]) == 1
    assert "already has scans" in capsys.readouterr().out
    assert fake_scanner.calls == []


def test_scan_refuses_a_box_with_paired_scans(tmp_path, fake_scanner):
    make_page(tmp_path / "0001_front.jpg", dark=True)
    assert photopipe.main(["scan", str(tmp_path), "--device", "d", "--apply"]) == 1
    assert fake_scanner.calls == []


def test_scan_add_continues_a_paired_batch(tmp_path, fake_scanner):
    make_page(tmp_path / "0001_front.jpg", dark=False)
    make_page(tmp_path / "0001_back.jpg", dark=True)
    args = ["scan", str(tmp_path), "--device", "d", "--add", "--apply"]
    assert photopipe.main(args) == 0
    assert "--batch-start=3" in fake_scanner.calls[0]
    assert (tmp_path / "page_0003.jpg").exists()
    assert (tmp_path / "0001_front.jpg").exists()  # the old scans are untouched


def test_scan_add_still_refuses_loose_pages(tmp_path, fake_scanner, capsys):
    make_page(tmp_path / "0001_front.jpg", dark=False)
    make_page(tmp_path / "page_0003.jpg", dark=False)
    args = ["scan", str(tmp_path), "--device", "d", "--add", "--apply"]
    assert photopipe.main(args) == 1
    assert fake_scanner.calls == []


def test_scan_add_needs_a_paired_batch(tmp_path, fake_scanner, capsys):
    args = ["scan", str(tmp_path / "new"), "--device", "d", "--add", "--apply"]
    assert photopipe.main(args) == 1
    assert "nothing to add to" in capsys.readouterr().out
    assert fake_scanner.calls == []


def test_scan_prints_fails_when_the_page_count_is_not_twice_the_prints(
    tmp_path, fake_scanner, capsys
):
    args = ["scan", str(tmp_path / "b"), "--device", "d", "--prints", "2", "--apply"]
    assert photopipe.main(args) == 1  # 1 print scanned: 2 pages, 4 expected
    assert "Expected 4 pages for 2 prints but got 2" in capsys.readouterr().out


def test_scan_prints_passes_when_the_count_matches(tmp_path, fake_scanner):
    args = ["scan", str(tmp_path / "b"), "--device", "d", "--prints", "1", "--apply"]
    assert photopipe.main(args) == 0


def test_scan_mixed_sizes_skips_the_size_warning(tmp_path, fake_scanner, monkeypatch, capsys):
    fake_scanner.pages = 4
    box = tmp_path / "b"
    orig = fake_scanner.__call__

    def run(cmd, **kw):
        res = orig(cmd, **kw)
        make_page(box / "page_0004.jpg", dark=True, size=(1200, 900))
        return res

    monkeypatch.setattr(photopipe.subprocess, "run", run)
    args = ["scan", str(box), "--device", "d", "--mixed-sizes", "--apply"]
    assert photopipe.main(args) == 0
    assert "usual size" not in capsys.readouterr().out


def test_scan_fails_without_scanimage(tmp_path, fake_scanner, monkeypatch, capsys):
    monkeypatch.setattr(photopipe.shutil, "which", lambda _name: None)
    assert photopipe.main(["scan", str(tmp_path / "b"), "--device", "d", "--apply"]) == 1
    assert "scanimage not found" in capsys.readouterr().out


def test_scan_reports_a_scanner_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(photopipe.subprocess, "run", FakeRun(pages=0, returncode=7))
    monkeypatch.setattr(photopipe.shutil, "which", lambda _name: "/usr/bin/scanimage")
    assert photopipe.main(["scan", str(tmp_path / "b"), "--device", "d", "--apply"]) == 1
    assert "exit code 7" in capsys.readouterr().out


def test_scan_fails_when_no_pages_came_out(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(photopipe.subprocess, "run", FakeRun(pages=0))
    monkeypatch.setattr(photopipe.shutil, "which", lambda _name: "/usr/bin/scanimage")
    assert photopipe.main(["scan", str(tmp_path / "b"), "--device", "d", "--apply"]) == 1
    assert "no pages" in capsys.readouterr().out


def test_scan_warns_about_an_all_black_page(tmp_path, fake_scanner, monkeypatch, capsys):
    fake_scanner.pages = 4
    box = tmp_path / "b"
    orig = fake_scanner.__call__

    def run(cmd, **kw):
        res = orig(cmd, **kw)
        Image.new("RGB", (400, 300), (0, 0, 0)).save(box / "page_0003.jpg")
        return res

    monkeypatch.setattr(photopipe.subprocess, "run", run)
    assert photopipe.main(["scan", str(box), "--device", "d", "--apply"]) == 0
    out = capsys.readouterr().out
    assert "page_0003.jpg is almost black" in out
    assert "page_0001.jpg is almost" not in out


def test_scan_warns_about_a_page_far_from_the_usual_size(
    tmp_path, fake_scanner, monkeypatch, capsys
):
    fake_scanner.pages = 4
    box = tmp_path / "b"
    orig = fake_scanner.__call__

    def run(cmd, **kw):
        res = orig(cmd, **kw)
        make_page(box / "page_0004.jpg", dark=True, size=(1200, 900))
        return res

    monkeypatch.setattr(photopipe.subprocess, "run", run)
    assert photopipe.main(["scan", str(box), "--device", "d", "--apply"]) == 0
    assert "page_0004.jpg is 9.0x the usual size" in capsys.readouterr().out


def test_scan_leaves_no_empty_folder_when_the_device_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(photopipe.shutil, "which", lambda _n: "/usr/bin/scanimage")
    monkeypatch.setattr(photopipe.subprocess, "run",
                        lambda cmd, **_k: type("R", (), {"returncode": 1})())
    box = tmp_path / "b"
    assert photopipe.main(["scan", str(box), "--device", "d", "--apply"]) == 1
    assert not box.exists()


# ---------------------------------------------------------------- review

def make_faint_back(path):
    """Paper with faint pencil-like strokes in one corner only."""
    im = Image.new("RGB", (1000, 700), PAPER)
    d = ImageDraw.Draw(im)
    for i in range(8):
        x = 600 + i * 30
        d.rectangle((x, 450, x + 6, 490), fill=(PAPER[0] - 40, PAPER[1] - 40, PAPER[2] - 35))
    im.save(path, quality=95)


def test_review_crops_to_the_writing_and_boosts_contrast(tmp_path):
    make_faint_back(tmp_path / "0001_back.jpg")
    assert photopipe.main(["review", str(tmp_path)]) == 0
    out = Image.open(tmp_path / "working" / "review" / "0001_back.jpg")
    assert out.width < 300 and out.height < 150  # cropped from 500x350 (draft decode)
    arr = np.asarray(out).astype(float)
    assert arr.max() - arr.min() > 100  # faint strokes now stand out


def test_review_keeps_the_whole_page_when_there_is_no_writing(tmp_path, capsys):
    Image.new("RGB", (1000, 700), PAPER).save(tmp_path / "0001_back.jpg")
    assert photopipe.main(["review", str(tmp_path)]) == 0
    assert "no writing found" in capsys.readouterr().out
    # JPEG draft decoding halves this small test image; a crop would be far narrower
    assert Image.open(tmp_path / "working" / "review" / "0001_back.jpg").width == 500


def test_review_writes_contact_sheets_and_leaves_scans_alone(tmp_path):
    for n in range(1, 14):
        make_faint_back(tmp_path / f"{n:04d}_back.jpg")
    before = (tmp_path / "0001_back.jpg").read_bytes()
    assert photopipe.main(["review", str(tmp_path)]) == 0
    review = tmp_path / "working" / "review"
    assert sorted(p.name for p in review.glob("contact_*.jpg")) == [
        "contact_01.jpg", "contact_02.jpg"]  # 12 per sheet
    assert (tmp_path / "0001_back.jpg").read_bytes() == before


def test_review_needs_backs(tmp_path):
    assert photopipe.main(["review", str(tmp_path)]) == 1


def make_pencil_back(path, *, strokes, drop, noise=True):
    """Paper with paper-grain noise and `strokes` faint marks (drop = how much darker)."""
    rng = np.random.default_rng(1)
    arr = np.full((700, 1000, 3), PAPER, np.float32)
    if noise:
        arr += rng.normal(0, 2.5, arr.shape[:2])[..., None]
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for i in range(strokes):
        x = 200 + i * 40
        col = tuple(int(c - 255 * drop) for c in PAPER)
        d.rectangle((x, 300, x + 8, 340), fill=col)
    im.save(path, quality=95)


def test_classify_does_not_call_faint_pencil_blank(tmp_path, capsys):
    make_pencil_back(tmp_path / "0001_back.jpg", strokes=8, drop=0.08)
    assert photopipe.main(["classify", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert " blank " not in out
    assert "FAINT writing" in out


def test_classify_still_calls_a_clean_noisy_back_blank(tmp_path, capsys):
    make_pencil_back(tmp_path / "0001_back.jpg", strokes=0, drop=0.0)
    assert photopipe.main(["classify", str(tmp_path)]) == 0
    assert " blank " in capsys.readouterr().out
