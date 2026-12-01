"""Chapters embedded in a single audio file (m4b): reading, scanning,
Audiobookshelf mapping and remapping saved positions on a layout change."""
import shutil
import subprocess

import pytest

from app.clients.audiobookshelf_client import AudiobookshelfClient
from app.database import get_session, BookRepository, ReadingProgressRepository
from app.database.repositories import BookmarkRepository
from app.local.scanner import LocalAudiobookScanner
from app.utils.chapters import (
    chapter_offset, chapters_layout_changed, parse_ffmetadata_chapters,
    read_embedded_chapters, remap_position, _normalize,
)

FFMETADATA = """;FFMETADATA1
title=Livre
[CHAPTER]
TIMEBASE=1/1000
START=0
END=2000
title=Prologue
[CHAPTER]
TIMEBASE=1/1000
START=2000
END=5000
title=Un\\=deux
"""


def test_parse_ffmetadata_chapters():
    assert parse_ffmetadata_chapters(FFMETADATA) == [
        {"title": "Prologue", "start": 0.0, "end": 2.0},
        {"title": "Un=deux", "start": 2.0, "end": 5.0},
    ]


def test_normalize_fills_ends_and_rejects_single_marker():
    raw = [{"title": "B", "start": 60.0}, {"title": "A", "start": 0.0}]
    assert _normalize(raw, 100.0) == [
        {"title": "A", "start": 0.0, "end": 60.0},
        {"title": "B", "start": 60.0, "end": 100.0},
    ]
    assert _normalize([{"title": "Seul", "start": 0.0}], 100.0) == []
    # No file duration and no explicit end for the last chapter: unusable
    assert _normalize(raw, None) == []


def test_chapter_offset_only_for_embedded_chapters():
    assert chapter_offset({"start": 0.0, "audio_file": "a.mp3"}) == 0.0
    assert chapter_offset({"start": 12.5, "end": 20.0}) == 12.5
    assert chapter_offset(None) == 0.0


def test_remap_position_single_file_to_embedded_chapters():
    old = [{"duration": 300.0}]
    new = [{"duration": 100.0, "start": 0.0, "end": 100.0},
           {"duration": 200.0, "start": 100.0, "end": 300.0}]
    assert chapters_layout_changed(old, new)
    assert remap_position(old, new, 0, 150.0) == (1, 50.0)
    assert not chapters_layout_changed(new, [dict(c) for c in new])


@pytest.fixture()
def m4b_book(tmp_path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not available")
    book_dir = tmp_path / "Auteur" / "Livre"
    book_dir.mkdir(parents=True)
    meta = tmp_path / "meta.txt"
    meta.write_text(FFMETADATA, encoding="utf-8")
    out = book_dir / "livre.m4b"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono",
         "-i", str(meta), "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1",
         "-t", "5", "-c:a", "aac", "-b:a", "32k", str(out)],
        check=True, timeout=60,
    )
    return tmp_path, out


def test_read_embedded_chapters_from_real_m4b(m4b_book):
    _, path = m4b_book
    chapters = read_embedded_chapters(path, 5.0)
    assert [c["title"] for c in chapters] == ["Prologue", "Un=deux"]
    assert chapters[1]["start"] == pytest.approx(2.0)
    assert chapters[1]["end"] == pytest.approx(5.0, abs=0.1)


def test_local_scanner_expands_m4b_chapters(m4b_book):
    root, path = m4b_book
    book = LocalAudiobookScanner()._scan_audiobook_folder(path.parent, root)
    assert [c["title"] for c in book.chapters] == ["Prologue", "Un=deux"]
    assert [c["index"] for c in book.chapters] == [0, 1]
    assert all(c["audio_file"] == str(path) for c in book.chapters)
    assert book.chapters[1]["start"] == pytest.approx(2.0)
    assert book.chapters[0]["duration"] == pytest.approx(2.0)


def test_audiobookshelf_single_file_uses_media_chapters():
    file_chapter = {"id": "ino1", "audio_file": "http://abs/file"}
    abs_chapters = [
        {"id": 1, "start": 100.0, "end": 250.0, "title": "Deux"},
        {"id": 0, "start": 0.0, "end": 100.0, "title": ""},
    ]
    chapters = AudiobookshelfClient._embedded_chapters(abs_chapters, file_chapter)
    assert [(c["title"], c["start"], c["end"], c["duration"]) for c in chapters] == [
        ("Chapitre 1", 0.0, 100.0, 100.0),
        ("Deux", 100.0, 250.0, 150.0),
    ]
    assert all(c["audio_file"] == "http://abs/file" for c in chapters)
    assert AudiobookshelfClient._embedded_chapters(abs_chapters[:1], file_chapter) == []


def test_rescan_remaps_progress_and_bookmarks(seed_book):
    book_id = seed_book(durations=(300.0,))
    session = get_session()
    ReadingProgressRepository(session).update_progress(book_id, 0, 150.0, 50.0)
    BookmarkRepository(session).create(book_id, 0, 250.0, "Marque")

    expanded = [
        {"title": "A", "index": 0, "duration": 100.0, "start": 0.0, "end": 100.0, "audio_file": "/tmp/ch0.mp3"},
        {"title": "B", "index": 1, "duration": 200.0, "start": 100.0, "end": 300.0, "audio_file": "/tmp/ch0.mp3"},
    ]
    BookRepository(session).create(book_id, "srv1", "lib1", "Test Book", duration=300.0, chapters=expanded)

    check = get_session()
    progress = ReadingProgressRepository(check).get_or_create(book_id)
    assert (progress.current_chapter_index, progress.position_seconds) == (1, 50.0)
    bookmark = BookmarkRepository(check).get_by_book(book_id)[0]
    assert (bookmark.chapter_index, bookmark.position_seconds) == (1, 150.0)


class _FakeMediaPlayer:
    def __init__(self):
        self.times = []

    def set_time(self, ms):
        self.times.append(ms)

    def audio_set_volume(self, v): pass
    def set_rate(self, r): pass
    def set_equalizer(self, eq): pass


class _FakeListPlayer:
    def __init__(self):
        self.mp = _FakeMediaPlayer()
        self.media_lists = 0

    def get_media_player(self): return self.mp
    def set_media_list(self, ml): self.media_lists += 1
    def play(self): pass
    def stop(self): pass
    def pause(self): pass


def test_vlc_embedded_chapters_seek_within_the_same_file(tmp_path):
    from app.models import Audiobook
    from app.player.vlc_player import VLCPlayer

    audio = tmp_path / "livre.m4b"
    audio.write_bytes(b"x")
    chapters = [
        {"title": "A", "index": 0, "duration": 100.0, "start": 0.0, "end": 100.0, "audio_file": str(audio)},
        {"title": "B", "index": 1, "duration": 200.0, "start": 100.0, "end": 300.0, "audio_file": str(audio)},
    ]
    book = Audiobook(id="b", library_id="l", title="Livre", author="X", chapters=chapters)

    player = VLCPlayer()
    player._stop_update_thread = True
    fake = _FakeListPlayer()
    player.player = fake

    assert player.play(book, chapters[0], 10.0)
    assert fake.media_lists == 1 and fake.mp.times == [10_000]

    # Next chapter: same file -> seek to its absolute offset, no reload
    assert player.next_chapter()
    assert fake.media_lists == 1
    assert fake.mp.times[-1] == 100_000
    assert player.get_duration() == 200.0

    # Seeks are relative to the chapter
    assert player.seek(30.0)
    assert fake.mp.times[-1] == 130_000
