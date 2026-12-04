"""Loading speed and stability: timeouts, cover cache, light book list,
grouped Audiobookshelf requests, book page not waiting on the source server."""
import time

import pytest

from app.clients.audiobookshelf_client import AudiobookshelfClient, REQUEST_TIMEOUT, _TimeoutSession
from app.database import get_session
from app.database.models import Book


class _Resp:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _abs_client(get):
    client = AudiobookshelfClient.__new__(AudiobookshelfClient)
    client.url = "http://abs"
    client.auth_token = "T"
    client._author_cache = {}

    class _Session:
        def __init__(self):
            self.calls = []

        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            return get(url, **kwargs)

    client.session = _Session()
    return client


def test_abs_requests_get_a_default_timeout(monkeypatch):
    seen = {}

    def fake_request(self, *args, **kwargs):
        seen.update(kwargs)
        return None

    monkeypatch.setattr("requests.Session.request", fake_request)
    _TimeoutSession().get("http://abs/ping")
    assert seen["timeout"] == REQUEST_TIMEOUT
    _TimeoutSession().get("http://abs/ping", timeout=99)
    assert seen["timeout"] == 99


def test_user_progress_asks_for_one_item_and_handles_404_and_401():
    client = _abs_client(lambda url, **k: _Resp(200, {"currentTime": 42.0, "isFinished": False}))
    assert client.get_user_progress("item1")["position_seconds"] == 42.0
    assert client.session.calls[0][0] == "http://abs/api/me/progress/item1"

    assert _abs_client(lambda url, **k: _Resp(404)).get_user_progress("item1") is None
    with pytest.raises(PermissionError):
        _abs_client(lambda url, **k: _Resp(401)).get_user_progress("item1")


def _abs_item(item_id, with_files=True):
    media = {"metadata": {"title": item_id, "authors": [{"name": "A"}]}}
    if with_files:
        media["audioFiles"] = [{"ino": "1", "duration": 10.0}]
    return {"id": item_id, "media": media}


def test_library_items_come_in_one_expanded_request():
    def get(url, **kwargs):
        if url.endswith("/items"):
            assert kwargs["params"] == {"expanded": 1}
            return _Resp(200, {"results": [_abs_item("x"), _abs_item("y", with_files=False)]})
        assert url == "http://abs/api/items/y"   # only the item missing its files is fetched alone
        return _Resp(200, _abs_item("y"))

    client = _abs_client(get)
    books = client.get_audiobooks("lib")
    assert [b["id"] for b in books] == ["abs_x", "abs_y"]
    assert len(client.session.calls) == 2


def test_light_book_list_leaves_out_long_texts(client, seed_book):
    book_id = seed_book()
    session = get_session()
    book = session.query(Book).filter_by(id=book_id).first()
    book.description = "<p>Long</p>"
    book.extra_metadata = {"author_bio": "Bio"}
    session.commit()

    full = client.get("/api/books").get_json()[0]
    assert full["description"] == "<p>Long</p>" and full["author_bio"] == "Bio"
    light = client.get("/api/books?light=1").get_json()[0]
    assert "description" not in light and "author_bio" not in light
    assert light["title"] == "Test Book"


class _ImageUpstream:
    status_code = 200
    headers = {"Content-Type": "image/jpeg"}

    def iter_content(self, chunk_size=65536):
        yield b"JPEGDATA"

    def close(self):
        pass


def test_cover_proxy_resizes_caches_and_versions(client, seed_book, monkeypatch, tmp_path):
    monkeypatch.setattr("app.api.covers.IMAGE_CACHE_DIR", tmp_path / "images")
    book_id = seed_book(server_type="audiobookshelf", url="http://nas.local:13378")
    session = get_session()
    session.query(Book).filter_by(id=book_id).first().cover_url = \
        "http://nas.local:13378/api/items/1/cover?token=SECRET"
    session.commit()

    fetched = []

    def fake_get(url, **kwargs):
        fetched.append(url)
        return _ImageUpstream()

    monkeypatch.setattr("app.api.covers.requests.get", fake_get)

    cover_url = client.get(f"/api/books/{book_id}").get_json()["cover_url"]
    assert "/cover-proxy?v=" in cover_url

    first = client.get(f"/api/books/{book_id}/cover-proxy")
    second = client.get(f"/api/books/{book_id}/cover-proxy")
    assert first.data == second.data == b"JPEGDATA"
    assert len(fetched) == 1                      # second one came from the disk cache
    assert "width=400" in fetched[0]
    assert "max-age" in second.headers["Cache-Control"]


def test_known_books_are_not_looked_up_online_again(monkeypatch):
    from app.sync.scanner import ServerScanner

    calls = []
    monkeypatch.setattr("app.utils.online_metadata.fetch_author_info_online",
                        lambda *a, **k: calls.append("author") or {})
    monkeypatch.setattr("app.utils.online_metadata.fetch_book_info_online",
                        lambda *a, **k: calls.append("book") or {})
    scanner = ServerScanner()

    description, cover, extra = scanner._enrich_with_online_metadata("T", "A", None, None, {})
    assert calls == ["author", "book"] and extra["online_lookup_done"]

    previous = Book(id="b", description="Found before", cover_url="http://c",
                    extra_metadata={"online_lookup_done": True, "author_bio": "Bio"})
    calls.clear()
    description, cover, extra = scanner._enrich_with_online_metadata("T", "A", None, None, {}, previous=previous)
    assert calls == []
    assert (description, cover, extra["author_bio"]) == ("Found before", "http://c", "Bio")


def test_book_page_does_not_wait_for_a_slow_source_server(client, seed_book, monkeypatch):
    book_id = seed_book()
    monkeypatch.setattr("app.api.books.RECONCILE_BUDGET_SECONDS", 0.2)
    monkeypatch.setattr("app.api.books.progress_sync.reconcile_progress", lambda _id: time.sleep(3))
    started = time.monotonic()
    assert client.get(f"/api/books/{book_id}").status_code == 200
    assert time.monotonic() - started < 2
