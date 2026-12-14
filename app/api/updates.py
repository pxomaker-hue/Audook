"""Update endpoints (see app/utils/updater.py for the repository format).

Windows desktop flow: POST /api/update/download starts a background download, the UI polls
GET /api/update/download for progress, then asks Electron to launch the installer. Electron
reads the verified file's path from GET /api/update/installer and starts it *detached from
itself*: launched from this backend, the installer was killed along with the backend's
process tree when the app quit, so nothing was ever installed."""

import os
import sys
import threading

from flask import Blueprint, jsonify, request

import app
from app.utils import logger, updater

bp = Blueprint('updates', __name__)


def _headless():
    return os.environ.get('AUDOOK_HEADLESS') == '1'


def _local_desktop_only():
    """The download/install endpoints only serve the local desktop UI."""
    return (request.remote_addr in ('127.0.0.1', '::1') and not request.headers.get('X-Forwarded-For')
            and not _headless())


class _Job:
    """The single in-flight (or finished) desktop download."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.state = 'idle'  # idle | downloading | ready | error
        self.version = None
        self.received = 0
        self.total = 0
        self.error = ''
        self.path = None
        self.cancel = threading.Event()

    def _as_dict(self):
        return {'state': self.state, 'version': self.version, 'received': self.received,
                'total': self.total, 'error': self.error}

    def snapshot(self):
        with self.lock:
            return self._as_dict()


_job = _Job()


def _run(job, info, cancel):
    def progress(received, total):
        with job.lock:
            if job.cancel is cancel:
                job.received, job.total = received, total
    try:
        path = updater.download(info['asset'], on_progress=progress, cancel_event=cancel)
    except updater.Cancelled:
        return
    except updater.UpdateError as e:
        logger.error(f'Update download failed: {e}')
        with job.lock:
            if job.cancel is cancel:
                job.state, job.error = 'error', str(e)
        return
    with job.lock:
        if job.cancel is cancel:
            job.state, job.path = 'ready', path


@bp.route('/api/update/check', methods=['GET'])
def check_update():
    """?platform=windows|android (default: windows, or the NAS' own status when headless).
    ?current=x.y.z lets the Android app compare its own version, not the NAS'."""
    platform = request.args.get('platform') or 'windows'
    try:
        result = updater.check(platform, request.args.get('current') or None)
    except updater.UpdateError as e:
        message = str(e)  # our own French messages, never a raw library exception
        return jsonify({'error': message, 'current': app.__version__}), 502
    # A container can't replace itself: the NAS image is rebuilt by hand.
    result['selfUpdate'] = platform == 'android' or (platform == 'windows' and not _headless())
    return jsonify(result)


@bp.route('/api/update/download', methods=['POST'])
def start_download():
    if not _local_desktop_only():
        return jsonify({'error': 'Forbidden'}), 403
    try:
        info = updater.check('windows')
    except updater.UpdateError as e:
        message = str(e)  # our own French messages
        return jsonify({'error': message}), 502
    if not info['available']:
        return jsonify({'error': 'Aucune mise à jour disponible'}), 409
    with _job.lock:
        # Already downloading or downloaded this version: just report it.
        if _job.version == info['latest'] and _job.state in ('downloading', 'ready'):
            if _job.state != 'ready' or (_job.path and os.path.isfile(_job.path)):
                return jsonify(_job._as_dict())
        _job.cancel.set()
        _job.reset()
        _job.state, _job.version, _job.total = 'downloading', info['latest'], info['asset']['size']
        cancel = _job.cancel
    threading.Thread(target=_run, args=(_job, info, cancel), daemon=True).start()
    return jsonify(_job.snapshot())


@bp.route('/api/update/download', methods=['GET'])
def download_progress():
    if not _local_desktop_only():
        return jsonify({'error': 'Forbidden'}), 403
    return jsonify(_job.snapshot())


@bp.route('/api/update/download', methods=['DELETE'])
def cancel_download():
    if not _local_desktop_only():
        return jsonify({'error': 'Forbidden'}), 403
    with _job.lock:
        _job.cancel.set()
        _job.reset()
    return jsonify(_job.snapshot())


@bp.route('/api/update/installer', methods=['GET'])
def installer_path():
    """For Electron's main process only: the verified installer to launch."""
    if not _local_desktop_only() or sys.platform != 'win32':
        return jsonify({'error': 'Forbidden'}), 403
    with _job.lock:
        if _job.state != 'ready' or not _job.path or not os.path.isfile(_job.path):
            return jsonify({'error': "Aucune mise à jour téléchargée"}), 409
        return jsonify({'path': _job.path, 'version': _job.version})
