"""Base repository and shared helpers."""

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


# Sentinel for optional repository params where None is a valid value to set
# (e.g. "clear this field") and must be distinguishable from "not provided".
_UNSET = object()


class BaseRepository:
    """Base repository with common operations"""

    def __init__(self, session: Session):
        self.session = session
