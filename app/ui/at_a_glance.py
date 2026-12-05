"""At a Glance — standalone daily Cash Sheet view.

Shows the same layout as the firm's reference XLSX: receipts grouped by
(Bank, Company) on the left, payments grouped by sub-section on the
right, Opening / Receipts / Payments / Closing summary at the top.

Independent of the global filter bar: picks its own date (defaults to
today), auto-refreshes on page visit and on voucher writes elsewhere in
the app. Exports to .xlsx via export_cash_sheet_xlsx so what you see is
exactly what you get in Excel.
"""
from __future__ import annotations
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from .common import fmt_amt, iso_to_display
from .theme import TOKENS, BUS as THEME_BUS
from ..exports import excel_export as _xls


class AtAGlancePage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(22, 18, 22, 18); root.setSpacing(12)

        # --- Header row: title + date picker + today + refresh + export ---
        top = QtWidgets.QHBoxLayout()
        self._title = QtWidgets.QLabel()
        self._apply_title(); THEME_BUS.changed.connect(self._apply_title)
        top.addWidget(self._title)
        top.addStretch(1)

        top.addWidget(QtWidgets.QLabel("Date:"))
        self.date = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd-MMM-yyyy")
        self.date.setMinimumHeight(32)
        self.date.dateChanged.connect(lambda *_: self._refresh())
        top.addWidget(self.date)

        self.b_today = QtWidgets.QPushButton("Today")
        self.b_today.clicked.connect(
            lambda: self.date.setDate(QtCore.QDate.currentDate()))
        top.addWidget(self.b_today)

        self.b_reload = QtWidgets.QPushButton("⟳  Refresh")
        self.b_reload.clicked.connect(self._refresh)
        top.addWidget(self.b_reload)

        self.b_export = QtWidgets.QPushButton("⬇  Export as Excel")
        self.b_export.setProperty("primary", True)
        self.b_export.clicked.connect(self._export)
        top.addWidget(self.b_export)

        root.addLayout(top)

        # --- Summary strip ---
        self._summary = QtWidgets.QLabel("")
        self._summary.setTextFormat(QtCore.Qt.RichText)
        self._summary.setStyleSheet("padding: 8px 0;")
        root.addWidget(self._summary)

        # --- Main table: 9 columns (5 receipts + 1 spacer + 3 payments) ---
        self.table = QtWidgets.QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            ["Sl.No.", "Party Name", "Amount", "Bank", "Company",
             "", "Sl.No.", "Party Name", "Amount"])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        hh = self.table.horizontalHeader()
        for i in range(9):
            hh.setSectionResizeMode(i, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        hh.setSectionResizeMode(7, QtWidgets.QHeaderView.Stretch)
        self.table.setColumnWidth(5, 12)
        root.addWidget(self.table, 1)

        self._refresh()

    def _apply_title(self):
        self._title.setText(
            f"<div style='font-size:22pt;font-weight:800;color:{TOKENS['text']}'>"
            "At a Glance — Daily Cash Sheet</div>"
            f"<div style='color:{TOKENS['text_muted']};margin-top:2px'>"
            "Receipts grouped by bank &amp; company · Payments grouped by section · "
            "Export as the exact Excel format</div>")

    def _iso(self) -> str:
        return self.date.date().toString("yyyy-MM-dd")

    def showEvent(self, ev):
        """Re-query whenever the page becomes visible so entries made on
        other pages show up without a manual refresh."""
        super().showEvent(ev)
        self._refresh()

    def refresh(self, _f: dict | None = None):
        """Called by MainWindow when the global filter changes — we ignore
        the filter and stay on our own date (per-page autonomy)."""
        self._refresh()

    def _refresh(self):
        try:
            data = _xls._cash_sheet_data(self._iso())
        except Exception as e:
            self._summary.setText(
                f"<span style='color:{TOKENS['danger']}'>Cash sheet error: {e}</span>")
            self.table.clearSpans(); self.table.setRowCount(0); return

        receipts_total = sum(amt for _, items in data["receipt_groups"]
                             for _, amt, *_ in items)
        payments_total = sum(amt for _, items in data["payment_sections"]
                             for _, amt in items)

        # --- Build left side rows (list of lists: [slno, party, amt, bank, co]) ---
        left: list[list] = [["", "Opening Balance", data["opening"], "", ""]]
        sl = 0
        for label, items in data["receipt_groups"]:
            gtot = 0.0
            for party, amt, bank, comp in items:
                sl += 1
                left.append([sl, party, amt, bank, comp])
                gtot += amt
            sl += 1
            left.append([sl, label, gtot, "", ""])  # subtotal row
        left.append(["", "Total", receipts_total + data["opening"], "", ""])
        left.append(["", "Total Payments Received", receipts_total, "", ""])
        left.append(["", "Total Payments Released", payments_total, "", ""])
        left.append(["", "Closing Balance",
                     data["opening"] + receipts_total - payments_total, "", ""])

        # --- Build right side rows ---
        # Each entry: [sl, party, amount, kind]
        # kind is "section" | "header" | "data" | "total" | "blank"
        right: list[list] = []
        for section, items in data["payment_sections"]:
            right.append([section, "", "", "section"])
            right.append(["Sl.No.", "Party Name ", "Amount", "header"])
            tot = 0.0
            for i, (party, amt) in enumerate(items, 1):
                right.append([i, party, amt, "data"])
                tot += amt
            right.append(["", "Total", tot, "total"])
            right.append(["", "", "", "blank"])

        n = max(len(left), len(right))
        self.table.clearSpans()
        self.table.setRowCount(n)

        for i in range(n):
            lrow = left[i] if i < len(left) else ["", "", "", "", ""]
            rrow = right[i] if i < len(right) else ["", "", "", ""]

            # Left side: col 0-4
            left_label = str(lrow[1]) if lrow[1] is not None else ""
            is_left_total = left_label.lower().startswith(
                ("total", "closing", "opening"))
            is_subtotal = (isinstance(lrow[0], int) and
                           bool(lrow[3]) is False and bool(lrow[4]) is False and
                           bool(left_label) and not is_left_total)

            for c, val in enumerate(lrow[:5]):
                if c == 2 and isinstance(val, (int, float)):
                    it = QtWidgets.QTableWidgetItem()
                    it.setData(QtCore.Qt.DisplayRole, float(val))
                    it.setText(fmt_amt(val) if val else "")
                    it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                else:
                    it = QtWidgets.QTableWidgetItem("" if val is None else str(val))
                if is_left_total or is_subtotal:
                    f = it.font(); f.setBold(True); it.setFont(f)
                if is_left_total:
                    it.setBackground(QtGui.QColor(TOKENS['bg_subtle']))
                self.table.setItem(i, c, it)

            # Spacer column 5
            self.table.setItem(i, 5, QtWidgets.QTableWidgetItem(""))

            # Right side: col 6-8
            kind = rrow[3] if len(rrow) > 3 else ""
            if kind == "section":
                # Merge H-J for section banner
                it = QtWidgets.QTableWidgetItem(str(rrow[0]))
                f = it.font(); f.setBold(True); f.setPointSize(f.pointSize() + 1); it.setFont(f)
                it.setBackground(QtGui.QColor(TOKENS['primary_soft']))
                it.setTextAlignment(QtCore.Qt.AlignCenter)
                self.table.setItem(i, 6, it)
                self.table.setItem(i, 7, QtWidgets.QTableWidgetItem(""))
                self.table.setItem(i, 8, QtWidgets.QTableWidgetItem(""))
                self.table.setSpan(i, 6, 1, 3)
            else:
                for c, val in enumerate(rrow[:3], start=6):
                    if c == 8 and isinstance(val, (int, float)):
                        it = QtWidgets.QTableWidgetItem()
                        it.setData(QtCore.Qt.DisplayRole, float(val))
                        it.setText(fmt_amt(val) if val else "")
                        it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                    else:
                        it = QtWidgets.QTableWidgetItem(
                            "" if val is None or val == "" else str(val))
                    if kind in ("header", "total"):
                        f = it.font(); f.setBold(True); it.setFont(f)
                    if kind == "header":
                        it.setBackground(QtGui.QColor(TOKENS['bg_subtle']))
                    self.table.setItem(i, c, it)

        self._summary.setText(
            f"<b>Opening:</b> {fmt_amt(data['opening'])} "
            f"&nbsp;·&nbsp; <b style='color:{TOKENS['success']}'>Receipts:</b> "
            f"{fmt_amt(receipts_total)} "
            f"&nbsp;·&nbsp; <b style='color:{TOKENS['danger']}'>Payments:</b> "
            f"{fmt_amt(payments_total)} "
            f"&nbsp;·&nbsp; <b>Closing:</b> "
            f"{fmt_amt(data['opening'] + receipts_total - payments_total)} "
            f"&nbsp;·&nbsp; <span style='color:{TOKENS['text_muted']}'>"
            f"as on {iso_to_display(self._iso())}</span>")

    def _export(self):
        iso = self._iso()
        default = f"Cash Sheet as on {iso_to_display(iso)}.xlsx".replace("/", "-")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save Cash Sheet as Excel", default, "Excel (*.xlsx)")
        if not path:
            return
        try:
            _xls.export_cash_sheet_xlsx(path, iso)
            QtWidgets.QMessageBox.information(self, "Saved", path)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Export failed", str(e))
