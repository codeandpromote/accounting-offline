"""USB-unplug watchdog.

Polls, every N seconds:
  1. The data directory still exists (the drive is still mounted).
  2. The volume serial matches what was recorded at DB-open time.

If either check fails, the registered callback is fired once. The caller
(MainWindow) decides what to do — our policy is: warn, flush any pending
writes, close the DB handle, and quit cleanly.

On macOS/Linux the real-world check is directory presence — removing the
pendrive makes `data/` vanish immediately. On Windows, GetVolumeInformation
also confirms the drive letter still points at the same volume.
"""
from __future__ import annotations
import os
from PySide6 import QtCore

from . import security, paths


class USBWatcher(QtCore.QObject):
    """Emits `drive_lost(reason)` when the pendrive is no longer accessible."""
    drive_lost = QtCore.Signal(str)

    def __init__(self, interval_ms: int = 2000, parent=None):
        super().__init__(parent)
        self._expected_serial = security.read_config().get("volume_serial", "") or ""
        self._data_dir = paths.data_dir()
        self._db_path = os.path.join(self._data_dir, "accounting.db")
        self._fired = False
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self._tick)

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        if self._fired:
            return
        reason = self._check()
        if reason:
            self._fired = True
            self._timer.stop()
            self.drive_lost.emit(reason)

    def _check(self) -> str:
        if not os.path.isdir(self._data_dir):
            return "Data directory is no longer accessible."
        if not os.path.exists(self._db_path):
            return "Database file is no longer accessible."
        try:
            now_serial = security.current_volume_serial()
        except Exception:
            return "Could not read the drive's volume serial."
        if self._expected_serial and now_serial != self._expected_serial:
            return (f"Drive identity changed: expected {self._expected_serial}, "
                    f"now {now_serial}.")
        return ""
