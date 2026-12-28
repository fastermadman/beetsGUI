"""
Starts the sound engine (`engine/decks`) and tells the page where it is.

The engine is a process of its own with its own door: the page talks to it over a
local socket, not through this server, so music never waits for Python. The engine
ends by itself when no page has been there for ten seconds.
"""
import json
import os
import select
import subprocess
import threading
from pathlib import Path

from flask import Blueprint, jsonify

START = 10      # seconds for the engine to open the sound card

_lock = threading.Lock()
_engine = None  # (process, {'port': …, 'secret': …})


def program():
    """The built `engine/decks`, or None if it has not been built."""
    path = Path(os.environ.get('BEETSGUI_DECKS') or
                Path(__file__).parent / 'engine/target/release/decks')
    return str(path) if os.access(path, os.X_OK) else None


def _refuse(code, why=''):
    return jsonify({'ok': False, 'code': code, 'values': {'why': why}}), 503


routes = Blueprint('decks', __name__)


@routes.route('/engine/start', methods=['POST'])
def start():
    """The door of the running engine, which is started if there is none."""
    global _engine
    with _lock:
        if not (_engine and _engine[0].poll() is None):
            path = program()
            if not path:
                return _refuse('engine.not_built')
            # A session of its own: Ctrl+C in the Terminal is for the server.
            process = subprocess.Popen([path, 'serve'], stdin=subprocess.DEVNULL,
                                       stdout=subprocess.PIPE, start_new_session=True)
            ready, _, _ = select.select([process.stdout], [], [], START)
            line = process.stdout.readline() if ready else b''
            if not line:
                process.kill()
                process.wait()
                return _refuse('engine.no_sound')
            _engine = process, json.loads(line)
        return jsonify({'ok': True, **_engine[1]})
