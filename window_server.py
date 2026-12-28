"""The server as app.py starts it: its own process, which ends when the
window's process ends, however that happens (#194).

The window holds the write end of a pipe on our stdin and never writes to it.
The kernel closes it on a quit, a force quit and a crash alike, so there is
one way to stop and it is always the same one. Then the running job is
aborted and our process group, ffmpeg included, is killed.

Run by app.py:  python window_server.py <ready-fd>
BEETSGUI_PORT says where to listen. One JSON line, {"code": ...}, is written
to <ready-fd>: server.ready or server.already_open.
"""
import json
import os
import signal
import socketserver
import sys
import threading
import time

JOB_GRACE = 5       # for beets to reach a checkpoint after an abort
TERM_GRACE = 2      # for ffmpeg to end by itself

_stopping = threading.Event()


def on_sigterm(*_):
    """End as usual, except while stop_everything() signals our own group."""
    if not _stopping.is_set():
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGTERM)


def take_parent_pipe() -> int:
    """Move the pipe off stdin. Some plugins (discogs, bpsync) ask for a code
    on stdin while loading; reading the pipe they would wait for ever. On
    /dev/null they fail at once and beets carries on without them."""
    pipe = os.dup(0)
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.close(null)
    return pipe


def stop_jobs(timeout: float = JOB_GRACE):
    """Drop the queue and abort the running job, so an import stops at a beets
    checkpoint rather than wherever the process happens to die."""
    import jobs
    for queued in jobs.queued():
        jobs.dequeue(queued.id)
    job = jobs.current()
    if job is None:
        return
    job.abort()
    job.done.wait(timeout=timeout)


def stop_everything():
    try:
        stop_jobs()
    finally:
        _stopping.set()
        os.killpg(0, signal.SIGTERM)    # ffmpeg and other helpers
        time.sleep(TERM_GRACE)
        os.killpg(0, signal.SIGKILL)    # anything left, and this process


def watch_parent(pipe: int):
    def wait():
        while os.read(pipe, 4096):
            pass
        stop_everything()

    threading.Thread(target=wait, name='parent-watch', daemon=True).start()


def make_server(app, port: int):
    """What Flask's app.run() uses underneath. Threaded because the import SSE
    stream holds a request open for the whole import."""
    from werkzeug.serving import ThreadedWSGIServer

    class Server(ThreadedWSGIServer):
        def server_bind(self):
            # HTTPServer.server_bind() reverse-resolves 127.0.0.1 via
            # socket.getfqdn() only to set server_name, which werkzeug
            # never reads. Launched from Finder that lookup goes through
            # mDNS and times out: ~30s before the window's page loads.
            socketserver.TCPServer.server_bind(self)

    return Server('127.0.0.1', port, app)


def main():
    ready = int(sys.argv[1])
    os.setpgid(0, 0)    # so killpg reaches our helpers and only them
    signal.signal(signal.SIGTERM, on_sigterm)     # only the main thread can
    watch_parent(take_parent_pipe())

    def say(code):
        os.write(ready, (json.dumps({'code': code}) + '\n').encode())
        os.close(ready)

    import serverlock
    try:
        serverlock.enable()
    except serverlock.AlreadyOpen:
        say('server.already_open')
        sys.exit(serverlock.EXIT_ALREADY_OPEN)

    import server       # reads BEETSGUI_PORT as it is imported
    httpd = make_server(server.app, int(os.environ['BEETSGUI_PORT']))
    say('server.ready')
    # What server.py's __main__ does at startup, which importing it skips:
    # carry out "Needs you" answers given before the last shutdown (#141).
    import importsession
    threading.Thread(target=importsession.wake, daemon=True).start()
    import analysis
    analysis.start(server.get_library_db_path, server.resolve_item_path)
    httpd.serve_forever()


if __name__ == '__main__':
    main()
