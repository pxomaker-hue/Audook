"""Cast endpoints."""

from pathlib import Path

import requests
from flask import Blueprint, Response, jsonify, request, send_file

from app.api.context import services
from app.api.errors import internal_error
from app.api.sources import configured_sources, with_server_token
from app.utils import logger

STREAM_CHUNK_BYTES = 64 * 1024

bp = Blueprint('cast', __name__)


@bp.route('/api/cast/devices', methods=['GET'])
def get_cast_devices():
    """Scan the local network for Chromecast/Google Home devices. Blocking
    for a few seconds - meant to be called from an explicit "scan" action."""
    try:
        devices = services.player.list_cast_devices()
        return jsonify(devices)
    except Exception as e:
        logger.exception(f"Failed to discover cast devices: {e}")
        return internal_error()

@bp.route('/api/cast/connect', methods=['POST'])
def connect_cast_device():
    try:
        data = request.json or {}
        device_name = data.get('device_name')
        if not device_name:
            return jsonify({'error': 'device_name requis'}), 400

        if not services.player.connect_cast_device(device_name):
            return jsonify({'error': 'Connexion au Chromecast échouée'}), 500

        return jsonify({'status': 'connected', 'device_name': device_name})
    except Exception as e:
        logger.exception(f"Failed to connect cast device: {e}")
        return internal_error()

@bp.route('/api/cast/disconnect', methods=['POST'])
def disconnect_cast_device():
    try:
        services.player.disconnect_cast_device()
        return jsonify({'status': 'disconnected'})
    except Exception as e:
        logger.exception(f"Failed to disconnect cast device: {e}")
        return internal_error()


HOP_BY_HOP_HEADERS = {
    'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
    'te', 'trailer', 'trailers', 'transfer-encoding', 'upgrade', 'proxy-connection',
}


@bp.route('/api/cast/local-audio', methods=['GET'])
def stream_local_audio_for_cast():
    """Streams an audio chapter over HTTP (with Range support) so a
    Chromecast, or the mobile app's native ExoPlayer, can fetch it without
    needing filesystem access or a source server's own auth token. Used
    internally by both CastPlayer (desktop) and mobilePlayerStore.ts
    (mobile), which always resolve this URL themselves from a chapter's
    real audio_file - that's a local filesystem path for local-folder
    books, or a remote Plex/Audiobookshelf streaming URL otherwise."""
    try:
        path = request.args.get('path', '')
        if not path:
            return jsonify({'error': 'Fichier audio introuvable'}), 404

        servers_by_host, allowed_roots = configured_sources()

        if path.startswith('http://') or path.startswith('https://'):
            from urllib.parse import urlparse
            server = servers_by_host.get(urlparse(path).netloc.lower())
            if server is None:
                return jsonify({'error': 'Source non autorisée'}), 403
            path = with_server_token(path, server)
            headers = {}
            if 'Range' in request.headers:
                headers['Range'] = request.headers['Range']
            upstream = requests.get(path, headers=headers, stream=True, timeout=15, allow_redirects=False)
            # Hop-by-hop headers (RFC 7230 6.1) describe the upstream
            # connection, not the content, and a WSGI app must not set them:
            # waitress raises on e.g. Keep-Alive (sent by Audiobookshelf on
            # ranged responses), turning every such request into a 500.
            # content-encoding: requests already decoded the body.
            excluded = {'content-encoding'} | HOP_BY_HOP_HEADERS
            connection_tokens = {
                t.strip().lower() for t in upstream.headers.get('Connection', '').split(',') if t.strip()
            }
            response_headers = [
                (k, v) for k, v in upstream.headers.items()
                if k.lower() not in excluded and k.lower() not in connection_tokens
            ]
            def body():
                # Releases the upstream connection as soon as the client goes
                # away (seek, chapter change, app closed): the WSGI server
                # closes this generator, which runs the finally.
                try:
                    yield from upstream.iter_content(chunk_size=STREAM_CHUNK_BYTES)
                finally:
                    upstream.close()

            return Response(body(), status=upstream.status_code, headers=response_headers)

        AUDIO_EXTENSIONS = {'.mp3', '.m4b', '.m4a', '.flac', '.ogg', '.wav', '.aac', '.opus'}
        file_path = Path(path).resolve()
        if file_path.suffix.lower() not in AUDIO_EXTENSIONS or not file_path.is_file():
            return jsonify({'error': 'Fichier audio introuvable'}), 404
        if not any(root == file_path or root in file_path.parents for root in allowed_roots):
            return jsonify({'error': 'Source non autorisée'}), 403

        return send_file(str(file_path), conditional=True)
    except Exception as e:
        logger.exception(f"Failed to stream local audio for cast: {e}")
        return internal_error()
