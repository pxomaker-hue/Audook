"""
Bidirectional progress sync between Audook and the source server
(Plex / Audiobookshelf). Best-effort only: local-folder books have no
remote to sync with, and any network/API failure here must never break
local playback.
"""

from typing import Optional, Dict, Any, List

from app.database import get_session, ServerRepository, BookRepository, ReadingProgressRepository
from app.clients import PlexClient, AudiobookshelfClient
from app.utils import logger
from app.utils.chapters import cumulative_seconds, split_cumulative

# Below this, a remote position ahead of local is treated as noise (network
# jitter, rounding) rather than a real difference worth writing to the DB -
# same order of magnitude as the push side's own polling interval.
RECONCILE_MIN_AHEAD_SECONDS = 5

# A push whose new position is more than this far BEHIND the position
# already recorded on the source server is treated as a stray/test session
# rather than an intentional rewind, and is skipped - remote pushes are
# otherwise unconditional, so a mobile test session (even a few seconds,
# even paused right away) was silently overwriting real listening progress
# that only lived on Audiobookshelf/Plex. A genuine large rewind (e.g.
# dragging the progress bar far back) is rare enough that losing one remote
# sync for it is an acceptable trade-off - the next push past that point
# corrects it. Never applied when marking a book finished (always intentional).
REGRESSION_GUARD_SECONDS = 150

# One authenticated Audiobookshelf client per server, reused across pushes/
# pulls instead of logging in fresh every call - progress pushes happen
# every ~15-20s during playback, and repeated POST /login calls were enough
# to trip Audiobookshelf's own rate limiter (see scanner.py's own client
# reuse for the same reason), which made pushes fail silently - caught
# below and merely logged as a warning - rather than actually reaching the
# server.
_abs_clients: Dict[str, AudiobookshelfClient] = {}


def _get_abs_client(server, force_new: bool = False) -> AudiobookshelfClient:
    if not force_new and server.id in _abs_clients:
        return _abs_clients[server.id]
    client = AudiobookshelfClient(ServerRepository.active_url(server), server.username, server.password)
    _abs_clients[server.id] = client
    return client


# Same reuse for Plex: building a PlexClient asks plex.tv for the server's
# connections first, a network round trip that used to happen on every push
# (every ~15 s of playback) and every time a book was opened.
_plex_clients: Dict[str, PlexClient] = {}


def _get_plex_client(server, force_new: bool = False) -> PlexClient:
    if not force_new and server.id in _plex_clients:
        return _plex_clients[server.id]
    client = PlexClient(server.url, server.api_key)
    _plex_clients[server.id] = client
    return client


def forget_server_clients(server_id: str) -> None:
    """Drop the cached clients of a server whose address or credentials changed."""
    _abs_clients.pop(server_id, None)
    _plex_clients.pop(server_id, None)


def _abs_user_progress(server, item_id: str):
    """get_user_progress with one fresh login when the cached token is rejected."""
    try:
        return _get_abs_client(server).get_user_progress(item_id)
    except PermissionError:
        logger.info("Audiobookshelf token rejected; logging in again")
        return _get_abs_client(server, force_new=True).get_user_progress(item_id)


# Kept under their historical names - shared with the players/scanners now.
_cumulative_seconds = cumulative_seconds
_split_cumulative = split_cumulative


def push_progress(book_id: str, chapter_index: int, position_seconds: float, finished: bool = False) -> bool:
    """Best-effort push of local progress to the book's source server."""
    session = get_session()
    try:
        book = BookRepository(session).get_by_id(book_id)
        if not book:
            return False
        server = ServerRepository(session).get_by_id(book.server_id)
        if not server:
            return False
        new_cumulative = _cumulative_seconds(book.chapters or [], chapter_index, position_seconds)

        if server.type == "plex":
            client = _get_plex_client(server)
            if not finished:
                remote = client.pull_progress(book_id, book.chapters or [])
                if remote and not remote.get("finished"):
                    remote_cumulative = _cumulative_seconds(
                        book.chapters or [], remote["chapter_index"], remote["position_seconds"]
                    )
                    if remote_cumulative - new_cumulative > REGRESSION_GUARD_SECONDS:
                        logger.warning(
                            f"Skipping remote progress push for {book_id}: would regress Plex "
                            f"progress by {remote_cumulative - new_cumulative:.0f}s"
                        )
                        return False
            return client.push_progress(book_id, book.chapters or [], chapter_index, position_seconds, finished)

        if server.type == "audiobookshelf":
            item_id = book_id.replace("abs_", "", 1)

            # A stale cached token gets one fresh login (see _abs_user_progress).
            remote = None if finished else _abs_user_progress(server, item_id)
            client = _get_abs_client(server)

            if remote and not remote.get("finished"):
                remote_cumulative = remote.get("position_seconds", 0.0)
                if remote_cumulative - new_cumulative > REGRESSION_GUARD_SECONDS:
                    logger.warning(
                        f"Skipping remote progress push for {book_id}: would regress Audiobookshelf "
                        f"progress by {remote_cumulative - new_cumulative:.0f}s (from "
                        f"{remote_cumulative:.0f}s to {new_cumulative:.0f}s) - looks like a stray/test "
                        f"session rather than an intentional rewind."
                    )
                    return False

            client.set_user_progress(item_id, new_cumulative, book.duration or 0.0, finished)
            return True

        return False
    except Exception as e:
        logger.warning(f"Failed to push progress for {book_id}: {e}")
        return False
    finally:
        session.close()


def reconcile_progress(book_id: str) -> None:
    """Best-effort merge of local progress against the source server's,
    called whenever a book's details are fetched (i.e. right before a client
    - desktop or mobile - is about to offer/start playback). Each platform
    talks to its own Audook backend with its own local DB (desktop runs its
    backend locally, mobile talks to the one on the NAS) and, previously,
    only ever pulled remote progress once - the first time a book was seen
    with zero local progress (see scanner.py's _seed_remote_progress_if_new).
    After that, the two local DBs could only drift further apart from each
    other and from Audiobookshelf/Plex, since neither backend ever looked at
    the server again except to push its own view of things.

    This does not replace that first-time seed (still needed so a book with
    remote-only progress shows up under "Reprendre l'écoute" before it has
    ever been touched locally) - it keeps both local DBs converging on
    whichever is actually furthest along every time the book is opened,
    which is what actually matters for a correct resume position: if the
    remote server is genuinely ahead (played elsewhere: the other platform,
    the ABS app, Plex's own web player...), adopt its position. If local is
    ahead (this device just hasn't pushed yet, e.g. mid-session), leave it -
    a stale remote read must never roll a fresher local position backward.
    """
    session = get_session()
    try:
        book = BookRepository(session).get_by_id(book_id)
        if not book:
            return
        server = ServerRepository(session).get_by_id(book.server_id)
        if not server or server.type not in ("plex", "audiobookshelf"):
            return

        remote = pull_progress(book_id)
        if not remote:
            return

        progress_repo = ReadingProgressRepository(session)
        local = progress_repo.get_or_create(book_id)
        if local.is_finished:
            return

        local_cumulative = _cumulative_seconds(book.chapters or [], local.current_chapter_index, local.position_seconds)
        remote_cumulative = _cumulative_seconds(book.chapters or [], remote["chapter_index"], remote["position_seconds"])

        if remote.get("finished") and not local.is_finished:
            progress_repo.set_finished(book_id, True)
            return

        if remote_cumulative - local_cumulative > RECONCILE_MIN_AHEAD_SECONDS:
            percent = (remote_cumulative / book.duration * 100) if book.duration else 0.0
            progress_repo.update_progress(book_id, remote["chapter_index"], remote["position_seconds"], max(0.0, min(100.0, percent)))
    except Exception as e:
        logger.warning(f"Failed to reconcile progress for {book_id}: {e}")
    finally:
        session.close()


def pull_progress(book_id: str) -> Optional[Dict[str, Any]]:
    """Best-effort fetch of the book's progress from its source server.
    Returns {chapter_index, position_seconds, finished} or None if
    unavailable (local book, no remote progress, or a network failure)."""
    session = get_session()
    try:
        book = BookRepository(session).get_by_id(book_id)
        if not book:
            return None
        server = ServerRepository(session).get_by_id(book.server_id)
        if not server:
            return None

        if server.type == "plex":
            client = _get_plex_client(server)
            return client.pull_progress(book_id, book.chapters or [])

        if server.type == "audiobookshelf":
            item_id = book_id.replace("abs_", "", 1)
            remote = _abs_user_progress(server, item_id)
            if not remote:
                return None
            chapter_index, position = _split_cumulative(book.chapters or [], remote.get("position_seconds", 0.0))
            return {"chapter_index": chapter_index, "position_seconds": position, "finished": remote.get("finished", False)}

        return None
    except Exception as e:
        logger.warning(f"Failed to pull progress for {book_id}: {e}")
        return None
    finally:
        session.close()
