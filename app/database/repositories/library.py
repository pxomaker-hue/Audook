"""Servers and books."""

from typing import Optional, List, Dict, Any
from datetime import datetime
import uuid
from sqlalchemy.orm import Session

from app.database.models import (
    Server, Library, Book, ReadingProgress, ReadingHistory,
    SyncLog, Device, Bookmark, AppSettings, EqualizerPreset, Collection
)
from app.utils import logger
from app.utils.chapters import chapters_layout_changed, remap_position
from app.database.repositories.base import BaseRepository, _UNSET


class ServerRepository(BaseRepository):
    """Operations on Server model"""

    def create(self, server_id: str, type: str, name: str, url: str, api_key: str = None,
               username: str = None, password: str = None, remote_url: str = None) -> Server:
        """Create a new server"""
        server = Server(
            id=server_id, type=type, name=name, url=url,
            api_key=api_key, username=username, password=password,
            remote_url=remote_url
        )
        self.session.add(server)
        self.session.commit()
        logger.info(f"Created server: {name}")
        return server

    def get_all(self) -> List[Server]:
        """Get all servers"""
        return self.session.query(Server).all()

    def get_by_id(self, server_id: str) -> Optional[Server]:
        """Get server by ID"""
        return self.session.query(Server).filter_by(id=server_id).first()

    def update_sync_timestamp(self, server_id: str):
        """Update last sync timestamp"""
        server = self.get_by_id(server_id)
        if server:
            server.last_sync = datetime.utcnow()
            self.session.commit()

    def set_remote_access(self, server_id: str, remote_url=_UNSET, use_remote: bool = None) -> Optional[Server]:
        """Update the remote (Audiobookshelf) address and/or which one
        (local `url` vs `remote_url`) is currently active. remote_url left
        at its default (_UNSET) leaves the stored value untouched; passing
        None/'' explicitly clears it."""
        server = self.get_by_id(server_id)
        if not server:
            return None
        if remote_url is not _UNSET:
            server.remote_url = remote_url or None
        if use_remote is not None:
            server.use_remote = use_remote
        self.session.commit()
        return server

    def set_hidden(self, server_id: str, hidden: bool) -> Optional[Server]:
        """Hide/show this server's books in the library views, without
        touching any synced data - see Book queries filtering on this."""
        server = self.get_by_id(server_id)
        if not server:
            return None
        server.hidden = hidden
        self.session.commit()
        return server

    def get_hidden_server_ids(self) -> set:
        """Server ids currently hidden - used to filter book listings."""
        rows = self.session.query(Server.id).filter_by(hidden=True).all()
        return {row[0] for row in rows}

    @staticmethod
    def active_url(server: Server) -> str:
        """The address to actually connect to right now, honoring the
        local/remote toggle - falls back to the local url if "remote" is
        selected but none was ever set."""
        if server.use_remote and server.remote_url:
            return server.remote_url
        return server.url

    def delete(self, server_id: str):
        """Delete a server"""
        server = self.get_by_id(server_id)
        if server:
            self.session.delete(server)
            self.session.commit()
            logger.info(f"Deleted server: {server.name}")


class BookRepository(BaseRepository):
    """Operations on Book model"""

    # Fields inside extra_metadata (as opposed to real columns) that can be
    # locked against being overwritten by a scan - see `manual_overrides`.
    _EXTRA_METADATA_LOCKABLE_FIELDS = ("author_bio", "author_photo", "series", "series_sequence", "genre")

    def create(self, book_id: str, server_id: str, library_id: str, title: str,
               author: str = None, narrator: str = None, description: str = None, duration: float = 0.0,
               chapters: dict = None, cover_url: str = None, extra_metadata: dict = None) -> Book:
        """Create or update a book from a scan (idempotent across re-scans).

        Fields the user has manually edited (tracked via
        extra_metadata.manual_overrides) are preserved instead of being
        overwritten by the freshly-scanned source data.
        """
        book = self.get_by_id(book_id)
        existing_extra = (book.extra_metadata or {}) if book else {}
        overrides = set(existing_extra.get("manual_overrides") or [])

        if book is None:
            book = Book(id=book_id)
            self.session.add(book)

        book.server_id = server_id
        book.library_id = library_id
        if "title" not in overrides:
            book.title = title
        if "author" not in overrides:
            book.author = author
        if "narrator" not in overrides:
            book.narrator = narrator
        if "description" not in overrides:
            book.description = description
        book.duration = duration
        old_chapters = list(book.chapters or [])
        book.chapters = chapters or []
        if old_chapters and chapters_layout_changed(old_chapters, book.chapters):
            self._remap_saved_positions(book_id, old_chapters, book.chapters)
        if "cover_url" not in overrides:
            book.cover_url = cover_url

        new_extra = dict(extra_metadata or {})
        for field in self._EXTRA_METADATA_LOCKABLE_FIELDS:
            if field in overrides and field in existing_extra:
                new_extra[field] = existing_extra[field]
        if overrides:
            new_extra["manual_overrides"] = list(overrides)
        # Not a scanned metadata field, so it isn't part of the
        # manual_overrides system above - always carry it forward so a
        # rescan can't silently re-seed progress the user explicitly
        # dismissed (see the /progress DELETE route and
        # scanner.py's _seed_remote_progress_if_new).
        if existing_extra.get("progress_dismissed"):
            new_extra["progress_dismissed"] = True
        book.extra_metadata = new_extra

        self.session.commit()
        return book

    def _remap_saved_positions(self, book_id: str, old_chapters: List[Dict[str, Any]],
                               new_chapters: List[Dict[str, Any]]):
        """The chapter layout changed under existing progress/bookmarks (e.g.
        a single-file m4b rescanned with its embedded chapters expanded):
        move each saved (chapter_index, position) to the same spot in the
        audio under the new layout. Committed together with the book."""
        progress = self.session.query(ReadingProgress).filter_by(book_id=book_id).first()
        if progress:
            progress.current_chapter_index, progress.position_seconds = remap_position(
                old_chapters, new_chapters, progress.current_chapter_index or 0, progress.position_seconds or 0.0
            )
        for bookmark in self.session.query(Bookmark).filter_by(book_id=book_id).all():
            bookmark.chapter_index, bookmark.position_seconds = remap_position(
                old_chapters, new_chapters, bookmark.chapter_index or 0, bookmark.position_seconds or 0.0
            )
        logger.info(f"Chapter layout changed for {book_id}: saved positions remapped")

    def update_fields(self, book_id: str, fields: Dict[str, Any], lock: bool = True) -> Optional[Book]:
        """Manually update specific fields on a book, optionally locking them
        against being overwritten by a future scan."""
        book = self.get_by_id(book_id)
        if not book:
            return None

        extra = dict(book.extra_metadata or {})
        overrides = set(extra.get("manual_overrides") or [])

        column_fields = ("title", "author", "narrator", "description", "cover_url")
        for key, value in fields.items():
            if key in column_fields:
                setattr(book, key, value)
                if lock:
                    overrides.add(key)
            elif key in self._EXTRA_METADATA_LOCKABLE_FIELDS:
                extra[key] = value
                if lock:
                    overrides.add(key)

        if overrides:
            extra["manual_overrides"] = list(overrides)
        book.extra_metadata = extra

        self.session.commit()
        return book

    def update_chapter_titles(self, book_id: str, titles: List[str]) -> Optional[Book]:
        """Replace just the "title" of each chapter, keeping audio_file/
        duration/index/id untouched - used to swap in real chapter names
        (e.g. from Audible) over generic/duplicate ones from the original
        source, without touching anything about how the chapters actually
        play. Only applies if the title count matches the chapter count
        exactly - a mismatch means the source's chapter boundaries don't
        line up with ours, and titles would land on the wrong chapter."""
        book = self.get_by_id(book_id)
        if not book or not book.chapters or len(titles) != len(book.chapters):
            return None

        updated = [{**chapter, "title": title} for chapter, title in zip(book.chapters, titles)]
        book.chapters = updated
        self.session.commit()
        return book

    def lock_fields(self, book_id: str, field_names: List[str]) -> Optional[Book]:
        """Lock fields against being overwritten by a future scan or online
        match/replace, without changing their current value - lets the user
        freely lock a field they're happy with instead of only ever getting
        locked as a side effect of editing/saving it."""
        book = self.get_by_id(book_id)
        if not book:
            return None

        extra = dict(book.extra_metadata or {})
        overrides = set(extra.get("manual_overrides") or [])
        overrides.update(field_names)
        extra["manual_overrides"] = list(overrides)
        book.extra_metadata = extra

        self.session.commit()
        return book

    def unlock_fields(self, book_id: str, field_names: List[str]) -> Optional[Book]:
        """Remove fields from manual_overrides so a future scan or online
        match/replace is free to overwrite them again - the counterpart to
        the automatic locking that happens on manual edit/match."""
        book = self.get_by_id(book_id)
        if not book:
            return None

        extra = dict(book.extra_metadata or {})
        overrides = set(extra.get("manual_overrides") or [])
        overrides.difference_update(field_names)

        if overrides:
            extra["manual_overrides"] = list(overrides)
        else:
            extra.pop("manual_overrides", None)
        book.extra_metadata = extra

        self.session.commit()
        return book

    def get_by_id(self, book_id: str) -> Optional[Book]:
        """Get book by ID"""
        return self.session.query(Book).filter_by(id=book_id).first()

    @staticmethod
    def _normalize_for_dedup(text: Optional[str]) -> str:
        """Loose normalization for title/author dedup matching across
        sources (accent/case/punctuation-insensitive) - "Le Baptême du feu"
        from Audiobookshelf and a locally-ripped folder named similarly
        should be recognized as the same book."""
        import unicodedata
        import re
        if not text:
            return ""
        text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
        text = re.sub(r"[^a-z0-9]+", "", text.lower())
        return text

    @staticmethod
    def _primary_author(author: Optional[str]) -> str:
        """First author only, normalized - local file tags often append
        narrator/translator credits after a comma (e.g. "Andrzej Sapkowski,
        Lydia Cantin-Waleryszak - traducteur") that a server-sourced author
        field won't have, which would otherwise defeat dedup matching."""
        if not author:
            return ""
        return author.split(",")[0]

    def find_existing_from_other_source(self, title: str, author: str, exclude_server_id: str) -> Optional[Book]:
        """A book with a matching (normalized) title+author already scanned
        from a *different* server - used so a local-folder scan doesn't
        create a duplicate entry for a book already present via Plex/
        Audiobookshelf with richer metadata (series, tags, etc)."""
        target_title = self._normalize_for_dedup(title)
        target_author = self._normalize_for_dedup(self._primary_author(author))
        if not target_title:
            return None

        candidates = self.session.query(Book).filter(Book.server_id != exclude_server_id).all()
        for candidate in candidates:
            if (self._normalize_for_dedup(candidate.title) == target_title
                    and self._normalize_for_dedup(self._primary_author(candidate.author)) == target_author):
                return candidate
        return None

    def get_by_library(self, library_id: str) -> List[Book]:
        """Get all books in a library"""
        return self.session.query(Book).filter_by(library_id=library_id).all()

    def get_by_server(self, server_id: str) -> List[Book]:
        """Get all books from a server"""
        return self.session.query(Book).filter_by(server_id=server_id).all()

    def get_by_author(self, author: str) -> List[Book]:
        """Get all books by an exact author string"""
        return self.session.query(Book).filter_by(author=author).all()

    def search(self, query: str) -> List[Book]:
        """Search books by title or author"""
        query_lower = query.lower()
        return self.session.query(Book).filter(
            (Book.title.ilike(f"%{query_lower}%")) |
            (Book.author.ilike(f"%{query_lower}%"))
        ).all()

    def delete(self, book_id: str):
        """Delete a book"""
        book = self.get_by_id(book_id)
        if book:
            self.session.delete(book)
            self.session.commit()

    def get_noise_reduction_status(self, book_id: str) -> str:
        """'idle' | 'processing' | 'done' | 'error' - see
        app/utils/noise_reduction.py and POST /api/books/<id>/clean-audio."""
        book = self.get_by_id(book_id)
        if not book or not book.extra_metadata:
            return 'idle'
        return book.extra_metadata.get('noise_reduction_status', 'idle')

    def set_noise_reduction_status(self, book_id: str, status: str):
        book = self.get_by_id(book_id)
        if not book:
            return
        extra = dict(book.extra_metadata or {})
        extra['noise_reduction_status'] = status
        book.extra_metadata = extra
        self.session.commit()

    def get_cleaned_chapter_path(self, book_id: str, chapter_index: int) -> Optional[str]:
        book = self.get_by_id(book_id)
        if not book or not book.extra_metadata:
            return None
        # Respect the user's choice to revert to the original source (see
        # set_use_cleaned_audio) even though the cleaned copy is still
        # cached - flipping this back on later doesn't require re-cleaning.
        if not book.extra_metadata.get('use_cleaned_audio', True):
            return None
        paths = book.extra_metadata.get('cleaned_chapter_paths') or {}
        return paths.get(str(chapter_index))

    def get_use_cleaned_audio(self, book_id: str) -> bool:
        book = self.get_by_id(book_id)
        if not book or not book.extra_metadata:
            return True
        return book.extra_metadata.get('use_cleaned_audio', True)

    def set_use_cleaned_audio(self, book_id: str, enabled: bool):
        """Switch a book back to its original audio (enabled=False) or back
        to the cleaned version (enabled=True), without touching the cached
        cleaned files either way - see clean-audio's 'Nettoyer à nouveau' vs
        just re-toggling this."""
        book = self.get_by_id(book_id)
        if not book:
            return
        extra = dict(book.extra_metadata or {})
        extra['use_cleaned_audio'] = enabled
        book.extra_metadata = extra
        self.session.commit()

    def set_cleaned_chapter_path(self, book_id: str, chapter_index: int, path: str):
        book = self.get_by_id(book_id)
        if not book:
            return
        extra = dict(book.extra_metadata or {})
        paths = dict(extra.get('cleaned_chapter_paths') or {})
        paths[str(chapter_index)] = path
        extra['cleaned_chapter_paths'] = paths
        book.extra_metadata = extra
        self.session.commit()

    def get_loudness_gain(self, book_id: str) -> Optional[float]:
        """dB gain previously measured for this book (see app.utils.audio_loudness),
        or None if it hasn't been analyzed yet."""
        book = self.get_by_id(book_id)
        if not book or not book.extra_metadata:
            return None
        gain = book.extra_metadata.get("loudness_gain_db")
        return float(gain) if gain is not None else None

    def set_loudness_gain(self, book_id: str, gain_db: float):
        """Cache a measured loudness gain so it's only computed once per book."""
        book = self.get_by_id(book_id)
        if not book:
            return
        extra = dict(book.extra_metadata or {})
        extra["loudness_gain_db"] = gain_db
        book.extra_metadata = extra
        self.session.commit()


    def change_id(self, old_id: str, new_id: str) -> bool:
        """Give a book a new id, carrying its progress, history, bookmarks and
        collection memberships over. No commit (caller's transaction)."""
        if old_id == new_id or not self.get_by_id(old_id) or self.get_by_id(new_id):
            return False
        for model in (ReadingProgress, ReadingHistory, Bookmark):
            self.session.query(model).filter_by(book_id=old_id).update(
                {'book_id': new_id}, synchronize_session=False)
        self.session.query(Book).filter_by(id=old_id).update({'id': new_id}, synchronize_session=False)
        for collection in self.session.query(Collection).all():
            if old_id in (collection.book_ids or []):
                collection.book_ids = [new_id if b == old_id else b for b in collection.book_ids]
        self.session.flush()
        self.session.expire_all()
        return True
