"""Reading progress, history, sync logs and bookmarks."""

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
from app.database.repositories.base import BaseRepository


class ReadingProgressRepository(BaseRepository):
    """Operations on ReadingProgress model"""

    def get_or_create(self, book_id: str) -> ReadingProgress:
        """Get or create reading progress for a book"""
        progress = self.session.query(ReadingProgress).filter_by(book_id=book_id).first()
        if not progress:
            progress = ReadingProgress(book_id=book_id)
            self.session.add(progress)
            self.session.commit()
        return progress

    def update_progress(self, book_id: str, chapter_index: int, position: float, percent: float):
        """Update reading progress"""
        progress = self.get_or_create(book_id)
        progress.current_chapter_index = chapter_index
        progress.position_seconds = position
        progress.progress_percent = percent
        progress.last_updated = datetime.utcnow()
        self.session.commit()

    def mark_finished(self, book_id: str):
        """Mark a book as finished"""
        self.set_finished(book_id, True)

    def set_finished(self, book_id: str, finished: bool) -> ReadingProgress:
        """Manually set/unset a book's finished status"""
        progress = self.get_or_create(book_id)
        progress.is_finished = finished
        progress.finished_at = datetime.utcnow() if finished else None
        if finished:
            progress.progress_percent = 100.0
        self.session.commit()
        return progress

    def get_current_chapter(self, book_id: str) -> int:
        """Get current chapter index"""
        progress = self.session.query(ReadingProgress).filter_by(book_id=book_id).first()
        return progress.current_chapter_index if progress else 0

    def get_current_position(self, book_id: str) -> float:
        """Get current position in seconds"""
        progress = self.session.query(ReadingProgress).filter_by(book_id=book_id).first()
        return progress.position_seconds if progress else 0.0

    def delete(self, book_id: str) -> bool:
        """Reset (delete) the reading progress for a single book"""
        progress = self.session.query(ReadingProgress).filter_by(book_id=book_id).first()
        if not progress:
            return False
        self.session.delete(progress)
        self.session.commit()
        return True

    def delete_all(self) -> int:
        """Reset (delete) all reading progress, returns the number deleted"""
        count = self.session.query(ReadingProgress).delete()
        self.session.commit()
        return count

    def get_finished_book_ids(self) -> set:
        """Get the set of book_ids marked as finished (manually or automatically)"""
        rows = self.session.query(ReadingProgress.book_id).filter(
            ReadingProgress.is_finished == True  # noqa: E712
        ).all()
        return {row[0] for row in rows}

    def get_in_progress_map(self) -> dict:
        """Get {book_id: {percent, chapter_index}} for books that have been
        started but not finished"""
        rows = self.session.query(ReadingProgress).filter(
            ReadingProgress.progress_percent > 0,
            ReadingProgress.is_finished == False  # noqa: E712
        ).all()
        return {
            row.book_id: {"percent": row.progress_percent, "chapter_index": row.current_chapter_index}
            for row in rows
        }


class ReadingHistoryRepository(BaseRepository):
    """Operations on ReadingHistory model"""

    def create_session(self, book_id: str, start_pos: float, start_chapter: int, device_id: str = None) -> ReadingHistory:
        """Create a new reading session"""
        session = ReadingHistory(
            book_id=book_id,
            session_start=datetime.utcnow(),
            session_end=datetime.utcnow(),
            start_position=start_pos,
            start_chapter=start_chapter,
            device_id=device_id
        )
        self.session.add(session)
        self.session.commit()
        return session

    def end_session(self, history_id: int, end_pos: float, end_chapter: int):
        """End a reading session"""
        history = self.session.query(ReadingHistory).filter_by(id=history_id).first()
        if history:
            history.session_end = datetime.utcnow()
            history.end_position = end_pos
            history.end_chapter = end_chapter
            history.duration_seconds = (history.session_end - history.session_start).total_seconds()
            self.session.commit()

    def get_by_book(self, book_id: str, limit: int = 50) -> List[ReadingHistory]:
        """Get reading history for a book"""
        return self.session.query(ReadingHistory).filter_by(book_id=book_id).order_by(
            ReadingHistory.session_start.desc()
        ).limit(limit).all()

    def get_recent(self, limit: int = 10) -> List[ReadingHistory]:
        """Get recent reading sessions"""
        return self.session.query(ReadingHistory).order_by(
            ReadingHistory.session_start.desc()
        ).limit(limit).all()

    def delete(self, history_id: int) -> bool:
        """Delete a single reading history entry"""
        history = self.session.query(ReadingHistory).filter_by(id=history_id).first()
        if not history:
            return False
        self.session.delete(history)
        self.session.commit()
        return True

    def delete_all(self) -> int:
        """Delete all reading history entries, returns the number deleted"""
        count = self.session.query(ReadingHistory).delete()
        self.session.commit()
        return count


class SyncLogRepository(BaseRepository):
    """Operations on SyncLog model"""

    def create(self, server_id: str, sync_type: str) -> SyncLog:
        """Create a new sync log entry"""
        log = SyncLog(server_id=server_id, sync_type=sync_type)
        self.session.add(log)
        self.session.commit()
        return log

    def mark_success(self, log_id: int):
        """Mark sync as successful"""
        log = self.session.query(SyncLog).filter_by(id=log_id).first()
        if log:
            log.status = "success"
            log.completed_at = datetime.utcnow()
            log.duration_seconds = (log.completed_at - log.started_at).total_seconds()
            self.session.commit()

    def mark_failed(self, log_id: int, error_message: str):
        """Mark sync as failed"""
        log = self.session.query(SyncLog).filter_by(id=log_id).first()
        if log:
            log.status = "failed"
            log.error_message = error_message
            log.completed_at = datetime.utcnow()
            log.duration_seconds = (log.completed_at - log.started_at).total_seconds()
            self.session.commit()

    def get_recent_logs(self, server_id: str, limit: int = 20) -> List[SyncLog]:
        """Get recent sync logs for a server"""
        return self.session.query(SyncLog).filter_by(server_id=server_id).order_by(
            SyncLog.started_at.desc()
        ).limit(limit).all()


class BookmarkRepository(BaseRepository):
    """Operations on Bookmark model"""

    def create(self, book_id: str, chapter_index: int, position: float, title: str = None) -> Bookmark:
        """Create a new bookmark"""
        bookmark = Bookmark(
            book_id=book_id,
            chapter_index=chapter_index,
            position_seconds=position,
            title=title
        )
        self.session.add(bookmark)
        self.session.commit()
        return bookmark

    def get_by_book(self, book_id: str) -> List[Bookmark]:
        """Get all bookmarks for a book"""
        return self.session.query(Bookmark).filter_by(book_id=book_id).order_by(
            Bookmark.chapter_index.asc(), Bookmark.position_seconds.asc()
        ).all()

    def update_title(self, bookmark_id: int, title: Optional[str]) -> Optional[Bookmark]:
        """Rename a bookmark (empty/None clears the custom name)"""
        bookmark = self.get_by_id(bookmark_id)
        if not bookmark:
            return None
        bookmark.title = (title or '').strip()[:255] or None
        self.session.commit()
        return bookmark

    def find_near(self, book_id: str, chapter_index: int, position: float, tolerance: float = 2.0) -> Optional[Bookmark]:
        """An existing bookmark of this book at (almost) the same spot, if any"""
        for bookmark in self.get_by_book(book_id):
            if bookmark.chapter_index == chapter_index and abs(bookmark.position_seconds - position) < tolerance:
                return bookmark
        return None

    def delete(self, bookmark_id: int):
        """Delete a bookmark"""
        bookmark = self.session.query(Bookmark).filter_by(id=bookmark_id).first()
        if bookmark:
            self.session.delete(bookmark)
            self.session.commit()

    def get_by_id(self, bookmark_id: int) -> Optional[Bookmark]:
        """Get a single bookmark"""
        return self.session.query(Bookmark).filter_by(id=bookmark_id).first()

    def get_book_ids_with_bookmarks(self) -> set:
        """Get the set of book_ids that have at least one bookmark (for the
        library-wide badge, independent of - and not cleared by - reading
        progress resets)"""
        rows = self.session.query(Bookmark.book_id).distinct().all()
        return {row[0] for row in rows}
