"""Equalizer presets, app settings and collections."""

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


class EqualizerPresetRepository(BaseRepository):
    """Operations on EqualizerPreset model"""

    # (id, name, bands, preamp) - bands are 10 floats for 31Hz..16kHz, seeded
    # once on first use. "Voix" cuts rumble/mud and lifts the 1-4kHz presence
    # range where speech intelligibility lives, with a slight treble rolloff
    # to tame sibilance/hiss on older or amateur recordings - the rest are the
    # classic genre-style curves (kept moderate since this is spoken-word
    # audio, not music - a subtle shape rather than the usual aggressive
    # music-EQ swings).
    BUILTIN_PRESETS = [
        ("builtin-flat", "Flat", [0.0] * 10, 0.0),
        ("builtin-voice", "Voix", [-4.0, -3.0, -1.0, 0.0, 1.0, 2.0, 3.0, 2.0, 0.0, -1.0], 1.5),
        ("builtin-rock", "Rock", [4.0, 3.0, 1.0, -1.0, -2.0, 0.0, 2.0, 3.0, 4.0, 4.0], 1.0),
        ("builtin-pop", "Pop", [-1.0, 0.0, 2.0, 3.0, 3.0, 2.0, 0.0, -1.0, -1.0, -2.0], 0.5),
        ("builtin-jazz", "Jazz", [3.0, 2.0, 1.0, 0.0, -1.0, 0.0, 1.0, 2.0, 2.0, 3.0], 0.5),
        ("builtin-classical", "Classique", [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0, -1.0, -2.0, -3.0], 0.0),
        ("builtin-bass-boost", "Boost Basses", [7.0, 6.0, 5.0, 3.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0], 2.0),
        ("builtin-treble-boost", "Boost Aigus", [0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 3.0, 5.0, 6.0, 7.0], 2.0),
    ]

    def ensure_builtins(self):
        """Seed the built-in presets, adding any that don't already exist yet
        (per-id, not just "any builtin exists") so growing this list later -
        as happened here - backfills existing databases instead of silently
        skipping them."""
        existing_ids = {
            row[0] for row in self.session.query(EqualizerPreset.id).filter_by(is_builtin=True).all()
        }
        added = False
        for i, (preset_id, name, bands, preamp) in enumerate(self.BUILTIN_PRESETS):
            if preset_id in existing_ids:
                continue
            self.session.add(EqualizerPreset(
                id=preset_id, name=name, bands=bands, preamp=preamp,
                is_builtin=True, position=i
            ))
            added = True
        if added:
            self.session.commit()

    def get_all(self) -> List[EqualizerPreset]:
        """All presets (built-in first), in cycling order"""
        return self.session.query(EqualizerPreset).order_by(EqualizerPreset.position).all()

    def get_by_id(self, preset_id: str) -> Optional[EqualizerPreset]:
        return self.session.query(EqualizerPreset).filter_by(id=preset_id).first()

    def create(self, name: str, bands: List[float], preamp: float = 0.0) -> EqualizerPreset:
        max_position = self.session.query(EqualizerPreset).count()
        preset = EqualizerPreset(
            id=str(uuid.uuid4()),
            name=name,
            bands=bands,
            preamp=preamp,
            is_builtin=False,
            position=max_position
        )
        self.session.add(preset)
        self.session.commit()
        return preset

    def update(self, preset_id: str, name: str = None, bands: List[float] = None,
               preamp: float = None) -> Optional[EqualizerPreset]:
        """Update a custom preset. Built-ins are read-only - returns None."""
        preset = self.get_by_id(preset_id)
        if not preset or preset.is_builtin:
            return None
        if name is not None:
            preset.name = name
        if bands is not None:
            preset.bands = bands
        if preamp is not None:
            preset.preamp = preamp
        self.session.commit()
        return preset

    def delete(self, preset_id: str) -> bool:
        """Delete a custom preset. Built-ins are protected - returns False."""
        preset = self.get_by_id(preset_id)
        if not preset or preset.is_builtin:
            return False
        self.session.delete(preset)
        self.session.commit()
        return True


class AppSettingsRepository(BaseRepository):
    """Simple key-value store for small app-wide preferences (active
    equalizer preset, normalization toggle, ...) that don't warrant their
    own dedicated table/columns."""

    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        row = self.session.query(AppSettings).filter_by(key=key).first()
        return row.value if row else default

    def set(self, key: str, value: str):
        row = self.session.query(AppSettings).filter_by(key=key).first()
        if row:
            row.value = value
        else:
            row = AppSettings(key=key, value=value)
            self.session.add(row)
        self.session.commit()


class CollectionRepository(BaseRepository):
    """Operations on Collection model - user-created custom groupings of
    books, membership stored as a plain JSON list of book ids."""

    def get_all(self) -> List[Collection]:
        return self.session.query(Collection).order_by(Collection.position, Collection.created_at).all()

    def get_by_id(self, collection_id: str) -> Optional[Collection]:
        return self.session.query(Collection).filter_by(id=collection_id).first()

    def create(self, name: str) -> Collection:
        max_position = self.session.query(Collection).count()
        collection = Collection(id=str(uuid.uuid4()), name=name, book_ids=[], position=max_position)
        self.session.add(collection)
        self.session.commit()
        return collection

    def rename(self, collection_id: str, name: str) -> Optional[Collection]:
        collection = self.get_by_id(collection_id)
        if not collection:
            return None
        collection.name = name
        self.session.commit()
        return collection

    def delete(self, collection_id: str) -> bool:
        collection = self.get_by_id(collection_id)
        if not collection:
            return False
        self.session.delete(collection)
        self.session.commit()
        return True

    def add_book(self, collection_id: str, book_id: str) -> Optional[Collection]:
        collection = self.get_by_id(collection_id)
        if not collection:
            return None
        book_ids = list(collection.book_ids or [])
        if book_id not in book_ids:
            book_ids.append(book_id)
            collection.book_ids = book_ids
            self.session.commit()
        return collection

    def remove_book(self, collection_id: str, book_id: str) -> Optional[Collection]:
        collection = self.get_by_id(collection_id)
        if not collection:
            return None
        book_ids = [b for b in (collection.book_ids or []) if b != book_id]
        collection.book_ids = book_ids
        self.session.commit()
        return collection
