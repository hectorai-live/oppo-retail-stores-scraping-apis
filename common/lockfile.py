"""A PID lock file, so two runs cannot fight over the same Chrome.

This is not a hypothetical. A Croma run in this project already died with
`InvalidSessionIdException` because a scheduled run and a hand-typed
`python run_all.py` were driving Chrome at the same time. Selenium sessions do
not share; whichever one loses gets a dead browser mid-scrape and the day's rows
are lost. The other duplicate-work hazard is the same shape: two passes on one
day both load into BigQuery, and while the delete-then-append path makes that
harmless for the data, it doubles the run time and sends two reports.

Two locks are used, for two different questions:

    logs/service.lock   is another scheduler already running?  (held for the
                        whole service lifetime)
    logs/pass.lock      are scrapers running RIGHT NOW?        (held only while
                        subprocesses are alive, by the service AND by run_all.py)

A stale lock is reclaimed rather than fatal: the PID inside is checked, and a
lock owned by a process that no longer exists is taken over. Otherwise one
`kill -9` would wedge the scheduler until someone noticed and deleted a file.
"""
from __future__ import annotations

import os


class LockBusy(RuntimeError):
    """Raised when the lock is held by a process that is still alive."""

    def __init__(self, path, pid):
        self.path = path
        self.pid = pid
        super().__init__(f"already locked by PID {pid} ({path})")


def _alive(pid):
    """Is this PID running? Signal 0 checks without touching the process."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True     # exists, owned by someone else
    except OSError:
        return True     # unknown - assume alive, refusing is the safe direction
    return True


def _read_pid(path):
    try:
        with open(path, encoding="utf-8") as file:
            return int(file.read().strip().split()[0])
    except (OSError, ValueError, IndexError):
        return 0


class FileLock:
    """Context manager holding `path` for the current process.

        with FileLock(path, "scheduled pass"):
            ...

    Raises LockBusy if a live process holds it.
    """

    def __init__(self, path, label=""):
        self.path = str(path)
        self.label = label
        self._held = False

    def acquire(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        try:
            handle = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            owner = _read_pid(self.path)
            if _alive(owner) and owner != os.getpid():
                raise LockBusy(self.path, owner) from None
            # Stale: the owner is gone (or it is us). Take it over.
            try:
                os.unlink(self.path)
            except OSError:
                pass
            handle = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)

        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(f"{os.getpid()} {self.label}\n")
        self._held = True
        return self

    def release(self):
        if not self._held:
            return
        # Only remove a lock this process still owns - never delete someone
        # else's after a stale takeover race.
        if _read_pid(self.path) == os.getpid():
            try:
                os.unlink(self.path)
            except OSError:
                pass
        self._held = False

    def __enter__(self):
        return self.acquire()

    def __exit__(self, *_exc):
        self.release()
        return False
