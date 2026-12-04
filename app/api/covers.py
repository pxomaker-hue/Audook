"""Covers endpoints."""

import hashlib
import os
import tempfile
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests
from flask import Blueprint, Response, jsonify, send_file

from app import CACHE_DIR
from app.api.errors import internal_error
from app.api.sources import (MAX_COVER_BYTES, configured_sources, is_public_address,
                             strip_secret_params, with_server_token)
from app.database import BookRepository, get_session
from app.utils import logger

bp = Blueprint('covers', __name__)

# Covers and author photos fetched through the proxies are kept on disk, so a
# library page no longer downloads every image again from Audiobookshelf/Plex
# each time it is shown. The cache key is the source URL without its token:
# a changed cover is a new URL, hence a new entry.
IMAGE_CACHE_DIR = CACHE_DIR / "images"
# Audiobookshelf resizes covers itself: the grids never show them larger.
ABS_COVER_WIDTH = 400
CLIENT_CACHE_SECONDS = 7 * 24 * 3600


def _cache_paths(url):
    key = hashlib.sha1((strip_secret_params(url) or '').encode('utf-8')).hexdigest()
    return IMAGE_CACHE_DIR / f"{key}.img", IMAGE_CACHE_DIR / f"{key}.type"


def _read_cached(url):
    data_path, type_path = _cache_paths(url)
    try:
        return data_path.read_bytes(), type_path.read_text(encoding='utf-8').strip()
    except OSError:
        return None


def _write_cached(url, data, content_type):
    data_path, type_path = _cache_paths(url)
    try:
        IMAGE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        # Written to a temp file then renamed, so a reader never sees half a file.
        for path, payload in ((type_path, content_type.encode('utf-8')), (data_path, data)):
            fd, tmp = tempfile.mkstemp(dir=IMAGE_CACHE_DIR)
            with os.fdopen(fd, 'wb') as f:
                f.write(payload)
            os.replace(tmp, path)
    except OSError as e:
        logger.warning(f"Could not cache image: {e}")


def _with_abs_width(url):
    """Asks Audiobookshelf for a resized cover (/api/items/<id>/cover)."""
    parts = urlparse(url)
    if not parts.path.endswith('/cover') or '/api/items/' not in parts.path:
        return url
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != 'width']
    query.append(('width', str(ABS_COVER_WIDTH)))
    return urlunparse(parts._replace(query=urlencode(query)))


def _image_response(data, content_type):
    response = Response(data, content_type=content_type)
    # The proxy URLs carry ?v=<source fingerprint>, so clients can keep them.
    response.headers['Cache-Control'] = f'private, max-age={CLIENT_CACHE_SECONDS}'
    return response


@bp.route('/api/books/<book_id>/cover-proxy', methods=['GET'])
def get_cover_proxy(book_id):
    """Streams a Plex/Audiobookshelf cover through this backend instead of
    the client loading book.cover_url (a direct http:// URL with an
    embedded auth token) itself - the mobile WebView blocks that as mixed
    content even with allowMixedContent set, and this also avoids leaking
    the source server's token to the client."""
    session = get_session()
    try:
        book = BookRepository(session).get_by_id(book_id)
        if not book or not book.cover_url:
            return jsonify({'error': 'Cover not found'}), 404
        cover_url = book.cover_url
    except Exception as e:
        logger.exception(f"Failed to proxy cover for {book_id}: {e}")
        return internal_error()
    finally:
        session.close()

    return _fetch_image(cover_url, f"cover for {book_id}")


@bp.route('/api/books/<book_id>/author-photo-proxy', methods=['GET'])
def get_author_photo_proxy(book_id):
    """Same as cover-proxy for the author photo stored in the book metadata
    (Audiobookshelf photo URLs embed the server token)."""
    session = get_session()
    try:
        book = BookRepository(session).get_by_id(book_id)
        photo = (book.extra_metadata or {}).get('author_photo') if book else None
    except Exception as e:
        logger.exception(f"Failed to read author photo for {book_id}: {e}")
        return internal_error()
    finally:
        session.close()
    if not photo:
        return jsonify({'error': 'Photo not found'}), 404
    return _fetch_image(photo, f"author photo for {book_id}")


def _fetch_image(url, what):
    try:
        cached = _read_cached(url)
        if cached:
            return _image_response(*cached)

        servers_by_host, _ = configured_sources()
        host = urlparse(url).netloc.lower()
        server = servers_by_host.get(host)
        if server is None and (urlparse(url).scheme not in ('http', 'https')
                               or not is_public_address(host)):
            return jsonify({'error': 'Cover not found'}), 404
        fetch_url = url
        if server is not None:
            fetch_url = with_server_token(url, server)
            if server.type == 'audiobookshelf':
                fetch_url = _with_abs_width(fetch_url)
        upstream = requests.get(fetch_url, timeout=10, stream=True, allow_redirects=False)
        try:
            content_type = upstream.headers.get('Content-Type', '')
            if upstream.status_code != 200 or not content_type.startswith('image/'):
                return jsonify({'error': 'Cover not found'}), 404
            data = b''
            for chunk in upstream.iter_content(chunk_size=65536):
                data += chunk
                if len(data) > MAX_COVER_BYTES:
                    return jsonify({'error': 'Cover not found'}), 404
        finally:
            upstream.close()
        _write_cached(url, data, content_type)
        return _image_response(data, content_type)
    except Exception as e:
        logger.exception(f"Failed to proxy {what}: {e}")
        return internal_error()


@bp.route('/api/local-cover/<book_id>', methods=['GET'])
def get_local_cover(book_id):
    """Serves a cover cached by LocalAudiobookScanner (sibling cover file or
    embedded tag art) for a local-folder book - the cover_url stored on
    these books just points here (see app/local/scanner.py:_resolve_cover)."""
    try:
        # Extension isn't known ahead of time (sibling covers keep their
        # original format) - try the common ones the scanner writes.
        for ext in ('jpg', 'jpeg', 'png'):
            candidate = CACHE_DIR / f"local_cover_{book_id}.{ext}"
            if candidate.exists():
                return send_file(candidate)
        return jsonify({'error': 'Cover not found'}), 404
    except Exception as e:
        logger.exception(f"Failed to serve local cover for {book_id}: {e}")
        return internal_error()
