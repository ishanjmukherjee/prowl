"""Checks of index_file: that a missing or stale index is fetched, a right one
is left alone, and a wrong download never takes its place.

Usage: uv run --with pytest python -m pytest test_index_file.py
"""

import hashlib

import pytest

import index_file

DATA = b"the vectors"


@pytest.fixture
def index(tmp_path, monkeypatch):
    """An index directory whose pointer names DATA, served from a local folder."""
    served, home = tmp_path / "served", tmp_path / "index"
    (served / "index").mkdir(parents=True)
    home.mkdir()
    monkeypatch.setattr(index_file, "INDEX_DIR", home)
    monkeypatch.setattr(index_file, "VECTORS", home / "vectors.npy")
    monkeypatch.setattr(index_file, "POINTER", home / "vectors.sha256")
    monkeypatch.setattr(index_file, "PUBLIC", served.as_uri() + "/")
    sha256 = hashlib.sha256(DATA).hexdigest()
    index_file.POINTER.write_text(f"{sha256} {len(DATA)}\n")
    return served / index_file.key(sha256)


@pytest.mark.parametrize("before", [None, b"old", b"The vectors"])
def test_fetches_a_missing_or_stale_index(index, before):
    index.write_bytes(DATA)
    if before is not None:
        index_file.VECTORS.write_bytes(before)
    assert index_file.ensure().read_bytes() == DATA
    assert sorted(p.name for p in index_file.INDEX_DIR.iterdir()) == ["vectors.npy", "vectors.sha256"]


def test_a_right_index_is_not_fetched(index):
    index_file.VECTORS.write_bytes(DATA)
    assert index_file.ensure().read_bytes() == DATA


def test_a_wrong_download_is_refused(index):
    index.write_bytes(b"not them")
    index_file.VECTORS.write_bytes(b"old")
    with pytest.raises(SystemExit):
        index_file.ensure()
    assert index_file.VECTORS.read_bytes() == b"old"
    assert not list(index_file.INDEX_DIR.glob("*.part"))


def test_the_pointer_follows_the_file(index):
    index_file.VECTORS.write_bytes(b"new vectors")
    index_file.write_pointer()
    assert index_file.wanted() == index_file.digest(index_file.VECTORS)
