"""Process-scoped Resolve exclusion and heartbeat for long running reservations."""

from contextlib import contextmanager
import fcntl
import threading


@contextmanager
def host_lock(root):
    with (root / "resolve.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Resolve busy in another process") from None
        yield


@contextmanager
def keep_alive(queue, job, *, monitor=True):
    stop = threading.Event()
    errors = []

    def check():
        if errors:
            raise ValueError("Reservation interrupted") from errors[0]
        queue.heartbeat(job["id"], job["token"], monitor=monitor)

    def pulse():
        while not stop.wait(15):
            try:
                check()
            except Exception as error:
                errors.append(error)
                return

    thread = threading.Thread(target=pulse, daemon=True)
    thread.start()
    try:
        check()
        yield check
    finally:
        stop.set()
        thread.join()
