"""Local-folder scans: books sharing a folder name, and the scan endpoint's status."""
from app.database import get_session, ServerRepository, BookRepository, ReadingProgressRepository
from app.database.models import Collection
from app.local.scanner import local_book_id
from app.sync.scanner import ServerScanner


def _library(tmp_path):
    root = tmp_path / "lib"
    for author in ("Auteur X", "Auteur Y"):
        folder = root / author / "Tome 1"
        folder.mkdir(parents=True)
        (folder / "01.mp3").write_bytes(b"")
    solo = root / "Auteur Z" / "Germinal"
    solo.mkdir(parents=True)
    (solo / "01.mp3").write_bytes(b"")
    return root


def _no_online_lookup(monkeypatch):
    monkeypatch.setattr(
        ServerScanner, "_enrich_with_online_metadata",
        lambda self, title, author, description, cover, *a, **k: (description, cover, {}),
    )


def _local_books(session, root):
    return {b.id: b for b in BookRepository(session).get_by_server("local1")}


def test_books_sharing_a_folder_name_stay_distinct_and_scan_reports_success(client, db, tmp_path, monkeypatch):
    _no_online_lookup(monkeypatch)
    root = _library(tmp_path)
    ServerRepository(get_session()).create("local1", "local", "Dossier", str(root))

    resp = client.post("/api/servers/local1/scan")
    assert resp.get_json() == {"status": "scanned"}

    books = _local_books(get_session(), root)
    assert "local_Germinal" in books  # unique names keep their historical id
    tomes = [b for b in books.values() if b.title == "Tome 1"]
    assert len(tomes) == 2
    assert {b.author for b in tomes} == {"Auteur X", "Auteur Y"}


def test_legacy_shared_row_keeps_its_progress_on_the_folder_it_pointed_to(client, db, tmp_path, monkeypatch):
    _no_online_lookup(monkeypatch)
    root = _library(tmp_path)
    session = get_session()
    ServerRepository(session).create("local1", "local", "Dossier", str(root))
    from app.database.models import Library
    session.add(Library(id="local_local1", server_id="local1", name="Dossier", source="local"))
    session.commit()
    # What an older scan left: one row for both "Tome 1", pointing at Auteur Y's files.
    legacy_id = local_book_id(root / "Auteur Y" / "Tome 1")
    BookRepository(session).create(
        legacy_id, "local1", "local_local1", "Tome 1", author="Auteur Y",
        chapters=[{"title": "01", "duration": 0.0, "audio_file": str(root / "Auteur Y" / "Tome 1" / "01.mp3")}],
    )
    ReadingProgressRepository(session).update_progress(legacy_id, 0, 5.0, 50.0)
    session.add(Collection(id="c1", name="Séries", book_ids=[legacy_id], position=0))
    session.commit()

    assert client.post("/api/servers/local1/scan").get_json() == {"status": "scanned"}

    session = get_session()
    new_id = local_book_id(root / "Auteur Y" / "Tome 1", root)
    assert BookRepository(session).get_by_id(legacy_id) is None
    assert ReadingProgressRepository(session).get_or_create(new_id).progress_percent == 50.0
    assert session.get(Collection, "c1").book_ids == [new_id]
