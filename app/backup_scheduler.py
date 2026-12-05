"""Auto-backup and crash-recovery coordination.

Three jobs, each owned by one timer the MainWindow keeps alive:

  1. Rolling 5-minute snapshot: writes one raw copy of the DB per day to
     `backups/YYYY-MM-DD/rolling-5min.db.enc`, overwriting as it goes.
     That one file is enough to recover from a cord-pull, USB-yank or
     OS crash with at most 5 minutes of data loss.

  2. End-of-day snapshot: at local midnight (or on first tick after it)
     writes `backups/YYYY-MM-DD/end-of-day.db.enc`. One file per calendar
     day, overwritten by a later tick on the same day so an active session
     keeps advancing it. Together with the rolling snapshot this gives
     every day on the drive its own point-in-time copy.

  3. Dirty-shutdown flag: `data/.running` exists while the app is alive
     and is removed on a clean quit. If it's there at startup, the last
     session didn't shut down cleanly (crash, USB yank, power loss, …) —
     MainWindow surfaces that so the user can roll back to a snapshot.
"""
from __future__ import annotations
import os
import time
from typing import Optional
from PySide6 import QtCore

from . import backup, paths


class BackupScheduler(QtCore.QObject):
    """Owns the two periodic timers. Start on MainWindow show, stop on quit."""

    snapshot_written = QtCore.Signal(str)    # path written
    snapshot_failed = QtCore.Signal(str)     # error message

    FIVE_MIN_MS = 5 * 60 * 1000
    EOD_CHECK_MS = 15 * 60 * 1000  # poll quarter-hourly for the date change

    def __init__(self, parent=None):
        super().__init__(parent)
        self._timer_5min = QtCore.QTimer(self); self._timer_5min.setInterval(self.FIVE_MIN_MS)
        self._timer_5min.timeout.connect(self._tick_rolling)
        self._timer_eod = QtCore.QTimer(self);  self._timer_eod.setInterval(self.EOD_CHECK_MS)
        self._timer_eod.timeout.connect(self._tick_end_of_day)
        self._last_eod_date: Optional[str] = None

    def start(self) -> None:
        self._timer_5min.start()
        self._timer_eod.start()
        # One immediate snapshot so there's always a recent file in today's
        # folder, even if the session is short. Deferred by Qt so it doesn't
        # race the MainWindow show.
        QtCore.QTimer.singleShot(2000, self._tick_rolling)

    def stop(self) -> None:
        self._timer_5min.stop()
        self._timer_eod.stop()

    def _tick_rolling(self) -> None:
        try:
            path = backup.rolling_5min_snapshot()
            self.snapshot_written.emit(path)
        except Exception as e:
            self.snapshot_failed.emit(str(e))

    def _tick_end_of_day(self) -> None:
        today = time.strftime("%Y-%m-%d")
        if self._last_eod_date == today:
            return
        try:
            path = backup.end_of_day_snapshot()
            self.snapshot_written.emit(path)
            self._last_eod_date = today
        except Exception as e:
            self.snapshot_failed.emit(str(e))


# --------- Dirty-shutdown flag ------------------------------------------------

def _flag_path() -> str:
    return os.path.join(paths.data_dir(), ".running")


def mark_running() -> None:
    """Write the dirty-shutdown flag. Safe to call repeatedly."""
    try:
        with open(_flag_path(), "w", encoding="utf-8") as f:
            f.write(str(int(time.time())))
    except OSError:
        pass


def clear_running() -> None:
    """Remove the dirty-shutdown flag. Called on clean quit."""
    try:
        os.remove(_flag_path())
    except OSError:
        pass


def was_dirty() -> bool:
    """Return True if the flag file is present at startup — i.e. last session
    didn't clear it."""
    return os.path.exists(_flag_path())


def latest_rolling_snapshot() -> Optional[str]:
    """Return the path to the most recent rolling snapshot, or None.
    Used by the recovery prompt to point the user at the right file."""
    root = paths.backups_dir()
    if not os.path.isdir(root):
        return None
    candidates = []
    for d in os.listdir(root):
        p = os.path.join(root, d, "rolling-5min.db.enc")
        if os.path.exists(p):
            try: candidates.append((os.path.getmtime(p), p))
            except OSError: pass
    if not candidates:
        return None
    candidates.sort(reverse=True)
    return candidates[0][1]
