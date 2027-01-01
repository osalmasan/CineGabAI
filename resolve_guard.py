"""One cooperative host writer across projects, local checkouts and sessions."""

from contextlib import contextmanager
import os
from resource_manager import host_lock, keep_alive
from task_queue import Queue
import memory_watchdog


@contextmanager
def live_access(label, *, write=False):
    if os.getenv("CINEGABAI_OFFLINE_WORKER"):
        raise ValueError("Offline worker cannot access Resolve")
    if write:
        memory_watchdog.check()
    q = Queue()
    with host_lock(q.root):
        job = q.claim(f"host-{os.getpid()}", authorize=True, direct=label)
        try:
            with keep_alive(q, job, monitor=write) as checkpoint:
                yield checkpoint
                checkpoint()
        except BaseException:
            q.finish(
                job["id"],
                job["token"],
                "Verify host state before retry" if write else "Read failed",
                failed=True,
                restored=not write,
                recovery=write,
            )
            raise
        else:
            q.finish(
                job["id"],
                job["token"],
                "View restored" if write else "Read completed",
                restored=True,
            )
