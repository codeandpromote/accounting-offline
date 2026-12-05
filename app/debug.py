"""Debugging / crash reporting tools for the portable build.

A PyInstaller `--windowed` exe has no console, so any uncaught exception
otherwise vanishes silently.  This module:

1. `install_crash_handler()` — writes every uncaught Python exception AND
   every Qt warning to `data/errors.log` on the pendrive, then shows a
   friendly dialog that names the log path.
2. `maybe_attach_console()` — if `--debug` is on the command line (or the
   env var `PORTABLE_ACCT_DEBUG=1` is set), opens a Windows console so
   `print()` calls, Qt warnings and tracebacks appear live.
3. `env_report()` — returns a dict of runtime facts the user can copy and
   send back when something goes wrong.
"""
from __future__ import annotations
import ctypes
import datetime as _dt
import os
import platform
import sys
import traceback
from typing import Any

from . import paths


# --------------------------------------------------------------------------- #
# Logging                                                                     #
# --------------------------------------------------------------------------- #

def log_path() -> str:
    return os.path.join(paths.data_dir(), "errors.log")


def _write(msg: str) -> None:
    try:
        with open(log_path(), "a", encoding="utf-8") as fh:
            fh.write(msg.rstrip() + "\n")
    except Exception:
        # last-ditch: write to the exe directory
        try:
            with open(os.path.join(paths.app_root(), "errors.log"), "a", encoding="utf-8") as fh:
                fh.write(msg + "\n")
        except Exception:
            pass


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def log_info(msg: str) -> None:
    _write(f"[{_now()}] INFO  {msg}")


def log_error(msg: str) -> None:
    _write(f"[{_now()}] ERROR {msg}")


# --------------------------------------------------------------------------- #
# Crash handler                                                               #
# --------------------------------------------------------------------------- #

_installed = False


def install_crash_handler() -> None:
    """Route every uncaught exception into `data/errors.log` + a MessageBox."""
    global _installed
    if _installed:
        return
    _installed = True

    sys.excepthook = _py_excepthook
    # Wait until Qt is imported to hook message handler (do it lazily)
    try:
        from PySide6 import QtCore
        QtCore.qInstallMessageHandler(_qt_message_handler)
    except Exception:
        pass
    log_info(f"session started · {env_report()!r}")


def _py_excepthook(exc_type, exc, tb) -> None:
    tb_text = "".join(traceback.format_exception(exc_type, exc, tb))
    log_error("UNCAUGHT " + tb_text)
    try:
        from PySide6 import QtWidgets
        app = QtWidgets.QApplication.instance()
        if app is not None:
            msg = (f"{exc_type.__name__}: {exc}\n\n"
                   f"Full traceback written to:\n{log_path()}\n\n"
                   "Please send this file to support.")
            box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Critical,
                                        "Unexpected error", msg)
            box.setDetailedText(tb_text)
            box.exec()
    except Exception:
        pass
    # Keep default behaviour too
    sys.__excepthook__(exc_type, exc, tb)


def _qt_message_handler(mode, ctx, msg) -> None:
    from PySide6 import QtCore
    level = {
        QtCore.QtMsgType.QtDebugMsg:    "DEBUG",
        QtCore.QtMsgType.QtInfoMsg:     "INFO ",
        QtCore.QtMsgType.QtWarningMsg:  "WARN ",
        QtCore.QtMsgType.QtCriticalMsg: "CRIT ",
        QtCore.QtMsgType.QtFatalMsg:    "FATAL",
    }.get(mode, "QT   ")
    loc = f"{ctx.file}:{ctx.line}" if ctx and ctx.file else ""
    _write(f"[{_now()}] {level} qt {loc} {msg}")


# --------------------------------------------------------------------------- #
# Windows console attach (--debug mode)                                       #
# --------------------------------------------------------------------------- #

def maybe_attach_console() -> bool:
    """If the user passed --debug or set PORTABLE_ACCT_DEBUG=1, allocate a
    Windows console so `print()` and tracebacks are visible live.
    Returns True if console was attached."""
    want_debug = ("--debug" in sys.argv) or os.environ.get("PORTABLE_ACCT_DEBUG") == "1"
    if not want_debug:
        return False
    if platform.system() != "Windows":
        return False
    try:
        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        if kernel32.AllocConsole():
            # Re-attach Python's stdio to the fresh console
            sys.stdout = open("CONOUT$", "w", buffering=1, encoding="utf-8")
            sys.stderr = open("CONOUT$", "w", buffering=1, encoding="utf-8")
            sys.stdin  = open("CONIN$",  "r", encoding="utf-8")
            print("=" * 60)
            print("Portable Accounting · DEBUG MODE")
            print(env_report())
            print("Exceptions and Qt warnings are mirrored here and in errors.log")
            print("=" * 60)
            return True
    except Exception as e:
        log_error(f"console attach failed: {e!r}")
    return False


# --------------------------------------------------------------------------- #
# Environment snapshot                                                        #
# --------------------------------------------------------------------------- #

def env_report() -> dict[str, Any]:
    from . import database, security
    return {
        "app_version":    "1.0",
        "platform":       platform.platform(),
        "python":         sys.version.split()[0],
        "frozen":         bool(getattr(sys, "frozen", False)),
        "exe":            sys.executable,
        "app_root":       paths.app_root(),
        "data_dir":       paths.data_dir(),
        "db_exists":      os.path.exists(paths.db_path()),
        "sqlcipher":      database.is_encryption_available(),
        "config_present": os.path.exists(paths.config_path()),
        "volume_serial":  security.current_volume_serial(),
    }
