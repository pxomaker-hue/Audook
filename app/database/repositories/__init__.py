"""
Data Access Objects (Repositories) for database operations, one module per
area: library (servers, books), progress (progress, history, sync logs,
bookmarks) and preferences (equalizer, app settings, collections).
"""
from app.database.repositories.base import BaseRepository  # noqa: F401
from app.database.repositories.library import ServerRepository, BookRepository  # noqa: F401
from app.database.repositories.progress import (  # noqa: F401
    ReadingProgressRepository, ReadingHistoryRepository, SyncLogRepository, BookmarkRepository,
)
from app.database.repositories.preferences import (  # noqa: F401
    EqualizerPresetRepository, AppSettingsRepository, CollectionRepository,
)
