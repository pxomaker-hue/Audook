"""
Chapter helpers shared by the scanners, the players and progress sync.

A book's chapters are a list of dicts. Historically one chapter was always
one audio file. A single-file audiobook (typically an .m4b) can also carry
its own chapter list inside the file; such a file is expanded into several
chapters that all point to the same `audio_file`, each with:

    start: offset of the chapter inside the file, in seconds
    end:   end of the chapter inside the file, in seconds
    duration: end - start

Positions everywhere else in the app (progress, bookmarks, UI, mobile) stay
relative to the chapter - only the players translate them to an absolute
offset in the file with `chapter_offset()`.
"""

import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.utils import logger, get_ffmpeg_path

# Below this, an "embedded chapter list" is noise (a single marker, or
# zero-length entries some tools write) rather than real chapters.
MIN_EMBEDDED_CHAPTERS = 2
MIN_CHAPTER_SECONDS = 0.5
FFMPEG_TIMEOUT = 30

# Containers whose chapter list mutagen may miss (QuickTime text-track
# chapters, as written by most audiobook tools, aren't parsed by
# mutagen.mp4 - only the Nero 'chpl' atom is) - ffmpeg is tried for those.
FFMPEG_FALLBACK_EXTENSIONS = {'.m4b', '.m4a', '.mp4', '.aac'}


def is_embedded_chapter(chapter: Dict[str, Any]) -> bool:
    """True for a chapter that is a time range inside its audio file."""
    return chapter.get("end") is not None


def chapter_offset(chapter: Optional[Dict[str, Any]]) -> float:
    """Offset (seconds) of the chapter inside its audio file - 0 for a
    whole-file chapter."""
    if not chapter or not is_embedded_chapter(chapter):
        return 0.0
    return float(chapter.get("start") or 0.0)


def cumulative_seconds(chapters: List[Dict[str, Any]], chapter_index: int, position_in_chapter: float) -> float:
    """(chapter_index, position within that chapter) -> position across the
    whole book."""
    total = 0.0
    for i, chapter in enumerate(chapters or []):
        if i < chapter_index:
            total += chapter.get("duration", 0) or 0
        elif i == chapter_index:
            total += position_in_chapter
            break
    return total


def split_cumulative(chapters: List[Dict[str, Any]], cumulative: float) -> tuple:
    """Inverse of cumulative_seconds."""
    remaining = cumulative
    chapters = chapters or []
    for i, chapter in enumerate(chapters):
        duration = chapter.get("duration", 0) or 0
        if remaining <= duration or i == len(chapters) - 1:
            return i, max(0.0, remaining)
        remaining -= duration
    return 0, 0.0


def chapters_layout_changed(old: List[Dict[str, Any]], new: List[Dict[str, Any]]) -> bool:
    """True when a (chapter_index, position) saved against `old` would point
    somewhere else in `new` - e.g. a single-file m4b rescanned with its
    embedded chapters now expanded."""
    old = old or []
    new = new or []
    if len(old) != len(new):
        return True
    for a, b in zip(old, new):
        if abs((a.get("duration") or 0) - (b.get("duration") or 0)) > 1.0:
            return True
        if abs(chapter_offset(a) - chapter_offset(b)) > 1.0:
            return True
    return False


def remap_position(old: List[Dict[str, Any]], new: List[Dict[str, Any]], chapter_index: int, position: float) -> tuple:
    """Carry a saved (chapter_index, position) over to a new chapter layout
    of the same audio, through the whole-book position."""
    return split_cumulative(new, cumulative_seconds(old, chapter_index, position))


def _normalize(raw: List[Dict[str, Any]], file_duration: Optional[float]) -> List[Dict[str, Any]]:
    """Sort, fill in missing ends from the next start / file duration, and
    drop degenerate entries. Returns [] if what's left isn't a usable
    chapter list."""
    items = sorted((c for c in raw if c.get("start") is not None), key=lambda c: c["start"])
    result = []
    for i, item in enumerate(items):
        start = max(0.0, float(item["start"]))
        end = item.get("end")
        if i + 1 < len(items):
            next_start = float(items[i + 1]["start"])
            end = next_start if end is None else min(float(end), next_start)
        elif end is None:
            end = file_duration
        if end is None:
            return []
        if file_duration:
            end = min(float(end), file_duration)
        end = float(end)
        if end - start < MIN_CHAPTER_SECONDS:
            continue
        result.append({"title": (item.get("title") or "").strip() or None, "start": start, "end": end})
    return result if len(result) >= MIN_EMBEDDED_CHAPTERS else []


def _read_with_mutagen(audio_file: Path) -> List[Dict[str, Any]]:
    import mutagen
    from mutagen.mp4 import MP4

    audio = mutagen.File(str(audio_file))
    if audio is None:
        return []
    if isinstance(audio, MP4):
        chapters = getattr(audio, "chapters", None)
        if not chapters:
            return []
        return [{"title": c.title, "start": float(c.start)} for c in chapters]

    # ID3 (mp3): CHAP frames, times in milliseconds, title in a TIT2 sub-frame
    tags = getattr(audio, "tags", None)
    if tags is not None and hasattr(tags, "getall"):
        result = []
        for frame in tags.getall("CHAP"):
            title = None
            sub = getattr(frame, "sub_frames", None)
            if sub is not None and "TIT2" in sub:
                title = str(sub["TIT2"].text[0]) if sub["TIT2"].text else None
            result.append({"title": title, "start": frame.start_time / 1000.0, "end": frame.end_time / 1000.0})
        return result
    return []


_FFMETADATA_SECTION = re.compile(r'^\[(\w+)\]\s*$')


def parse_ffmetadata_chapters(text: str) -> List[Dict[str, Any]]:
    """Parse the [CHAPTER] sections of ffmpeg's ffmetadata output."""
    chapters = []
    current = None
    for line in text.splitlines():
        line = line.strip()
        section = _FFMETADATA_SECTION.match(line)
        if section:
            current = {} if section.group(1).upper() == "CHAPTER" else None
            if current is not None:
                chapters.append(current)
            continue
        if current is None or "=" not in line:
            continue
        key, _, value = line.partition("=")
        current[key.strip().upper()] = re.sub(r'\\(.)', r'\1', value)

    result = []
    for c in chapters:
        try:
            num, _, den = c.get("TIMEBASE", "1/1000").partition("/")
            scale = float(num) / float(den or 1)
            result.append({
                "title": c.get("TITLE"),
                "start": int(c["START"]) * scale,
                "end": int(c["END"]) * scale if "END" in c else None,
            })
        except (KeyError, ValueError, ZeroDivisionError):
            continue
    return result


def _read_with_ffmpeg(audio_file: Path) -> List[Dict[str, Any]]:
    try:
        completed = subprocess.run(
            [get_ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-i", str(audio_file), "-f", "ffmetadata", "-"],
            capture_output=True, timeout=FFMPEG_TIMEOUT,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        logger.debug(f"ffmpeg chapter read unavailable for {audio_file}: {e}")
        return []
    if completed.returncode != 0:
        return []
    return parse_ffmetadata_chapters(completed.stdout.decode("utf-8", errors="replace"))


def read_embedded_chapters(audio_file: Path, file_duration: Optional[float] = None) -> List[Dict[str, Any]]:
    """Chapters stored inside an audio file, as [{title, start, end}] in
    seconds - [] if the file has none (or a single one). Never raises."""
    try:
        chapters = _normalize(_read_with_mutagen(audio_file), file_duration)
        if not chapters and audio_file.suffix.lower() in FFMPEG_FALLBACK_EXTENSIONS:
            chapters = _normalize(_read_with_ffmpeg(audio_file), file_duration)
        return chapters
    except Exception as e:
        logger.warning(f"Failed to read embedded chapters from {audio_file}: {e}")
        return []
