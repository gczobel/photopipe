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
