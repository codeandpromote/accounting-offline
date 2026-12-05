"""Non-blocking toast notifications that slide into the bottom-right of the
main window and fade out after a few seconds.  Much friendlier than modal
MessageBox popups during data entry."""
from __future__ import annotations
from PySide6 import QtCore, QtGui, QtWidgets

from .theme import TOKENS


_KINDS = {
    "info":    (TOKENS["info"],    TOKENS["info_soft"],    "ⓘ"),
    "success": (TOKENS["success"], TOKENS["success_soft"], "✓"),
    "warning": (TOKENS["warning"], TOKENS["warning_soft"], "⚠"),
    "error":   (TOKENS["danger"],  TOKENS["danger_soft"],  "✕"),
}


class Toast(QtWidgets.QFrame):
    """Single toast widget; stack manager is `ToastStack` below."""
    def __init__(self, parent, text: str, kind: str = "info", ms: int = 3200):
        super().__init__(parent)
        bg_strong, bg_soft, glyph = _KINDS.get(kind, _KINDS["info"])
        self.setStyleSheet(
            f"QFrame {{ background: {bg_soft}; border: 1px solid {bg_strong};"
            f"  border-radius: 10px; }} "
            f"QLabel#t {{ color: {bg_strong}; font-weight: 600; font-size: 11pt; }} "
            f"QLabel#g {{ color: {bg_strong}; font-size: 18pt; font-weight: 700; }} "
        )
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        self.setWindowFlags(QtCore.Qt.FramelessWindowHint | QtCore.Qt.Tool | QtCore.Qt.WindowStaysOnTopHint)
        h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(14, 10, 16, 10); h.setSpacing(12)
        g = QtWidgets.QLabel(glyph); g.setObjectName("g")
        t = QtWidgets.QLabel(text);  t.setObjectName("t"); t.setWordWrap(True)
        h.addWidget(g); h.addWidget(t, 1)
        self.setMinimumWidth(320); self.setMaximumWidth(460)
        self._opacity = QtWidgets.QGraphicsOpacityEffect(self); self._opacity.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity)
        self._ms = ms
        self._anim_in = QtCore.QPropertyAnimation(self._opacity, b"opacity")
        self._anim_in.setDuration(180); self._anim_in.setStartValue(0.0); self._anim_in.setEndValue(1.0)
        self._anim_out = QtCore.QPropertyAnimation(self._opacity, b"opacity")
        self._anim_out.setDuration(260); self._anim_out.setStartValue(1.0); self._anim_out.setEndValue(0.0)
        self._anim_out.finished.connect(self.close)

    def pop(self):
        self.show()
        self._anim_in.start()
        QtCore.QTimer.singleShot(self._ms, self._anim_out.start)


class ToastStack(QtCore.QObject):
    """Install on a QMainWindow via `ToastStack(win)` and call .show(text, kind)."""
    def __init__(self, host: QtWidgets.QMainWindow):
        super().__init__(host)
        self.host = host
        self._stack: list[Toast] = []

    def show(self, text: str, kind: str = "info", ms: int = 3200):
        t = Toast(self.host, text, kind, ms)
        self._stack.append(t)
        self._reposition()
        t.destroyed.connect(lambda _=None, w=t: self._gone(w))
        t.pop()

    def _gone(self, w):
        if w in self._stack:
            self._stack.remove(w)
        try:
            self._reposition()
        except RuntimeError:
            # host already destroyed (app shutting down); nothing to reposition
            pass

    def _reposition(self):
        try:
            g = self.host.geometry()
        except RuntimeError:
            return
        x0 = g.x() + g.width() - 24
        y  = g.y() + g.height() - 24
        for t in reversed(self._stack):
            try:
                t.adjustSize()
                t.move(x0 - t.width(), y - t.height())
                y -= t.height() + 10
            except RuntimeError:
                pass
