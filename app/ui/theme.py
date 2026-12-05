"""Global theme: colour tokens + Qt stylesheet.

A single source of truth for colours, spacing, radius and typography so
widgets stay visually consistent and easy to adjust later."""
from __future__ import annotations
from PySide6 import QtGui


# ---------- Design tokens ----------
TOKENS = {
    "font_family":   "Segoe UI, SF Pro Text, Inter, system-ui",
    "radius_sm":     "6px",
    "radius_md":     "10px",
    "radius_lg":     "14px",
    "spacing_xs":    "4px",
    "spacing_sm":    "8px",
    "spacing_md":    "12px",
    "spacing_lg":    "20px",

    # Light palette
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

    "success":       "#16a34a",
    "success_soft":  "#dcfce7",
    "warning":       "#d97706",
    "warning_soft":  "#fef3c7",
    "danger":        "#dc2626",
    "danger_soft":   "#fee2e2",
    "info":          "#0284c7",
    "info_soft":     "#e0f2fe",

    # Chart palette (color-blind friendly, works on light & dark)
    "chart_1":       "#2563eb",
    "chart_2":       "#0ea5e9",
    "chart_3":       "#16a34a",
    "chart_4":       "#f59e0b",
    "chart_5":       "#dc2626",
    "chart_6":       "#8b5cf6",
}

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
    padding: 10px 18px;
    margin: 2px 10px;
    border-radius: {radius_md};
    color: {sidebar_text};
}
QListWidget#sidebar::item:hover   { background: {sidebar_hover}; color: #ffffff; }
QListWidget#sidebar::item:selected{ background: {sidebar_active}; color: #ffffff; }
QLabel#sidebarBrand    { color: #ffffff; font-size: 14pt; font-weight: 700;
                         padding: 10px 20px; }
QLabel#sidebarCaption  { color: {sidebar_label}; font-size: 8pt;
                         padding: 14px 20px 4px; letter-spacing: 1px; }

/* ---------------- Top toolbar ---------------- */
QToolBar {
    background: {bg_elev}; border: none; border-bottom: 1px solid {border};
    spacing: 6px; padding: 6px 12px;
}
QToolBar QLabel { color: {text_muted}; }

/* ---------------- Buttons ---------------- */
QPushButton {
    background: {bg_elev};
    border: 1px solid {border};
    padding: 7px 14px;
    border-radius: {radius_sm};
    color: {text};
}
QPushButton:hover    { background: {bg_subtle}; }
QPushButton:pressed  { background: {border}; }
QPushButton#primary, QPushButton[primary="true"] {
    background: {primary}; color: #ffffff; border: 1px solid {primary};
    font-weight: 600;
}
QPushButton#primary:hover, QPushButton[primary="true"]:hover {
    background: {primary_hover};
}
QPushButton#danger { background: {danger}; color: #ffffff; border: 1px solid {danger}; }
QPushButton#ghost  { background: transparent; border: 1px solid transparent;
                     color: {primary}; }
QPushButton#ghost:hover { background: {primary_soft}; }

/* ---------------- Inputs ---------------- */
QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QTextEdit {
    background: {bg_elev}; border: 1px solid {border};
    border-radius: {radius_sm}; padding: 6px 10px;
    selection-background-color: {primary_soft};
}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus,
QSpinBox:focus, QDoubleSpinBox:focus, QTextEdit:focus {
    border: 1px solid {primary};
}
QComboBox::drop-down, QDateEdit::drop-down, QSpinBox::up-button,
QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    border: none;
}

/* ---------------- Group boxes & cards ---------------- */
QGroupBox {
    background: {bg_elev};
    border: 1px solid {border};
    border-radius: {radius_md};
    margin-top: 14px;
    padding: 18px 14px 12px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin; subcontrol-position: top left;
    padding: 2px 10px; left: 10px; color: {text};
}
QFrame[card="true"] {
    background: {bg_elev};
    border: 1px solid {border};
    border-radius: {radius_md};
}

/* ---------------- Tables ---------------- */
QTableWidget, QTableView {
    background: {bg_elev};
    alternate-background-color: {bg_subtle};
    gridline-color: {border};
    border: 1px solid {border};
    border-radius: {radius_sm};
    selection-background-color: {primary_soft};
    selection-color: {text};
}
QHeaderView::section {
    background: {bg_subtle};
    color: {text_muted};
    border: none;
    border-bottom: 1px solid {border};
    border-right: 1px solid {border};
    padding: 8px 10px;
    font-weight: 600;
    text-transform: uppercase;
    font-size: 8pt;
    letter-spacing: 0.5px;
}
QTableWidget::item { padding: 6px 8px; }

/* ---------------- Tabs ---------------- */
QTabWidget::pane { border: 1px solid {border}; border-radius: {radius_md};
                   top: -1px; background: {bg_elev}; }
QTabBar::tab {
    background: transparent;
    border: 1px solid transparent;
    padding: 8px 16px;
    margin-right: 2px;
    color: {text_muted};
    font-weight: 500;
}
QTabBar::tab:hover    { color: {text}; }
QTabBar::tab:selected { background: {bg_elev}; color: {primary};
                        border: 1px solid {border}; border-bottom: 2px solid {primary}; }

/* ---------------- Scrollbars ---------------- */
QScrollBar:vertical   { width: 10px; background: transparent; }
QScrollBar:horizontal { height: 10px; background: transparent; }
QScrollBar::handle    { background: {border_strong}; border-radius: 4px; }
QScrollBar::handle:hover { background: {text_muted}; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }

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


def apply(app) -> None:
    """Apply the stylesheet + palette to the QApplication."""
    app.setStyle("Fusion")
    pal = QtGui.QPalette()
    pal.setColor(QtGui.QPalette.Window, QtGui.QColor(TOKENS["bg"]))
    pal.setColor(QtGui.QPalette.WindowText, QtGui.QColor(TOKENS["text"]))
    pal.setColor(QtGui.QPalette.Base, QtGui.QColor(TOKENS["bg_elev"]))
    pal.setColor(QtGui.QPalette.Text, QtGui.QColor(TOKENS["text"]))
    pal.setColor(QtGui.QPalette.Highlight, QtGui.QColor(TOKENS["primary"]))
    pal.setColor(QtGui.QPalette.HighlightedText, QtGui.QColor("#ffffff"))
    app.setPalette(pal)
    app.setStyleSheet(build_stylesheet())
