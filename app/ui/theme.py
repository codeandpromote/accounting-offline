"""Global theme: colour tokens + Qt stylesheet.

A single source of truth for colours, spacing, radius and typography.
Supports Light and Dark modes. `TOKENS` is the live, mutable dict every
widget reads — `set_mode("light"|"dark")` swaps it in place and reapplies
the stylesheet to the running QApplication."""
from __future__ import annotations
from PySide6 import QtCore, QtGui, QtWidgets


class _ThemeBus(QtCore.QObject):
    """Emits `changed` after the stylesheet is re-applied. Widgets that
    hold inline stylesheets (cards, badges, hard-coded buttons) connect
    to this to re-read fresh TOKENS values."""
    changed = QtCore.Signal()


BUS = _ThemeBus()


# ------------------------------------------------------------------ Light
_LIGHT = {
    "font_family":   "Segoe UI, SF Pro Text, Inter, system-ui",
    "radius_sm":     "6px",
    "radius_md":     "10px",
    "radius_lg":     "14px",
    "spacing_xs":    "4px",
    "spacing_sm":    "8px",
    "spacing_md":    "12px",
    "spacing_lg":    "20px",

    "bg":            "#f5f7fb",
    "bg_elev":       "#ffffff",
    "bg_subtle":     "#eef2f8",
    "text":          "#1a2234",
    "text_muted":    "#5b6679",
    "border":        "#dde3ed",
    "border_strong": "#c1c9d6",
    "primary":       "#2563eb",
    "primary_hover": "#1d4ed8",
    "primary_soft":  "#dbeafe",
    "sidebar_bg":    "#0f172a",
    "sidebar_text":  "#cbd5e1",
    "sidebar_hover": "#1e293b",
    "sidebar_active":"#2563eb",
    "sidebar_label": "#64748b",

    "success":       "#16a34a", "success_soft": "#dcfce7",
    "warning":       "#d97706", "warning_soft": "#fef3c7",
    "danger":        "#dc2626", "danger_soft":  "#fee2e2",
    "info":          "#0284c7", "info_soft":    "#e0f2fe",

    "chart_1": "#2563eb", "chart_2": "#0ea5e9", "chart_3": "#16a34a",
    "chart_4": "#f59e0b", "chart_5": "#dc2626", "chart_6": "#8b5cf6",
}

# ------------------------------------------------------------------ Dark
_DARK = {
    "font_family":   "Segoe UI, SF Pro Text, Inter, system-ui",
    "radius_sm":     "6px",
    "radius_md":     "10px",
    "radius_lg":     "14px",
    "spacing_xs":    "4px",
    "spacing_sm":    "8px",
    "spacing_md":    "12px",
    "spacing_lg":    "20px",

    "bg":            "#0b1220",
    "bg_elev":       "#121a2e",
    "bg_subtle":     "#1a2338",
    "text":          "#e5eef6",
    "text_muted":    "#8c9ab3",
    "border":        "#243049",
    "border_strong": "#2f3d5c",
    "primary":       "#3b82f6",
    "primary_hover": "#60a5fa",
    "primary_soft":  "#1e3a8a",
    "sidebar_bg":    "#060b1a",
    "sidebar_text":  "#cbd5e1",
    "sidebar_hover": "#121b33",
    "sidebar_active":"#3b82f6",
    "sidebar_label": "#64748b",

    "success":       "#22c55e", "success_soft": "#0f3b22",
    "warning":       "#f59e0b", "warning_soft": "#3b2a0a",
    "danger":        "#ef4444", "danger_soft":  "#3b1515",
    "info":          "#0ea5e9", "info_soft":    "#082a3d",

    "chart_1": "#3b82f6", "chart_2": "#38bdf8", "chart_3": "#22c55e",
    "chart_4": "#fbbf24", "chart_5": "#ef4444", "chart_6": "#a78bfa",
}

TOKENS: dict[str, str] = dict(_LIGHT)
_CURRENT_MODE: str = "light"


def current_mode() -> str:
    return _CURRENT_MODE


CHART_PALETTE = [TOKENS["chart_1"], TOKENS["chart_2"], TOKENS["chart_3"],
                 TOKENS["chart_4"], TOKENS["chart_5"], TOKENS["chart_6"]]


def soft(color_hex: str, alpha: float = 0.14) -> str:
    """Return an `rgba(r,g,b,a)` CSS color.  Needed because Qt reads 8-char
    hex as `#AARRGGBB` (alpha FIRST), so the usual #RRGGBBAA trick breaks."""
    c = color_hex.lstrip("#")
    r, g, b = int(c[:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    return f"rgba({r},{g},{b},{alpha:.2f})"


# ---------- Qt stylesheet ----------
QSS = """
* { font-family: {font_family}; font-size: 10pt; color: {text}; }

QMainWindow, QWidget#centralHost { background: {bg}; }

/* ---------------- Sidebar ---------------- */
QListWidget#sidebar {
    background: {sidebar_bg};
    color: {sidebar_text};
    border: none;
    padding: 12px 0;
    outline: 0;
}
QListWidget#sidebar::item {
    padding: 10px 16px;
    margin: 2px 8px;
    border-radius: 6px;
}
QListWidget#sidebar::item:hover   { background: {sidebar_hover}; }
QListWidget#sidebar::item:selected{ background: {sidebar_active}; color: #ffffff; font-weight: 600; }

/* ---------------- Cards / panels ---------------- */
QGroupBox {
    background: {bg_elev};
    border: 1px solid {border};
    border-radius: {radius_md};
    margin-top: 14px;
    padding-top: 10px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: {text_muted};
    font-weight: 600;
}

/* ---------------- Buttons ---------------- */
QPushButton {
    background: {bg_elev};
    color: {text};
    border: 1px solid {border};
    padding: 6px 14px;
    border-radius: {radius_sm};
    font-weight: 500;
}
QPushButton:hover    { background: {bg_subtle}; }
QPushButton:pressed  { background: {primary_soft}; }
QPushButton:disabled { color: {text_muted}; background: {bg_subtle}; }
QPushButton[primary="true"] {
    background: {primary}; color: #ffffff; border: 1px solid {primary};
}
QPushButton[primary="true"]:hover { background: {primary_hover}; }

/* ---------------- Inputs ---------------- */
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {
    background: {bg_elev};
    border: 1px solid {border};
    border-radius: {radius_sm};
    padding: 5px 8px;
    selection-background-color: {primary};
    selection-color: #ffffff;
}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QPlainTextEdit:focus {
    border-color: {primary};
}

/* ---------------- Tables ---------------- */
QTableWidget, QTableView {
    background: {bg_elev};
    gridline-color: {border};
    alternate-background-color: {bg_subtle};
    selection-background-color: {primary_soft};
    selection-color: {text};
    border: 1px solid {border};
    border-radius: {radius_sm};
}
QHeaderView::section {
    background: {bg_subtle};
    color: {text};
    border: none;
    border-right: 1px solid {border};
    padding: 6px 10px;
    font-weight: 600;
}

/* ---------------- Toolbar + tabs ---------------- */
QToolBar {
    background: {bg_elev};
    border-bottom: 1px solid {border};
    spacing: 6px;
    padding: 4px 8px;
}
QTabWidget::pane { border: 1px solid {border}; border-radius: {radius_sm}; background: {bg_elev}; }
QTabBar::tab {
    background: transparent; padding: 7px 14px; margin-right: 2px;
    color: {text_muted};
    border-bottom: 2px solid transparent;
}
QTabBar::tab:selected { color: {text}; border-bottom: 2px solid {primary}; }

/* ---------------- Scroll bars ---------------- */
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: {border_strong}; min-height: 24px; border-radius: 6px; }
QScrollBar::handle:vertical:hover { background: {text_muted}; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }

QScrollBar:horizontal { background: transparent; height: 12px; }
QScrollBar::handle:horizontal { background: {border_strong}; min-width: 24px; border-radius: 6px; }
QScrollBar::handle:horizontal:hover { background: {text_muted}; }

/* ---------------- Status bar ---------------- */
QStatusBar { background: {bg_elev}; border-top: 1px solid {border};
             color: {text_muted}; }
"""


def build_stylesheet() -> str:
    """Substitute `{token}` placeholders without hitting str.format's own
    brace-escaping rules (CSS uses `{ }` everywhere)."""
    out = QSS
    for k, v in TOKENS.items():
        out = out.replace("{" + k + "}", v)
    return out


def _tokens_for(mode: str) -> dict:
    return dict(_DARK if mode == "dark" else _LIGHT)


def apply(app, mode: str = "light") -> None:
    """Apply the stylesheet + palette to the QApplication.

    `mode` is either "light" or "dark". Mutates the module-level TOKENS dict
    so every reader (widgets reading TOKENS["primary"], f-strings …) sees the
    new colour the next time they look it up."""
    global _CURRENT_MODE
    _CURRENT_MODE = "dark" if mode == "dark" else "light"
    new_tokens = _tokens_for(_CURRENT_MODE)
    TOKENS.clear(); TOKENS.update(new_tokens)
    # Rebuild the chart palette in place so imports see the updated values.
    CHART_PALETTE[:] = [TOKENS["chart_1"], TOKENS["chart_2"], TOKENS["chart_3"],
                        TOKENS["chart_4"], TOKENS["chart_5"], TOKENS["chart_6"]]

    app.setStyle("Fusion")
    pal = QtGui.QPalette()
    pal.setColor(QtGui.QPalette.Window, QtGui.QColor(TOKENS["bg"]))
    pal.setColor(QtGui.QPalette.WindowText, QtGui.QColor(TOKENS["text"]))
    pal.setColor(QtGui.QPalette.Base, QtGui.QColor(TOKENS["bg_elev"]))
    pal.setColor(QtGui.QPalette.Text, QtGui.QColor(TOKENS["text"]))
    pal.setColor(QtGui.QPalette.Button, QtGui.QColor(TOKENS["bg_elev"]))
    pal.setColor(QtGui.QPalette.ButtonText, QtGui.QColor(TOKENS["text"]))
    pal.setColor(QtGui.QPalette.ToolTipBase, QtGui.QColor(TOKENS["bg_elev"]))
    pal.setColor(QtGui.QPalette.ToolTipText, QtGui.QColor(TOKENS["text"]))
    pal.setColor(QtGui.QPalette.Highlight, QtGui.QColor(TOKENS["primary"]))
    pal.setColor(QtGui.QPalette.HighlightedText, QtGui.QColor("#ffffff"))
    app.setPalette(pal)
    app.setStyleSheet(build_stylesheet())
    BUS.changed.emit()


def set_mode(mode: str) -> None:
    """Live-swap theme on the running QApplication. Note: widgets that read
    TOKENS at construction time and stashed the hex strings inline (via
    f-strings into setStyleSheet) will keep the old colour until rebuilt;
    everything the global QSS controls repaints immediately."""
    app = QtWidgets.QApplication.instance()
    if app is not None:
        apply(app, mode)
