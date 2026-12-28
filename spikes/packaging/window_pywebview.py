#!/usr/bin/env python3
"""Route 4: PR #136's app.py, unchanged, started from inside a bundle.
Server and window share one process, so there is no child to leave behind."""
import json
import os
import sys
import threading
import time
import urllib.request
from pathlib import Path

import sidecar


def main():
    if sys.argv[1:2] == ['probe']:
        return sidecar.main()
    from beets import config
    lock = sidecar.lock_library(config.config_dir())
    sidecar.use_bundled_tools()
    import app
    port = app.free_port()
    os.environ['BEETSGUI_PORT'] = str(port)
    sidecar.import_server(port)

    def announce():
        while True:
            try:
                urllib.request.urlopen(f'http://localhost:{port}/status', timeout=5).read()
                return sidecar.say('sidecar.ready', port=port, pid=os.getpid(),
                                   seconds=round(time.monotonic() - sidecar.STARTED, 2))
            except OSError:
                time.sleep(0.05)
    threading.Thread(target=announce, daemon=True).start()
    app.main()
    del lock


if __name__ == '__main__':
    main()
