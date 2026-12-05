"""Sundry Debtors — pending bills with aging buckets, status badges and
an aging summary strip across the top."""
from __future__ import annotations
from datetime import date
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from ..exports.excel_export import export_debtors_xlsx
from ..exports.pdf_export import export_debtors_pdf
from .common import fmt_amt, iso_to_display, overdue_days
from .theme import TOKENS, soft


_AGING_BUCKETS = [
    ("Current",   0,  0,  TOKENS["success"]),
    ("1–30",      1,  30, TOKENS["info"]),
    ("31–60",    31,  60, TOKENS["warning"]),
    ("61–90",    61,  90, TOKENS["warning"]),
    (">90 days", 91,  100000, TOKENS["danger"]),
]


class StatBadge(QtWidgets.QFrame):
    """Small coloured pill showing an aging bucket count + total."""
    def __init__(self, label: str, color: str):
        super().__init__()
        self.setStyleSheet(
            f"QFrame {{ background: {TOKENS['bg_elev']}; "
            f"  border: 1px solid {TOKENS['border']}; border-radius: 10px; }}"
            f"QLabel#bL {{ color: {TOKENS['text_muted']}; font-size: 8.5pt; text-transform: uppercase; letter-spacing: 0.5px; font-weight: 600; }}"
            f"QLabel#bV {{ color: {color}; font-size: 16pt; font-weight: 700; }}"
            f"QLabel#bN {{ color: {TOKENS['text_muted']}; font-size: 8.5pt; }}"
        )
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(14, 10, 14, 10); v.setSpacing(2)
        self.lab = QtWidgets.QLabel(label); self.lab.setObjectName("bL")
        self.val = QtWidgets.QLabel("—");   self.val.setObjectName("bV")
        self.num = QtWidgets.QLabel("");    self.num.setObjectName("bN")
        v.addWidget(self.lab); v.addWidget(self.val); v.addWidget(self.num)

    def set(self, total, count):
        self.val.setText(fmt_amt(total))
        self.num.setText(f"{count} bill{'s' if count != 1 else ''}")


class DebtorsPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        root = QtWidgets.QVBoxLayout(self); root.setContentsMargins(22, 18, 22, 22); root.setSpacing(14)

        root.addWidget(QtWidgets.QLabel(
            f"<div style='font-size:20pt;font-weight:700;color:{TOKENS['text']}'>Sundry Debtors</div>"
            f"<div style='color:{TOKENS['text_muted']}'>Pending bills with aging analysis</div>"))

        # Aging strip
        strip = QtWidgets.QHBoxLayout(); strip.setSpacing(12)
        self.badges = [StatBadge(b[0], b[3]) for b in _AGING_BUCKETS]
        for b in self.badges: strip.addWidget(b, 1)
        root.addLayout(strip)

        # Filters
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("As on"))
        self.d_as_on = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
        self.d_as_on.setCalendarPopup(True); self.d_as_on.setDisplayFormat("dd-MMM-yy")
        top.addWidget(self.d_as_on)
        top.addWidget(QtWidgets.QLabel("  Min overdue (days)"))
        self.min_over = QtWidgets.QSpinBox(); self.min_over.setRange(0, 9999); self.min_over.setValue(0); self.min_over.setMaximumWidth(90)
        top.addWidget(self.min_over)
        top.addWidget(QtWidgets.QLabel("  Balance"))
        self.cb_type = QtWidgets.QComboBox(); self.cb_type.addItems(["All", "Dr only", "Cr only"])
        top.addWidget(self.cb_type)
        top.addWidget(QtWidgets.QLabel("  Search"))
        self.q = QtWidgets.QLineEdit(); self.q.setPlaceholderText("Party name…"); self.q.setMinimumWidth(220); self.q.setClearButtonEnabled(True)
        top.addWidget(self.q)
        btn = QtWidgets.QPushButton("Refresh"); btn.setProperty("primary", True); btn.clicked.connect(self._reload); top.addWidget(btn)
        bx = QtWidgets.QPushButton("Excel"); bx.clicked.connect(self._export_x); top.addWidget(bx)
        bp = QtWidgets.QPushButton("PDF");   bp.clicked.connect(self._export_p); top.addWidget(bp)
        top.addStretch(1)
        root.addLayout(top)
        self.q.returnPressed.connect(self._reload)

        self.tbl = QtWidgets.QTableWidget(0, 8)
        self.tbl.setHorizontalHeaderLabels(["Date","Ref No.","Party","Opening","Pending","Due on","Overdue","Status"])
        self.tbl.horizontalHeader().setStretchLastSection(True)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setShowGrid(False)
        self.tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tbl.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        root.addWidget(self.tbl, 1)

        self.footer = QtWidgets.QLabel("")
        self.footer.setStyleSheet(f"color: {TOKENS['text']}; font-weight:600; padding: 6px;")
        root.addWidget(self.footer)

        self._filter_cid = None
        QtCore.QTimer.singleShot(0, self._reload)

    def _badge_for(self, od: int, dc: str) -> tuple[str, str]:
        """Returns (text, hex color) for a bill's status badge."""
        if dc == "Cr":
            return ("Advance", TOKENS["info"])
        for name, lo, hi, color in _AGING_BUCKETS:
            if lo <= od <= hi:
                return (name if od == 0 else f"{od} days", color)
        return ("—", TOKENS["text_muted"])

    def _reload(self):
        db = database.current()
        as_on = self.d_as_on.date().toString("yyyy-MM-dd")
        min_over = self.min_over.value()
        type_sel = self.cb_type.currentIndex()
        q = self.q.text().strip().lower()

        where = ["b.status <> 'SETTLED'"]
        params: list = []
        if type_sel == 1: where.append("b.dr_cr = 'Dr'")
        elif type_sel == 2: where.append("b.dr_cr = 'Cr'")
        if self._filter_cid is not None:
            where.append("b.company_id = ?"); params.append(self._filter_cid)
        rows = db.fetchall(
            "SELECT p.party_name, p.address, b.bill_date, b.ref_no, b.opening_amount, "
            "       b.pending_amount, b.dr_cr, b.due_date "
            "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
            "WHERE " + " AND ".join(where) +
            " ORDER BY p.party_name, b.bill_date", tuple(params))

        # Aging totals
        bucket_tot = [0.0] * len(_AGING_BUCKETS)
        bucket_cnt = [0] * len(_AGING_BUCKETS)

        self.tbl.setRowCount(0)
        last_party = None
        pty_odr = pty_ocr = pty_pdr = pty_pcr = 0.0
        g_odr = g_ocr = g_pdr = g_pcr = 0.0
        shown_rows = []

        # Filter by query first (keep party grouping)
        if q:
            rows = [r for r in rows if q in r["party_name"].lower()]

        def flush_subtotal():
            nonlocal pty_odr, pty_ocr, pty_pdr, pty_pcr
            if last_party is None: return
            i = self.tbl.rowCount(); self.tbl.insertRow(i)
            it = QtWidgets.QTableWidgetItem(f"Subtotal: {last_party}")
            it.setBackground(QtGui.QColor(TOKENS["bg_subtle"]))
            it.setFont(QtGui.QFont(TOKENS["font_family"].split(",")[0].strip(), 9, QtGui.QFont.Bold))
            self.tbl.setItem(i, 2, it)
            op = pty_odr - pty_ocr; pn = pty_pdr - pty_pcr
            op_cell = QtWidgets.QTableWidgetItem(f"{fmt_amt(abs(op))} {'Dr' if op>=0 else 'Cr'}")
            pn_cell = QtWidgets.QTableWidgetItem(f"{fmt_amt(abs(pn))} {'Dr' if pn>=0 else 'Cr'}")
            for c in (op_cell, pn_cell):
                c.setBackground(QtGui.QColor(TOKENS["bg_subtle"]))
                c.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.tbl.setItem(i, 3, op_cell); self.tbl.setItem(i, 4, pn_cell)
            pty_odr = pty_ocr = pty_pdr = pty_pcr = 0.0

        for r in rows:
            od = overdue_days(r["due_date"], as_on) if r["dr_cr"] == "Dr" else 0
            if od < min_over and min_over > 0:
                continue
            if last_party and r["party_name"] != last_party:
                flush_subtotal()
            if r["party_name"] != last_party:
                # party header row
                i = self.tbl.rowCount(); self.tbl.insertRow(i)
                nm = QtWidgets.QTableWidgetItem(f"  {r['party_name']}")
                nm.setFont(QtGui.QFont(TOKENS["font_family"].split(",")[0].strip(), 10, QtGui.QFont.Bold))
                nm.setForeground(QtGui.QBrush(QtGui.QColor(TOKENS["primary"])))
                self.tbl.setItem(i, 2, nm)
                last_party = r["party_name"]

            i = self.tbl.rowCount(); self.tbl.insertRow(i)
            self.tbl.setItem(i, 0, QtWidgets.QTableWidgetItem(iso_to_display(r["bill_date"])))
            self.tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(r["ref_no"] or ""))
            self.tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(""))

            op_it = QtWidgets.QTableWidgetItem(f"{fmt_amt(r['opening_amount'])} {r['dr_cr']}")
            pn_it = QtWidgets.QTableWidgetItem(f"{fmt_amt(r['pending_amount'])} {r['dr_cr']}")
            for c in (op_it, pn_it):
                c.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.tbl.setItem(i, 3, op_it); self.tbl.setItem(i, 4, pn_it)
            self.tbl.setItem(i, 5, QtWidgets.QTableWidgetItem(iso_to_display(r["due_date"])))

            od_it = QtWidgets.QTableWidgetItem(str(od) if od > 0 else "—")
            od_it.setTextAlignment(QtCore.Qt.AlignCenter)
            self.tbl.setItem(i, 6, od_it)

            txt, color = self._badge_for(od, r["dr_cr"])
            lbl = QtWidgets.QLabel(f"  {txt}  ")
            lbl.setStyleSheet(
                f"QLabel {{ color: {color}; background: {soft(color, 0.16)}; "
                f"  border-radius: 10px; padding: 3px 10px; font-weight: 600; font-size: 8.5pt; }}")
            lbl.setAlignment(QtCore.Qt.AlignCenter)
            holder = QtWidgets.QWidget(); hl = QtWidgets.QHBoxLayout(holder); hl.setContentsMargins(6,2,6,2); hl.addWidget(lbl); hl.addStretch(1)
            self.tbl.setCellWidget(i, 7, holder)

            # buckets
            if r["dr_cr"] == "Dr":
                for k, (_, lo, hi, _) in enumerate(_AGING_BUCKETS):
                    if lo <= od <= hi:
                        bucket_tot[k] += r["pending_amount"]
                        bucket_cnt[k] += 1
                        break

            if r["dr_cr"] == "Dr":
                pty_odr += r["opening_amount"]; pty_pdr += r["pending_amount"]
                g_odr += r["opening_amount"];   g_pdr += r["pending_amount"]
            else:
                pty_ocr += r["opening_amount"]; pty_pcr += r["pending_amount"]
                g_ocr += r["opening_amount"];   g_pcr += r["pending_amount"]
        flush_subtotal()

        for i, badge in enumerate(self.badges):
            badge.set(bucket_tot[i], bucket_cnt[i])

        op = g_odr - g_ocr; pn = g_pdr - g_pcr
        self.footer.setText(
            f"Grand Total — Opening: <b>{fmt_amt(abs(op))} {'Dr' if op>=0 else 'Cr'}</b>   ·   "
            f"Pending: <b>{fmt_amt(abs(pn))} {'Dr' if pn>=0 else 'Cr'}</b>")
        self.footer.setTextFormat(QtCore.Qt.RichText)

        self.tbl.resizeRowsToContents()

    def _export_x(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save as Excel", "debtors.xlsx", "Excel (*.xlsx)")
        if not path: return
        export_debtors_xlsx(path, self.d_as_on.date().toString("yyyy-MM-dd"))
        if hasattr(self.main, "toasts"):
            self.main.toasts.show("Excel exported", "success")

    def _export_p(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save as PDF", "debtors.pdf", "PDF (*.pdf)")
        if not path: return
        export_debtors_pdf(path, self.d_as_on.date().toString("yyyy-MM-dd"))
        if hasattr(self.main, "toasts"):
            self.main.toasts.show("PDF exported", "success")

    def refresh(self, f: dict):
        self.d_as_on.setDate(QtCore.QDate.fromString(f["to_date"], "yyyy-MM-dd"))
        self._filter_cid = f.get("company_id")
        self._reload()
