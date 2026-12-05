"""Portable Accounting — main entry point.

Launches the login dialog, opens the SQLCipher database with the derived key,
seeds the uploaded sample data on first run, and shows the main window."""
from __future__ import annotations
import os, sys, traceback

# Ensure relative imports work both under PyInstaller and from source.
if getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(sys.executable))
else:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import debug as _debug
_debug.maybe_attach_console()
_debug.install_crash_handler()

from PySide6 import QtCore, QtGui, QtWidgets

from app import database, security, seed_data
from app.ui.login import LoginDialog
from app.ui.mainwindow import MainWindow
from app.ui import theme


def _fatal(parent, title, msg):
    QtWidgets.QMessageBox.critical(parent, title, msg)


def main() -> int:
    QtCore.QCoreApplication.setApplicationName("Portable Accounting")
    QtCore.QCoreApplication.setOrganizationName("PendriveAccounts")

    app = QtWidgets.QApplication(sys.argv)
    from app import ui_state
    theme.apply(app, mode=ui_state.get_theme())

    # Login / first-run
    dlg = LoginDialog()
    if dlg.exec() != QtWidgets.QDialog.Accepted or dlg.result_key is None:
        return 0

    # Open encrypted DB
    try:
        db = database.DB(dlg.result_key.hex())
        db.open()
        database.set_current(db)
    except Exception as e:
        _fatal(None, "Database error", f"{e}\n\n{traceback.format_exc()}")
        return 1

    # Apply session identity selected in the login dialog
    from app import session as _sess
    _sess.set_user(getattr(dlg, "login_username", "ADMIN"),
                   getattr(dlg, "login_role", "ADMIN"),
                   getattr(dlg, "login_user_id", None))

    # Seed on first launch (only if the DB is empty)
    try:
        seed_data.seed_all(db, user=_sess.user())
    except Exception as e:
        _fatal(None, "Seed error", f"Could not load sample data:\n{e}")

    if not database.is_encryption_available():
        QtWidgets.QMessageBox.warning(
            None, "No SQLCipher",
            "Warning: SQLCipher bindings not installed; database is NOT encrypted. "
            "Install 'sqlcipher3-binary' before deploying to a pendrive.")

    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
