"""First-run setup + login dialog with Master Password / Quick PIN."""
from __future__ import annotations
from PySide6 import QtCore, QtGui, QtWidgets

from .. import security


class LoginDialog(QtWidgets.QDialog):
    """Returns the derived DB key via `result_key` when accept()ed."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Portable Accounting — Secure Login")
        self.setMinimumWidth(420)
        self.result_key: bytes | None = None

        layout = QtWidgets.QVBoxLayout(self)

        hdr = QtWidgets.QLabel("<h2>Portable Accounting</h2>"
                               "<p>Pendrive-bound · AES-256 encrypted</p>")
        hdr.setTextFormat(QtCore.Qt.RichText)
        layout.addWidget(hdr)

        self.volume_lbl = QtWidgets.QLabel(f"USB binding: <code>{security.current_volume_serial()}</code>")
        self.volume_lbl.setTextFormat(QtCore.Qt.RichText)
        layout.addWidget(self.volume_lbl)

        self.stack = QtWidgets.QStackedWidget()
        layout.addWidget(self.stack, 1)

        if security.is_initialized():
            self.stack.addWidget(self._build_login_page())
        else:
            self.stack.addWidget(self._build_setup_page())

    # ---------- First-run setup ----------
    def _build_setup_page(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        f = QtWidgets.QFormLayout(w)
        info = QtWidgets.QLabel("<b>First-time setup.</b> Choose a strong master "
                                "password and a 4–8 digit PIN for quick unlock. "
                                "The database will be AES-256 encrypted and bound "
                                "to this USB drive.")
        info.setWordWrap(True)
        f.addRow(info)
        self.setup_pw = QtWidgets.QLineEdit(); self.setup_pw.setEchoMode(QtWidgets.QLineEdit.Password)
        self.setup_pw2 = QtWidgets.QLineEdit(); self.setup_pw2.setEchoMode(QtWidgets.QLineEdit.Password)
        self.setup_pin = QtWidgets.QLineEdit(); self.setup_pin.setEchoMode(QtWidgets.QLineEdit.Password)
        self.setup_pin.setMaxLength(8); self.setup_pin.setValidator(QtGui.QIntValidator(0, 99999999))
        self.setup_idle = QtWidgets.QSpinBox(); self.setup_idle.setRange(1, 60); self.setup_idle.setValue(10)
        f.addRow("Master password", self.setup_pw)
        f.addRow("Confirm password", self.setup_pw2)
        f.addRow("Quick PIN (4–8 digits)", self.setup_pin)
        f.addRow("Auto-lock minutes", self.setup_idle)
        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        btns.accepted.connect(self._on_setup)
        btns.rejected.connect(self.reject)
        f.addRow(btns)
        return w

    def _on_setup(self):
        pw = self.setup_pw.text()
        pw2 = self.setup_pw2.text()
        pin = self.setup_pin.text()
        if len(pw) < 8:
            QtWidgets.QMessageBox.warning(self, "Weak password", "Use at least 8 characters."); return
        if pw != pw2:
            QtWidgets.QMessageBox.warning(self, "Mismatch", "Password confirmation does not match."); return
        if not (4 <= len(pin) <= 8):
            QtWidgets.QMessageBox.warning(self, "PIN", "PIN must be 4–8 digits."); return
        try:
            self.result_key = security.initialize_security(pw, pin, self.setup_idle.value())
            security.enable_pin_quick_unlock(pw, pin)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Setup failed", str(e)); return
        self.accept()

    # ---------- Login ----------
    def _build_login_page(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)

        self.tabs = QtWidgets.QTabWidget()
        v.addWidget(self.tabs)

        # Password tab
        pw_tab = QtWidgets.QWidget(); pf = QtWidgets.QFormLayout(pw_tab)
        self.login_pw = QtWidgets.QLineEdit(); self.login_pw.setEchoMode(QtWidgets.QLineEdit.Password)
        pf.addRow("Master password", self.login_pw)
        self.tabs.addTab(pw_tab, "Password")

        # PIN tab
        pin_tab = QtWidgets.QWidget(); pf2 = QtWidgets.QFormLayout(pin_tab)
        self.login_pin = QtWidgets.QLineEdit(); self.login_pin.setEchoMode(QtWidgets.QLineEdit.Password)
        self.login_pin.setMaxLength(8); self.login_pin.setValidator(QtGui.QIntValidator(0, 99999999))
        pf2.addRow("Quick PIN", self.login_pin)
        self.tabs.addTab(pin_tab, "PIN")

        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        btns.accepted.connect(self._on_login)
        btns.rejected.connect(self.reject)
        v.addWidget(btns)

        self.login_pw.returnPressed.connect(btns.button(QtWidgets.QDialogButtonBox.Ok).click)
        self.login_pin.returnPressed.connect(btns.button(QtWidgets.QDialogButtonBox.Ok).click)
        return w

    def _on_login(self):
        if self.tabs.currentIndex() == 0:
            key = security.authenticate(self.login_pw.text(), is_pin=False)
        else:
            key = security.authenticate(self.login_pin.text(), is_pin=True)
        if key is None:
            QtWidgets.QMessageBox.critical(
                self, "Access denied",
                "Authentication failed. This usually means a wrong password/PIN "
                "or the software is running from an unauthorized USB drive.")
            return
        self.result_key = key
        self.accept()
