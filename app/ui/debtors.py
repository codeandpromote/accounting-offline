"""Sundry Debtors / Creditors — pending bills with aging buckets, status
badges and a top strip of aging summary tiles.

Table layout is tabular and scannable: no "party header" filler rows,
party name on every bill line, subtotal rows at each party boundary.
Debit and Credit columns are distinct; the amount sits in exactly one
side column so the semantics match the exported file."""
from __future__ import annotations
from PySide6 import QtCore, QtGui, QtWidgets

from .. import database
from ..exports.excel_export import export_pending_bills_xlsx
from ..exports.pdf_export import export_pending_bills_pdf
from .common import fmt_amt, iso_to_display, overdue_days
from .theme import TOKENS, soft, BUS as THEME_BUS


_AGING_BUCKETS = [
    ("Current",   0,  0,  TOKENS["success"]),
    ("1–30",      1,  30, TOKENS["info"]),
    ("31–60",    31,  60, TOKENS["warning"]),
    ("61–90",    61,  90, TOKENS["warning"]),
    (">90 days", 91,  100000, TOKENS["danger"]),
]


class StatBadge(QtWidgets.QFrame):
    """Coloured pill showing an aging bucket count + total."""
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
        self._view = "debtors"   # "debtors" | "creditors" | "both"
        self._filter_cid = None

        root = QtWidgets.QVBoxLayout(self); root.setContentsMargins(22, 18, 22, 22); root.setSpacing(14)

        self.header_lbl = QtWidgets.QLabel()
        self.header_lbl.setTextFormat(QtCore.Qt.RichText)
        root.addWidget(self.header_lbl)

        # View switch
        switch_row = QtWidgets.QHBoxLayout(); switch_row.setSpacing(8)
        self.btn_grp = QtWidgets.QButtonGroup(self); self.btn_grp.setExclusive(True)
        for code, label in [("debtors", "Debtors (Dr)"),
                            ("creditors", "Creditors (Cr)"),
                            ("both", "Both")]:
            b = QtWidgets.QPushButton(label); b.setCheckable(True)
            b.setMinimumHeight(30); b.setProperty("view_code", code)
            b.setStyleSheet(
                f"QPushButton {{ background: {TOKENS['bg_elev']}; color: {TOKENS['text_muted']}; "
                f"  border: 1px solid {TOKENS['border']}; border-radius: 6px; padding: 4px 14px; font-weight: 600; }}"
                f"QPushButton:checked {{ background: {soft(TOKENS['primary'], 0.14)}; "
                f"  color: {TOKENS['primary']}; border-color: {TOKENS['primary']}; }}")
            b.toggled.connect(lambda checked, c=code: checked and self._set_view(c))
            self.btn_grp.addButton(b); switch_row.addWidget(b)
        switch_row.addStretch(1)
        root.addLayout(switch_row)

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
        top.addWidget(QtWidgets.QLabel("  Search"))
        self.q = QtWidgets.QLineEdit(); self.q.setPlaceholderText("Party name…")
        self.q.setMinimumWidth(220); self.q.setClearButtonEnabled(True)
        top.addWidget(self.q)
        btn = QtWidgets.QPushButton("Refresh"); btn.setProperty("primary", True); btn.clicked.connect(self._reload); top.addWidget(btn)
        bx = QtWidgets.QPushButton("Excel"); bx.clicked.connect(self._export_x); top.addWidget(bx)
        bp = QtWidgets.QPushButton("PDF");   bp.clicked.connect(self._export_p); top.addWidget(bp)
        top.addStretch(1)
        root.addLayout(top)
        self.q.returnPressed.connect(self._reload)

        self.tbl = QtWidgets.QTableWidget(0, 8)
        self.tbl.setHorizontalHeaderLabels(
            ["Date","Ref No.","Party","Debit","Credit","Due On","Overdue","Status"])
        hh = self.tbl.horizontalHeader()
        hh.setMinimumSectionSize(80)
        hh.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(4, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(5, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(6, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(7, QtWidgets.QHeaderView.ResizeToContents)
        self.tbl.setColumnWidth(2, 260)
        self.tbl.setColumnWidth(3, 140)
        self.tbl.setColumnWidth(4, 140)
        self.tbl.verticalHeader().setDefaultSectionSize(30)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.setShowGrid(True)
        self.tbl.setWordWrap(False)
        self.tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tbl.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tbl.setTextElideMode(QtCore.Qt.ElideRight)
        root.addWidget(self.tbl, 1)

        self.footer = QtWidgets.QLabel("")
        self.footer.setStyleSheet(f"color: {TOKENS['text']}; font-weight:600; padding: 6px;")
        self.footer.setTextFormat(QtCore.Qt.RichText)
        root.addWidget(self.footer)

        # Default to Debtors
        for b in self.btn_grp.buttons():
            if b.property("view_code") == "debtors":
                b.setChecked(True); break

        self._update_header()
        QtCore.QTimer.singleShot(0, self._reload)
        # Re-run the reload on theme switch so subtotal rows re-paint with
        # the new bg_subtle / text colors instead of staying the old theme's
        # hardcoded hex values.
        THEME_BUS.changed.connect(self._reload)

    # --------------- view switching ---------------
    def _set_view(self, view: str):
        if view == self._view:
            return
        self._view = view
        self._update_header()
        self._reload()

    def _update_header(self):
        title = {"debtors": "Sundry Debtors",
                 "creditors": "Sundry Creditors",
                 "both": "Debtors + Creditors"}[self._view]
        sub   = {"debtors":   "Pending receivables with aging analysis",
                 "creditors": "Pending payables with aging analysis",
                 "both":      "All pending bills with aging analysis"}[self._view]
        self.header_lbl.setText(
            f"<div style='font-size:20pt;font-weight:700;color:{TOKENS['text']}'>{title}</div>"
            f"<div style='color:{TOKENS['text_muted']}'>{sub}</div>")

    # --------------- helpers ---------------
    def _badge_for(self, od: int, dc: str) -> tuple[str, str]:
        if dc == "Cr" and self._view != "creditors":
            return ("Advance", TOKENS["info"])
        for name, lo, hi, color in _AGING_BUCKETS:
            if lo <= od <= hi:
                return (name if od == 0 else f"{od} days", color)
        return ("—", TOKENS["text_muted"])

    def _subtotal_item(self, text: str) -> QtWidgets.QTableWidgetItem:
        it = QtWidgets.QTableWidgetItem(text)
        # Read tokens fresh so subtotal rows re-paint correctly in both themes.
        it.setBackground(QtGui.QColor(TOKENS["bg_subtle"]))
        it.setForeground(QtGui.QColor(TOKENS["text"]))
        it.setFont(QtGui.QFont(TOKENS["font_family"].split(",")[0].strip(), 9, QtGui.QFont.Bold))
        return it

    def _amt_item(self, amount: float, align_right: bool = True, subtotal: bool = False) -> QtWidgets.QTableWidgetItem:
        it = QtWidgets.QTableWidgetItem()
        # Store numeric so the column sorts correctly if sorting is enabled.
        it.setData(QtCore.Qt.DisplayRole, float(amount))
        it.setText(fmt_amt(amount) if amount else "")
        if align_right:
            it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        if subtotal:
            it.setBackground(QtGui.QColor(TOKENS["bg_subtle"]))
            it.setForeground(QtGui.QColor(TOKENS["text"]))
            it.setFont(QtGui.QFont(TOKENS["font_family"].split(",")[0].strip(), 9, QtGui.QFont.Bold))
        return it

    # --------------- main reload ---------------
    def _reload(self):
        db = database.current()
        as_on = self.d_as_on.date().toString("yyyy-MM-dd")
        min_over = self.min_over.value()
        q = self.q.text().strip().lower()

        where = ["b.status <> 'SETTLED'"]
        params: list = []
        if self._view == "debtors":   where.append("b.dr_cr = 'Dr'")
        elif self._view == "creditors": where.append("b.dr_cr = 'Cr'")
        if self._filter_cid is not None:
            where.append("b.company_id = ?"); params.append(self._filter_cid)
        rows = db.fetchall(
            "SELECT p.party_name, b.bill_date, b.ref_no, b.opening_amount, "
            "       b.pending_amount, b.dr_cr, b.due_date "
            "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
            "WHERE " + " AND ".join(where) +
            " ORDER BY p.party_name, b.bill_date", tuple(params))

        if q:
            rows = [r for r in rows if q in r["party_name"].lower()]

        # Aging totals for the top strip (Dr-side only, which is what aging
        # analysis traditionally means; for creditors it mirrors the payables
        # side).
        bucket_tot = [0.0] * len(_AGING_BUCKETS)
        bucket_cnt = [0] * len(_AGING_BUCKETS)

        self.tbl.setRowCount(0)
        last_party = None
        pty_dr_op = pty_cr_op = pty_dr_pn = pty_cr_pn = 0.0
        g_dr_op = g_cr_op = g_dr_pn = g_cr_pn = 0.0
        count_rows = 0

        def flush_subtotal():
            nonlocal pty_dr_op, pty_cr_op, pty_dr_pn, pty_cr_pn
            if last_party is None: return
            i = self.tbl.rowCount(); self.tbl.insertRow(i)
            # Fill every cell so the subtotal row reads as a clear band.
            self.tbl.setItem(i, 0, self._subtotal_item(""))
            self.tbl.setItem(i, 1, self._subtotal_item(""))
            self.tbl.setItem(i, 2, self._subtotal_item("Subtotal"))
            # Debit column = pending Dr; Credit column = pending Cr
            self.tbl.setItem(i, 3, self._amt_item(pty_dr_pn, subtotal=True))
            self.tbl.setItem(i, 4, self._amt_item(pty_cr_pn, subtotal=True))
            self.tbl.setItem(i, 5, self._subtotal_item(""))
            self.tbl.setItem(i, 6, self._subtotal_item(""))
            self.tbl.setItem(i, 7, self._subtotal_item(""))
            pty_dr_op = pty_cr_op = pty_dr_pn = pty_cr_pn = 0.0

        for r in rows:
            od = overdue_days(r["due_date"], as_on) if r["dr_cr"] == "Dr" else 0
            if min_over > 0 and od < min_over:
                continue
            if last_party and r["party_name"] != last_party:
                flush_subtotal()
            last_party = r["party_name"]

            i = self.tbl.rowCount(); self.tbl.insertRow(i)
            self.tbl.setItem(i, 0, QtWidgets.QTableWidgetItem(iso_to_display(r["bill_date"])))
            self.tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(r["ref_no"] or ""))
            self.tbl.setItem(i, 2, QtWidgets.QTableWidgetItem(r["party_name"]))
            debit = r["pending_amount"] if r["dr_cr"] == "Dr" else 0.0
            credit = r["pending_amount"] if r["dr_cr"] == "Cr" else 0.0
            self.tbl.setItem(i, 3, self._amt_item(debit))
            self.tbl.setItem(i, 4, self._amt_item(credit))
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
            holder = QtWidgets.QWidget()
            hl = QtWidgets.QHBoxLayout(holder); hl.setContentsMargins(6,2,6,2); hl.addWidget(lbl); hl.addStretch(1)
            self.tbl.setCellWidget(i, 7, holder)

            # Buckets: debtor aging uses Dr side; creditor aging uses Cr side.
            bucket_target = (r["dr_cr"] == "Dr" and self._view != "creditors") or \
                            (r["dr_cr"] == "Cr" and self._view == "creditors")
            if bucket_target:
                for k, (_, lo, hi, _) in enumerate(_AGING_BUCKETS):
                    if lo <= od <= hi:
                        bucket_tot[k] += r["pending_amount"]
                        bucket_cnt[k] += 1
                        break

            if r["dr_cr"] == "Dr":
                pty_dr_op += r["opening_amount"]; pty_dr_pn += r["pending_amount"]
                g_dr_op += r["opening_amount"];   g_dr_pn += r["pending_amount"]
            else:
                pty_cr_op += r["opening_amount"]; pty_cr_pn += r["pending_amount"]
                g_cr_op += r["opening_amount"];   g_cr_pn += r["pending_amount"]
            count_rows += 1
        flush_subtotal()

        for i, badge in enumerate(self.badges):
            badge.set(bucket_tot[i], bucket_cnt[i])

        # Footer: show totals on the side(s) this view cares about.
        if self._view == "debtors":
            self.footer.setText(
                f"<b>{count_rows}</b> bill(s)   ·   "
                f"Total Pending Debit: <b>{fmt_amt(g_dr_pn)}</b>")
        elif self._view == "creditors":
            self.footer.setText(
                f"<b>{count_rows}</b> bill(s)   ·   "
                f"Total Pending Credit: <b>{fmt_amt(g_cr_pn)}</b>")
        else:
            self.footer.setText(
                f"<b>{count_rows}</b> bill(s)   ·   "
                f"Debit Pending: <b>{fmt_amt(g_dr_pn)}</b>   ·   "
                f"Credit Pending: <b>{fmt_amt(g_cr_pn)}</b>   ·   "
                f"Net: <b>{fmt_amt(g_dr_pn - g_cr_pn)} {'Dr' if g_dr_pn>=g_cr_pn else 'Cr'}</b>")

    # --------------- exports ---------------
    def _export_x(self):
        suggested = {"debtors": "debtors.xlsx",
                     "creditors": "creditors.xlsx",
                     "both": "pending_bills.xlsx"}[self._view]
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save as Excel", suggested, "Excel (*.xlsx)")
        if not path: return
        export_pending_bills_xlsx(path, self.d_as_on.date().toString("yyyy-MM-dd"), view=self._view)
        if hasattr(self.main, "toasts"):
            self.main.toasts.show("Excel exported", "success")

    def _export_p(self):
        suggested = {"debtors": "debtors.pdf",
                     "creditors": "creditors.pdf",
                     "both": "pending_bills.pdf"}[self._view]
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save as PDF", suggested, "PDF (*.pdf)")
        if not path: return
        export_pending_bills_pdf(path, self.d_as_on.date().toString("yyyy-MM-dd"), view=self._view)
        if hasattr(self.main, "toasts"):
            self.main.toasts.show("PDF exported", "success")

    def refresh(self, f: dict):
        g = (f or {}).get("search") or ""
        if g and not self.q.text().strip():
            self.q.setText(g)
        if "to_date" in f:
            self.d_as_on.setDate(QtCore.QDate.fromString(f["to_date"], "yyyy-MM-dd"))
        self._filter_cid = f.get("company_id")
        self._reload()
