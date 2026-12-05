"""Dashboard — matches the Gemini CashFlow & Party Ledger reference:
 - Coloured quick-action pills (Money In / Out / Sale / Purchase / Add Party)
 - Period preset with explicit date-range strip + Export CSV
 - 4 KPI cards in Gemini style: Money In (green) / Money Out (red) /
   Closing Cash (blue) / Sales vs Purchases (mixed)
 - Daily Money In vs Out — grouped bar chart as the primary visual
 - Advanced row below: receivables aging donut, top debtors, company split"""
from __future__ import annotations
from datetime import date, datetime, timedelta
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCharts import (QChart, QChartView, QLineSeries,
                              QBarCategoryAxis, QValueAxis, QDateTimeAxis,
                              QPieSeries, QBarSeries, QBarSet, QHorizontalBarSeries)

from .. import database
from .common import fmt_amt, iso_to_display, overdue_days
from .theme import TOKENS, CHART_PALETTE, soft, BUS as THEME_BUS
from .new_entry_dialog import NewEntryDialog
from ..exports import excel_export as _xls


# ---------- Cash Sheet block (mirrors the reference XLSX exactly) ----------
class CashSheetBlock(QtWidgets.QFrame):
    """At-a-glance Cash Sheet: receipts grouped by (Bank, Company) on the
    left and payments grouped by sub-section on the right, with an Export
    button that writes the identical XLSX via export_cash_sheet_xlsx()."""

    def __init__(self):
        super().__init__()
        self.setProperty("card", True)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(10)

        head = QtWidgets.QHBoxLayout()
        self._title_lbl = QtWidgets.QLabel("CASH SHEET")
        f = self._title_lbl.font(); f.setPointSize(13); f.setBold(True); self._title_lbl.setFont(f)
        head.addWidget(self._title_lbl)
        head.addSpacing(16)
        head.addWidget(QtWidgets.QLabel("Date:"))
        self.date = QtWidgets.QDateEdit(QtCore.QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("dd-MMM-yy")
        self.date.dateChanged.connect(self._refresh)
        head.addWidget(self.date)
        head.addStretch(1)
        self.b_today = QtWidgets.QPushButton("Today")
        self.b_today.clicked.connect(lambda: self.date.setDate(QtCore.QDate.currentDate()))
        head.addWidget(self.b_today)
        self.b_export = QtWidgets.QPushButton("Export as Excel")
        self.b_export.setProperty("primary", True)
        self.b_export.clicked.connect(self._export)
        head.addWidget(self.b_export)
        v.addLayout(head)

        self._summary = QtWidgets.QLabel("")
        self._summary.setTextFormat(QtCore.Qt.RichText)
        v.addWidget(self._summary)

        self.table = QtWidgets.QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            ["Sl.No.", "Party Name", "Amount", "Bank", "Company",
             "", "Sl.No.", "Party Name", "Amount"])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(360)
        hh = self.table.horizontalHeader()
        for i in range(9):
            hh.setSectionResizeMode(i, QtWidgets.QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        hh.setSectionResizeMode(7, QtWidgets.QHeaderView.Stretch)
        v.addWidget(self.table, 1)

        self._apply_theme(); THEME_BUS.changed.connect(self._apply_theme)
        self._refresh()

    def _apply_theme(self):
        self.setStyleSheet(
            f"QFrame {{ background: {TOKENS['bg_elev']}; "
            f"  border: 1px solid {TOKENS['border']}; border-radius: 14px; }}")

    def _iso(self) -> str:
        return self.date.date().toString("yyyy-MM-dd")

    def _refresh(self):
        try:
            data = _xls._cash_sheet_data(self._iso())
        except Exception as e:
            self._summary.setText(f"<span style='color:{TOKENS['danger']}'>Cash sheet error: {e}</span>")
            self.table.setRowCount(0); return

        left = [["", "Opening Balance", data["opening"], "", ""]]
        sl = 0; receipts_total = 0.0
        for label, items in data["receipt_groups"]:
            gtot = 0.0
            for party, amt, bank, comp in items:
                sl += 1
                left.append([sl, party, amt, bank, comp])
                gtot += amt
            sl += 1
            left.append([sl, f"Subtotal: {label}", gtot, "", ""])
            receipts_total += gtot
        payments_total = sum(amt for _, items in data["payment_sections"] for _, amt in items)
        left.append(["", "Total Receipts", receipts_total, "", ""])
        left.append(["", "Total Payments", payments_total, "", ""])
        left.append(["", "Closing Balance",
                     data["opening"] + receipts_total - payments_total, "", ""])

        right = []
        for section, items in data["payment_sections"]:
            right.append([section, "", "", "section"])
            tot = 0.0
            for i, (party, amt) in enumerate(items, 1):
                right.append([i, party, amt, ""])
                tot += amt
            right.append(["", "Total", tot, "total"])
            right.append(["", "", "", "spacer"])

        n = max(len(left), len(right))
        self.table.setRowCount(n)
        money_cols = (2, 8)
        for i in range(n):
            lrow = left[i] if i < len(left) else ["", "", "", "", ""]
            rrow = right[i] if i < len(right) else ["", "", "", ""]
            flags = {"left_total": any(isinstance(lrow[1], str) and lrow[1].lower().startswith(
                        ("subtotal", "total", "closing", "opening")) for _ in [0]),
                     "right_section": rrow[3] == "section",
                     "right_total":   rrow[3] == "total"}
            cells = list(lrow[:5]) + [""] + list(rrow[:3])
            for c, val in enumerate(cells):
                if c in money_cols and isinstance(val, (int, float)):
                    it = QtWidgets.QTableWidgetItem()
                    it.setData(QtCore.Qt.DisplayRole, float(val))
                    it.setText(fmt_amt(val) if val else "")
                    it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                else:
                    it = QtWidgets.QTableWidgetItem("" if val is None else str(val))
                bold = (c < 5 and flags["left_total"]) or (c >= 6 and (flags["right_section"] or flags["right_total"]))
                if bold:
                    f = it.font(); f.setBold(True); it.setFont(f)
                if flags["right_section"] and c == 6:
                    it = QtWidgets.QTableWidgetItem(str(cells[6]))
                    ft = it.font(); ft.setBold(True); it.setFont(ft)
                    it.setBackground(QtGui.QColor(TOKENS['bg_subtle']))
                self.table.setItem(i, c, it)
            if flags["right_section"]:
                self.table.setSpan(i, 6, 1, 3)

        self._summary.setText(
            f"<b>Opening:</b> {fmt_amt(data['opening'])}  &nbsp;·&nbsp;  "
            f"<b style='color:{TOKENS['success']}'>Receipts:</b> {fmt_amt(receipts_total)}  &nbsp;·&nbsp;  "
            f"<b style='color:{TOKENS['danger']}'>Payments:</b> {fmt_amt(payments_total)}  &nbsp;·&nbsp;  "
            f"<b>Closing:</b> {fmt_amt(data['opening'] + receipts_total - payments_total)}")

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

    def set_date(self, qdate: QtCore.QDate):
        self.date.setDate(qdate)



# ---------- KPI card (Gemini-style: title, big coloured amount, subtitle) ----------
class KpiCard(QtWidgets.QFrame):
    def __init__(self, title: str, subtitle: str, color: str):
        super().__init__()
        self.setProperty("card", True)
        self.setMinimumHeight(110)
        self._color = color
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(3)
        self.title = QtWidgets.QLabel(title); self.title.setObjectName("kTitle")
        self.value = QtWidgets.QLabel("—");   self.value.setObjectName("kValue")
        self.sub   = QtWidgets.QLabel(subtitle); self.sub.setObjectName("kSub")
        v.addWidget(self.title); v.addWidget(self.value); v.addWidget(self.sub)
        self._apply_theme()
        THEME_BUS.changed.connect(self._apply_theme)

    def _apply_theme(self):
        self.setStyleSheet(
            f"QFrame {{ background: {TOKENS['bg_elev']}; "
            f"  border: 1px solid {TOKENS['border']}; border-radius: 14px; }}"
            f"QLabel#kTitle {{ color: {TOKENS['text_muted']}; font-size: 10pt; font-weight: 600; "
            f"                 background: transparent; }}"
            f"QLabel#kValue {{ color: {self._color}; font-size: 22pt; font-weight: 700; "
            f"                 background: transparent; }}"
            f"QLabel#kSub   {{ color: {TOKENS['text_muted']}; font-size: 9pt; "
            f"                 background: transparent; }}"
        )

    def set(self, value_html: str, subtitle: str | None = None):
        self.value.setTextFormat(QtCore.Qt.RichText)
        self.value.setText(value_html)
        if subtitle is not None:
            self.sub.setText(subtitle)


# ---------- Chart card ----------
class ChartCard(QtWidgets.QFrame):
    def __init__(self, title: str, subtitle: str = ""):
        super().__init__()
        self.setProperty("card", True)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(6)
        head = QtWidgets.QVBoxLayout(); head.setSpacing(0)
        self.title = QtWidgets.QLabel(title); self.title.setObjectName("cT")
        self.subtitle = QtWidgets.QLabel(subtitle); self.subtitle.setObjectName("cS")
        head.addWidget(self.title); head.addWidget(self.subtitle)
        v.addLayout(head)
        self.view = QChartView()
        self.view.setRenderHint(QtGui.QPainter.Antialiasing)
        self.view.setMinimumHeight(260)
        v.addWidget(self.view, 1)
        self._apply_theme()
        THEME_BUS.changed.connect(self._apply_theme)

    def _apply_theme(self):
        self.setStyleSheet(
            f"QFrame {{ background: {TOKENS['bg_elev']}; "
            f"  border: 1px solid {TOKENS['border']}; border-radius: 14px; }}"
            f"QLabel#cT {{ color: {TOKENS['text']}; font-size: 12pt; font-weight: 700; "
            f"             background: transparent; }}"
            f"QLabel#cS {{ color: {TOKENS['text_muted']}; font-size: 9pt; "
            f"             background: transparent; }}"
        )


def _pill(label: str, color_key: str, filled: bool = True) -> QtWidgets.QPushButton:
    """Return a theme-reactive pill button. `color_key` is a TOKENS key so
    the accent colour re-reads on theme switch."""
    b = QtWidgets.QPushButton(label); b.setMinimumHeight(40)
    def apply():
        color = TOKENS.get(color_key, color_key)
        if filled:
            b.setStyleSheet(
                f"QPushButton {{ background: {color}; color: #ffffff; border: 1px solid {color}; "
                f"  border-radius: 10px; padding: 8px 16px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {soft(color, 0.85)}; }}"
            )
        else:
            b.setStyleSheet(
                f"QPushButton {{ background: {TOKENS['bg_elev']}; color: {color}; "
                f"  border: 1px solid {color}; border-radius: 10px; padding: 8px 16px; font-weight: 600; }}"
                f"QPushButton:hover {{ background: {soft(color, 0.1)}; }}"
            )
    apply()
    THEME_BUS.changed.connect(apply)
    return b


# ---------- Dashboard page ----------
class DashboardPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main

        scroll = QtWidgets.QScrollArea(self); scroll.setWidgetResizable(True); scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        host = QtWidgets.QWidget(); scroll.setWidget(host)
        root = QtWidgets.QVBoxLayout(host); root.setContentsMargins(22, 18, 22, 22); root.setSpacing(16)
        page_layout = QtWidgets.QVBoxLayout(self); page_layout.setContentsMargins(0,0,0,0); page_layout.addWidget(scroll)

        # Page title (re-styles on theme change)
        self._title_lbl = QtWidgets.QLabel()
        def _apply_title():
            self._title_lbl.setText(
                f"<div style='font-size:20pt;font-weight:700;color:{TOKENS['text']}'>At a Glance — Today</div>"
                f"<div style='color:{TOKENS['text_muted']};margin-top:2px'>"
                "Real-time money in · money out · party-wise receivables across all companies</div>")
        _apply_title()
        THEME_BUS.changed.connect(_apply_title)
        root.addWidget(self._title_lbl)

        # Quick-action pill row (matches Gemini)
        pills = QtWidgets.QHBoxLayout(); pills.setSpacing(10)
        self.btn_in       = _pill("＋ Money In (Receipt)",    "success", filled=True)
        self.btn_out      = _pill("－ Money Out (Payment)",    "danger",  filled=True)
        self.btn_sale     = _pill("＋ Record Sale",            "primary", filled=False)
        self.btn_purchase = _pill("＋ Record Purchase",        "warning", filled=False)
        self.btn_party    = _pill("＋ Add Party",              "text",    filled=False)
        for b in (self.btn_in, self.btn_out, self.btn_sale, self.btn_purchase, self.btn_party):
            pills.addWidget(b)
        pills.addStretch(1)
        root.addLayout(pills)

        self.btn_in.clicked.connect(lambda: self._open_entry("MONEY_IN"))
        self.btn_out.clicked.connect(lambda: self._open_entry("MONEY_OUT"))
        self.btn_sale.clicked.connect(lambda: self._open_entry("SALE"))
        self.btn_purchase.clicked.connect(lambda: self._open_entry("PURCHASE"))
        self.btn_party.clicked.connect(self._open_add_party)

        # Cash Sheet — identical to the reference XLSX, with an Export button
        # that writes the same .xlsx straight from this view.
        self.cash_sheet = CashSheetBlock()
        root.addWidget(self.cash_sheet)

        # Period + range strip + export
        period_bar = QtWidgets.QHBoxLayout(); period_bar.setSpacing(10)
        self.period_combo = QtWidgets.QComboBox()
        self.period_combo.addItems(["Today", "Last 7 Days", "This Month",
                                     "Current FY", "Custom"])
        self.period_combo.setCurrentText("Last 7 Days")
        self.period_combo.setMinimumWidth(150)
        self.period_combo.currentIndexChanged.connect(self._period_changed)
        self.range_lbl = QtWidgets.QLabel()
        def _apply_range():
            self.range_lbl.setStyleSheet(f"color:{TOKENS['text_muted']};")
        _apply_range()
        THEME_BUS.changed.connect(_apply_range)
        export_btn = QtWidgets.QPushButton("Export CSV")
        export_btn.clicked.connect(self._export_csv)
        period_bar.addWidget(self.period_combo); period_bar.addWidget(self.range_lbl); period_bar.addStretch(1); period_bar.addWidget(export_btn)
        root.addLayout(period_bar)

        # KPI cards — 8 tiles in a 2x4 grid
        kpi = QtWidgets.QGridLayout(); kpi.setHorizontalSpacing(14); kpi.setVerticalSpacing(14)
        self.k_in     = KpiCard("Money In",            "Receipts & cash sales",                       TOKENS["success"])
        self.k_out    = KpiCard("Money Out",           "Payments, purchases & expenses",              TOKENS["danger"])
        self.k_close  = KpiCard("Closing Cash / Bank", "Net period flow: —",                          TOKENS["primary"])
        self.k_sp     = KpiCard("Sales vs. Purchases", "",                                            TOKENS["text"])
        self.k_recv   = KpiCard("Total Receivables",   "All open Dr bills",                           TOKENS["primary"])
        self.k_over   = KpiCard("Overdue Amount",      "Past due date",                               TOKENS["danger"])
        self.k_gst    = KpiCard("GST Collected",       "CGST + SGST + IGST (period)",                 TOKENS["warning"])
        self.k_avg    = KpiCard("Avg Daily Net Flow",  "Mean inflow − outflow per day",               TOKENS["success"])
        kpi.addWidget(self.k_in,    0, 0); kpi.addWidget(self.k_out,  0, 1)
        kpi.addWidget(self.k_close, 0, 2); kpi.addWidget(self.k_sp,   0, 3)
        kpi.addWidget(self.k_recv,  1, 0); kpi.addWidget(self.k_over, 1, 1)
        kpi.addWidget(self.k_gst,   1, 2); kpi.addWidget(self.k_avg,  1, 3)
        root.addLayout(kpi)

        # Primary chart (Gemini: Daily Money In vs Out)
        self.chart_daily = ChartCard("Daily Money In vs. Money Out",
                                     "Grouped bars per day over the selected period")
        self.chart_daily.view.setMinimumHeight(300)
        root.addWidget(self.chart_daily)

        # Trend row: 12-month trend + Sales/Purchases/Expenses triple bar
        root.addWidget(QtWidgets.QLabel(
            f"<div style='font-size:12pt;font-weight:700;color:{TOKENS['text']};margin-top:6px'>"
            "Trends &amp; comparisons</div>"
            f"<div style='color:{TOKENS['text_muted']}'>Rolling 12 months &amp; period-level mix</div>"))
        row_trend = QtWidgets.QHBoxLayout(); row_trend.setSpacing(14)
        self.chart_monthly = ChartCard("Monthly Cash-Flow (Rolling 12M)",
                                       "Money In vs. Money Out, month over month")
        self.chart_spe     = ChartCard("Sales · Purchases · Expenses",
                                       "Side-by-side totals for the period")
        row_trend.addWidget(self.chart_monthly, 2); row_trend.addWidget(self.chart_spe, 1)
        root.addLayout(row_trend)

        # Receivables insights
        root.addWidget(QtWidgets.QLabel(
            f"<div style='font-size:12pt;font-weight:700;color:{TOKENS['text']};margin-top:6px'>"
            "Receivables insights</div>"
            f"<div style='color:{TOKENS['text_muted']}'>Aging, concentration and company-wise split "
            "across the whole book</div>"))
        row2 = QtWidgets.QHBoxLayout(); row2.setSpacing(14)
        self.chart_age  = ChartCard("Receivables Aging",         "Pending debtor balances by bucket")
        self.chart_top  = ChartCard("Top 10 Debtors (Pending)",  "Highest outstanding receivables")
        self.chart_comp = ChartCard("Company-Wise Distribution", "Pending Dr share across companies")
        row2.addWidget(self.chart_age, 1); row2.addWidget(self.chart_top, 2); row2.addWidget(self.chart_comp, 1)
        root.addLayout(row2)

        # Operations insights: payment-mode, expense heads, GST
        root.addWidget(QtWidgets.QLabel(
            f"<div style='font-size:12pt;font-weight:700;color:{TOKENS['text']};margin-top:6px'>"
            "Operations &amp; GST</div>"
            f"<div style='color:{TOKENS['text_muted']}'>How money moves and what tax piles up</div>"))
        row3 = QtWidgets.QHBoxLayout(); row3.setSpacing(14)
        self.chart_mode    = ChartCard("Receipts by Payment Mode", "Cash / RTGS / UPI / Cheque / NEFT")
        self.chart_expense = ChartCard("Top Expense Heads",         "Aggregated by sub-section")
        self.chart_gst     = ChartCard("GST Output Breakdown",      "CGST / SGST / IGST collected")
        row3.addWidget(self.chart_mode, 1); row3.addWidget(self.chart_expense, 2); row3.addWidget(self.chart_gst, 1)
        root.addLayout(row3)

        # Tables row
        tables = QtWidgets.QHBoxLayout(); tables.setSpacing(14)
        self.tbl_overdue = self._table(["Party", "Ref", "Pending", "Overdue"])
        self.tbl_recent  = self._table(["Date", "Party", "Type", "Amount"])
        tables.addWidget(self._wrap_table("Top Overdue Debtors", self.tbl_overdue), 1)
        tables.addWidget(self._wrap_table("Recent Transactions", self.tbl_recent),  1)
        root.addLayout(tables)

        QtCore.QTimer.singleShot(0, lambda: self.refresh(self.main.current_filters()))

    # ------------------------------------------------------------------
    def _open_entry(self, kind: str):
        """Open the global '+ New Entry' modal pre-set to this transaction type."""
        comp_id = self.main.company_combo.currentData() if hasattr(self.main, "company_combo") else None
        dlg = NewEntryDialog(self, initial_type=kind, preselected_company=comp_id)
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            if hasattr(self.main, "toasts"):
                self.main.toasts.show("Entry saved", "success")
            self.refresh(self.main.current_filters())

    def _open_add_party(self):
        txt, ok = QtWidgets.QInputDialog.getText(self, "Add Party", "New party / vendor name:")
        if not ok or not txt.strip(): return
        database.current().execute(
            "INSERT INTO parties(party_name,party_type,default_credit_days,is_active) "
            "VALUES(?, 'DEBTOR', 15, 1)", (txt.strip(),))
        if hasattr(self.main, "toasts"):
            self.main.toasts.show(f"Added party “{txt.strip()}”", "success")

    def _export_csv(self):
        """Export the current dashboard's underlying cash-book rows to CSV."""
        import csv
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Export CSV", "cashflow.csv", "CSV (*.csv)")
        if not path: return
        f = self.main.current_filters()
        rows = database.current().fetchall(
            "SELECT v.voucher_date, v.voucher_type, p.party_name, v.payment_mode, "
            "       v.sub_section, v.gross_amount, c.short_code "
            "FROM vouchers v LEFT JOIN parties p ON p.party_id=v.party_id "
            "LEFT JOIN companies c ON c.company_id=v.company_id "
            "WHERE v.voucher_date BETWEEN ? AND ? "
            + ("AND v.company_id=?" if f.get("company_id") is not None else "") +
            " ORDER BY v.voucher_date, v.voucher_id",
            tuple(x for x in (f["from_date"], f["to_date"], f.get("company_id")) if x is not None))
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["Date","Type","Party","Mode","Section","Amount","Company"])
            for r in rows:
                w.writerow([r["voucher_date"], r["voucher_type"], r["party_name"] or "",
                            r["payment_mode"] or "", r["sub_section"] or "",
                            f"{r['gross_amount']:.2f}", r["short_code"] or ""])
        if hasattr(self.main, "toasts"):
            self.main.toasts.show(f"CSV exported · {len(rows)} rows", "success")

    def _period_changed(self):
        label = self.period_combo.currentText()
        today = QtCore.QDate.currentDate()
        if label == "Today":
            fd = td = today
        elif label == "Last 7 Days":
            fd = today.addDays(-6); td = today
        elif label == "This Month":
            fd = QtCore.QDate(today.year(), today.month(), 1); td = today
        elif label == "Current FY":
            fd = QtCore.QDate(2026, 4, 1); td = QtCore.QDate(2027, 3, 31)
        else:
            return
        self.main.date_from.setDate(fd); self.main.date_to.setDate(td)
        self.main._on_filters_changed()

    # ---------- helpers ----------
    def _table(self, headers):
        t = QtWidgets.QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.horizontalHeader().setStretchLastSection(True)
        t.setAlternatingRowColors(True)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        t.setShowGrid(False)
        t.setSortingEnabled(True)
        t.setMinimumHeight(320)
        return t

    def _wrap_table(self, title, tbl):
        card = QtWidgets.QFrame(); card.setProperty("card", True)
        def _apply():
            card.setStyleSheet(f"QFrame {{ background: {TOKENS['bg_elev']}; "
                               f"border: 1px solid {TOKENS['border']}; border-radius: 14px; }}")
        _apply(); THEME_BUS.changed.connect(_apply)
        v = QtWidgets.QVBoxLayout(card); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(8)
        title_lbl = QtWidgets.QLabel()
        def _apply_t():
            title_lbl.setText(f"<b style='font-size:12pt;color:{TOKENS['text']}'>{title}</b>")
        _apply_t(); THEME_BUS.changed.connect(_apply_t)
        v.addWidget(title_lbl)
        v.addWidget(tbl, 1)
        return card

    def _new_chart(self) -> QChart:
        c = QChart()
        c.setBackgroundVisible(False)
        c.setMargins(QtCore.QMargins(0, 0, 0, 0))
        c.legend().setLabelColor(QtGui.QColor(TOKENS["text_muted"]))
        c.legend().setFont(QtGui.QFont(TOKENS["font_family"].split(",")[0].strip(), 8))
        return c

    # ------------------------------------------------------------------
    def refresh(self, f: dict):
        db = database.current()
        comp = f.get("company_id")
        fd, td = f["from_date"], f["to_date"]
        self.range_lbl.setText(f"·  {iso_to_display(fd)}  to  {iso_to_display(td)}")
        # Snap Cash Sheet to the global "to" date and re-query
        self.cash_sheet.set_date(QtCore.QDate.fromString(td, "yyyy-MM-dd"))

        params = {"cid": comp, "fd": fd, "td": td}
        cf = "" if comp is None else "AND v.company_id = :cid "

        # Money In / Out totals for the selected period
        inflow  = db.fetchone("SELECT COALESCE(SUM(gross_amount),0) AS n FROM vouchers v "
                              "WHERE v.voucher_type IN ('CASH_IN','RECEIPT') "
                              "AND v.voucher_date BETWEEN :fd AND :td " + cf, params)["n"]
        outflow = db.fetchone("SELECT COALESCE(SUM(gross_amount),0) AS n FROM vouchers v "
                              "WHERE v.voucher_type IN ('CASH_OUT','PAYMENT') "
                              "AND v.voucher_date BETWEEN :fd AND :td " + cf, params)["n"]
        sales   = db.fetchone("SELECT COALESCE(SUM(net_amount),0) AS n FROM vouchers v "
                              "WHERE v.voucher_type='SALES' "
                              "AND v.voucher_date BETWEEN :fd AND :td " + cf, params)["n"]
        purch   = db.fetchone("SELECT COALESCE(SUM(net_amount),0) AS n FROM vouchers v "
                              "WHERE v.voucher_type='PAYMENT' "
                              "AND v.voucher_date BETWEEN :fd AND :td " + cf, params)["n"]
        opening = db.fetchone(
            "SELECT COALESCE(SUM(opening_cash),0) AS n FROM companies "
            + ("WHERE company_id=:cid" if comp is not None else ""),
            {"cid": comp})["n"]
        prev = db.fetchone(
            "SELECT COALESCE(SUM(CASE WHEN voucher_type IN ('CASH_IN','RECEIPT') "
            "  THEN gross_amount ELSE -gross_amount END),0) AS n FROM vouchers v "
            "WHERE v.voucher_date < :fd "
            "  AND v.voucher_type IN ('CASH_IN','CASH_OUT','RECEIPT','PAYMENT') " + cf,
            params)["n"]
        closing = opening + prev + inflow - outflow
        net = inflow - outflow

        self.k_in.set(f"₹{fmt_amt(inflow)}", "Receipts & cash sales")
        self.k_out.set(f"₹{fmt_amt(outflow)}", "Payments, cash purchases & expenses")
        sign = "+" if net >= 0 else "−"
        self.k_close.set(f"₹{fmt_amt(closing)}",
                         f"Net period flow: <b>{sign}₹{fmt_amt(abs(net))}</b>")
        # Sales / Purchases two-colour value
        self.k_sp.set(
            f"<span style='color:{TOKENS['primary']}'>₹{fmt_amt(sales)}</span>"
            f"  <span style='color:{TOKENS['text_muted']};font-size:16pt'>/</span>  "
            f"<span style='color:{TOKENS['warning']}'>₹{fmt_amt(purch)}</span>",
            f"Sales: <b style='color:{TOKENS['primary']}'>₹{fmt_amt(sales)}</b>  ·  "
            f"Purchases: <b style='color:{TOKENS['warning']}'>₹{fmt_amt(purch)}</b>")

        # Four new KPIs
        today_iso = date.today().strftime("%Y-%m-%d")
        recv = db.fetchone(
            "SELECT COALESCE(SUM(pending_amount),0) AS v, COUNT(*) AS n "
            "FROM pending_bills WHERE status<>'SETTLED' AND dr_cr='Dr' "
            + ("AND company_id=:cid" if comp is not None else ""),
            {"cid": comp})
        over = db.fetchone(
            "SELECT COALESCE(SUM(pending_amount),0) AS v, COUNT(*) AS n "
            "FROM pending_bills WHERE status<>'SETTLED' AND dr_cr='Dr' "
            "AND due_date < :today "
            + ("AND company_id=:cid" if comp is not None else ""),
            {"today": today_iso, "cid": comp})
        gst_row = db.fetchone(
            "SELECT COALESCE(SUM(cgst),0) AS c, COALESCE(SUM(sgst),0) AS s, "
            "       COALESCE(SUM(igst),0) AS i FROM vouchers v "
            "WHERE v.voucher_type='SALES' "
            "AND v.voucher_date BETWEEN :fd AND :td " + cf, params)
        start = datetime.strptime(fd, "%Y-%m-%d").date()
        end   = datetime.strptime(td, "%Y-%m-%d").date()
        days  = max(1, (end - start).days + 1)
        avg_net = net / days

        self.k_recv.set(f"₹{fmt_amt(recv['v'])}",
                        f"{recv['n']} open bills across the book")
        self.k_over.set(f"₹{fmt_amt(over['v'])}",
                        f"{over['n']} bills past due date")
        gst_total = gst_row["c"] + gst_row["s"] + gst_row["i"]
        self.k_gst.set(f"₹{fmt_amt(gst_total)}",
                       f"CGST {fmt_amt(gst_row['c'])} · SGST {fmt_amt(gst_row['s'])} · IGST {fmt_amt(gst_row['i'])}")
        sign2 = "+" if avg_net >= 0 else "−"
        self.k_avg.set(f"{sign2}₹{fmt_amt(abs(avg_net))}",
                       f"Over {days} day{'s' if days != 1 else ''}")

        # Charts
        self._chart_daily(db, comp, fd, td)
        self._chart_aging(db, comp, td)
        self._chart_top_debtors(db, comp)
        self._chart_company_split(db)
        self._chart_monthly_trend(db, comp, end)
        self._chart_spe(db, comp, fd, td, sales, purch)
        self._chart_payment_mode(db, comp, fd, td)
        self._chart_expense_heads(db, comp, fd, td)
        self._chart_gst_breakdown(gst_row)

        # Tables
        today_iso = date.today().strftime("%Y-%m-%d")
        rows = db.fetchall(
            "SELECT p.party_name, b.ref_no, b.pending_amount, b.due_date "
            "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
            "WHERE b.status<>'SETTLED' AND b.dr_cr='Dr' AND b.due_date < :today "
            + ("AND b.company_id=:cid" if comp is not None else "")
            + " ORDER BY b.due_date LIMIT 12",
            {"today": today_iso, "cid": comp})
        self._fill_table(self.tbl_overdue,
            [(r["party_name"], r["ref_no"] or "",
              fmt_amt(r["pending_amount"]),
              str(overdue_days(r["due_date"], today_iso))) for r in rows])
        recent = db.fetchall(
            "SELECT v.voucher_date, p.party_name, v.voucher_type, v.gross_amount "
            "FROM vouchers v LEFT JOIN parties p ON p.party_id=v.party_id "
            "ORDER BY v.created_at DESC LIMIT 50")
        self._fill_table(self.tbl_recent,
            [(iso_to_display(r["voucher_date"]), r["party_name"] or "",
              r["voucher_type"], fmt_amt(r["gross_amount"])) for r in recent])

    def _fill_table(self, t: QtWidgets.QTableWidget, rows):
        t.setSortingEnabled(False)
        t.setRowCount(0)
        for row in rows:
            i = t.rowCount(); t.insertRow(i)
            for j, v in enumerate(row):
                it = QtWidgets.QTableWidgetItem(v)
                if j == len(row) - 1:
                    it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                    # numeric sort on the amount column
                    try: it.setData(QtCore.Qt.UserRole, float(str(v).replace(",", "")))
                    except (ValueError, TypeError): pass
                t.setItem(i, j, it)
        t.setSortingEnabled(True)

    # ---------- Charts ----------
    def _chart_daily(self, db, comp, fd, td):
        start = datetime.strptime(fd, "%Y-%m-%d").date()
        end   = datetime.strptime(td, "%Y-%m-%d").date()
        days = (end - start).days + 1
        if days < 1 or days > 62:
            # fall back to last 14 days to keep bars readable
            start = end - timedelta(days=13); days = 14
        buckets = {start + timedelta(days=i): [0.0, 0.0] for i in range(days)}
        cf = "" if comp is None else "AND v.company_id = :cid "
        rows = db.fetchall(
            "SELECT voucher_date AS d, voucher_type AS t, SUM(gross_amount) AS n "
            "FROM vouchers v "
            "WHERE v.voucher_date BETWEEN :fd AND :td "
            "  AND v.voucher_type IN ('CASH_IN','CASH_OUT','RECEIPT','PAYMENT') " + cf +
            "GROUP BY voucher_date, voucher_type",
            {"cid": comp, "fd": start.strftime("%Y-%m-%d"),
             "td": end.strftime("%Y-%m-%d")})
        for r in rows:
            d = datetime.strptime(r["d"], "%Y-%m-%d").date()
            if d not in buckets: continue
            if r["t"] in ("CASH_IN", "RECEIPT"): buckets[d][0] += r["n"]
            else:                                buckets[d][1] += r["n"]

        set_in  = QBarSet("Money In");  set_in.setColor(QtGui.QColor(TOKENS["success"])); set_in.setBorderColor(QtGui.QColor(TOKENS["success"]))
        set_out = QBarSet("Money Out"); set_out.setColor(QtGui.QColor(TOKENS["danger"]));  set_out.setBorderColor(QtGui.QColor(TOKENS["danger"]))
        cats: list[str] = []
        max_y = 1.0
        for d, (i, o) in buckets.items():
            set_in.append(i); set_out.append(o)
            cats.append(d.strftime("%d %b"))
            max_y = max(max_y, i, o)

        series = QBarSeries(); series.append(set_in); series.append(set_out)
        c = self._new_chart(); c.addSeries(series)
        ax = QBarCategoryAxis(); ax.append(cats)
        ax.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        # If many days, rotate labels
        if days > 10:
            ax.setLabelsAngle(-40)
        ay = QValueAxis(); ay.setRange(0, max_y * 1.15); ay.setLabelFormat("%.0f")
        ay.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        c.addAxis(ax, QtCore.Qt.AlignBottom); c.addAxis(ay, QtCore.Qt.AlignLeft)
        series.attachAxis(ax); series.attachAxis(ay)
        # Net-flow line overlay
        line = QLineSeries(); line.setName("Net Flow")
        pen = QtGui.QPen(QtGui.QColor(TOKENS["primary"])); pen.setWidth(2); line.setPen(pen)
        # QLineSeries with QBarCategoryAxis: use integer x corresponding to bar index
        for i, (d, (vi, vo)) in enumerate(buckets.items()):
            line.append(i, vi - vo)
        c.addSeries(line); line.attachAxis(ax); line.attachAxis(ay)
        self.chart_daily.view.setChart(c)

    def _chart_aging(self, db, comp, today):
        buckets = [("Current",   0,  0),
                   ("1–30",      1,  30),
                   ("31–60",    31,  60),
                   ("61–90",    61,  90),
                   (">90 days", 91, 100000)]
        totals = [0.0] * len(buckets)
        rows = db.fetchall(
            "SELECT pending_amount, due_date FROM pending_bills "
            "WHERE status<>'SETTLED' AND dr_cr='Dr' "
            + ("AND company_id=:cid" if comp is not None else ""), {"cid": comp})
        for r in rows:
            od = overdue_days(r["due_date"], today)
            for i, (_, lo, hi) in enumerate(buckets):
                if lo <= od <= hi:
                    totals[i] += r["pending_amount"]; break
        series = QPieSeries(); series.setHoleSize(0.55)
        for i, ((label, _, _), v) in enumerate(zip(buckets, totals)):
            if v <= 0: continue
            slc = series.append(f"{label}  ·  {fmt_amt(v)}", v)
            slc.setBrush(QtGui.QColor(CHART_PALETTE[i % len(CHART_PALETTE)]))
            slc.setBorderColor(QtGui.QColor(TOKENS["bg_elev"]))
            slc.setBorderWidth(2); slc.setLabelVisible(False)
        if series.count() == 0:
            slc = series.append("No overdue receivables", 1)
            slc.setBrush(QtGui.QColor(TOKENS["border"]))
        c = self._new_chart(); c.addSeries(series); c.legend().setAlignment(QtCore.Qt.AlignRight)
        self.chart_age.view.setChart(c)

    def _chart_top_debtors(self, db, comp):
        rows = db.fetchall(
            "SELECT p.party_name, SUM(b.pending_amount) AS n "
            "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
            "WHERE b.status<>'SETTLED' AND b.dr_cr='Dr' "
            + ("AND b.company_id=:cid" if comp is not None else "")
            + " GROUP BY p.party_id ORDER BY n DESC LIMIT 10", {"cid": comp})
        bset = QBarSet("Pending"); bset.setColor(QtGui.QColor(TOKENS["primary"])); bset.setBorderColor(QtGui.QColor(TOKENS["primary"]))
        categories = []; max_y = 1.0
        for r in rows:
            bset.append(float(r["n"]))
            categories.append(r["party_name"][:28])
            max_y = max(max_y, float(r["n"]))
        series = QHorizontalBarSeries(); series.append(bset); series.setLabelsVisible(False)
        c = self._new_chart(); c.addSeries(series); c.legend().hide()
        ay = QBarCategoryAxis(); ay.append(categories); ay.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        ax = QValueAxis(); ax.setRange(0, max_y * 1.1); ax.setLabelFormat("%.0f")
        ax.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        c.addAxis(ay, QtCore.Qt.AlignLeft); c.addAxis(ax, QtCore.Qt.AlignBottom)
        series.attachAxis(ay); series.attachAxis(ax)
        self.chart_top.view.setChart(c)

    def _chart_company_split(self, db):
        rows = db.fetchall(
            "SELECT c.short_code AS code, "
            "       COALESCE(SUM(CASE WHEN b.dr_cr='Dr' THEN b.pending_amount END),0) AS dr "
            "FROM companies c LEFT JOIN pending_bills b "
            "       ON b.company_id=c.company_id AND b.status<>'SETTLED' "
            "GROUP BY c.company_id ORDER BY dr DESC")
        series = QPieSeries(); i = 0
        for r in rows:
            v = float(r["dr"] or 0)
            if v <= 0: continue
            slc = series.append(f"{r['code']}  ·  {fmt_amt(v)}", v)
            slc.setBrush(QtGui.QColor(CHART_PALETTE[i % len(CHART_PALETTE)]))
            slc.setBorderColor(QtGui.QColor(TOKENS["bg_elev"])); slc.setBorderWidth(2)
            i += 1
        if series.count() == 0:
            slc = series.append("No debtor balances", 1); slc.setBrush(QtGui.QColor(TOKENS["border"]))
        c = self._new_chart(); c.addSeries(series); c.legend().setAlignment(QtCore.Qt.AlignRight)
        self.chart_comp.view.setChart(c)

    # ---------- New charts ----------
    def _chart_monthly_trend(self, db, comp, end):
        """Rolling 12-month line chart: Money In and Money Out per month."""
        months = []
        y, m = end.year, end.month
        for _ in range(12):
            months.append((y, m))
            m -= 1
            if m == 0:
                m = 12; y -= 1
        months.reverse()
        labels = [f"{date(y, m, 1).strftime('%b %y')}" for (y, m) in months]
        inflow_series  = QLineSeries(); inflow_series.setName("Money In")
        outflow_series = QLineSeries(); outflow_series.setName("Money Out")
        pen_in = QtGui.QPen(QtGui.QColor(TOKENS["success"])); pen_in.setWidth(3); inflow_series.setPen(pen_in)
        pen_out = QtGui.QPen(QtGui.QColor(TOKENS["danger"]));  pen_out.setWidth(3); outflow_series.setPen(pen_out)
        cf = "" if comp is None else "AND v.company_id = :cid "
        max_y = 1.0
        for i, (y, m) in enumerate(months):
            start_iso = date(y, m, 1).isoformat()
            if m == 12:
                end_iso = date(y, 12, 31).isoformat()
            else:
                end_iso = (date(y, m+1, 1) - timedelta(days=1)).isoformat()
            r = db.fetchone(
                "SELECT COALESCE(SUM(CASE WHEN voucher_type IN ('CASH_IN','RECEIPT') THEN gross_amount ELSE 0 END),0) AS i, "
                "       COALESCE(SUM(CASE WHEN voucher_type IN ('CASH_OUT','PAYMENT') THEN gross_amount ELSE 0 END),0) AS o "
                "FROM vouchers v WHERE v.voucher_date BETWEEN :fd AND :td " + cf,
                {"cid": comp, "fd": start_iso, "td": end_iso})
            inflow_series.append(i, r["i"]); outflow_series.append(i, r["o"])
            max_y = max(max_y, r["i"], r["o"])
        c = self._new_chart(); c.addSeries(inflow_series); c.addSeries(outflow_series)
        ax = QBarCategoryAxis(); ax.append(labels); ax.setLabelsAngle(-40)
        ax.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        ay = QValueAxis(); ay.setRange(0, max_y * 1.15); ay.setLabelFormat("%.0f")
        ay.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        c.addAxis(ax, QtCore.Qt.AlignBottom); c.addAxis(ay, QtCore.Qt.AlignLeft)
        inflow_series.attachAxis(ax); inflow_series.attachAxis(ay)
        outflow_series.attachAxis(ax); outflow_series.attachAxis(ay)
        self.chart_monthly.view.setChart(c)

    def _chart_spe(self, db, comp, fd, td, sales, purch):
        """Side-by-side bar: Sales vs Purchases vs Cash Expenses for the period."""
        cf = "" if comp is None else "AND v.company_id = :cid "
        exp = db.fetchone(
            "SELECT COALESCE(SUM(gross_amount),0) AS n FROM vouchers v "
            "WHERE v.voucher_type IN ('CASH_OUT','PAYMENT') "
            "AND v.voucher_date BETWEEN :fd AND :td " + cf,
            {"cid": comp, "fd": fd, "td": td})["n"]
        set_s = QBarSet("Sales");     set_s.setColor(QtGui.QColor(TOKENS["primary"]))
        set_p = QBarSet("Purchases"); set_p.setColor(QtGui.QColor(TOKENS["warning"]))
        set_e = QBarSet("Expenses");  set_e.setColor(QtGui.QColor(TOKENS["danger"]))
        set_s.append(sales); set_p.append(purch); set_e.append(exp)
        series = QBarSeries(); series.append(set_s); series.append(set_p); series.append(set_e)
        c = self._new_chart(); c.addSeries(series)
        ax = QBarCategoryAxis(); ax.append(["Period"])
        ax.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        ay = QValueAxis(); ay.setRange(0, max(1.0, sales, purch, exp) * 1.15); ay.setLabelFormat("%.0f")
        ay.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        c.addAxis(ax, QtCore.Qt.AlignBottom); c.addAxis(ay, QtCore.Qt.AlignLeft)
        series.attachAxis(ax); series.attachAxis(ay)
        self.chart_spe.view.setChart(c)

    def _chart_payment_mode(self, db, comp, fd, td):
        """Donut: Receipts split by payment_mode."""
        cf = "" if comp is None else "AND v.company_id = :cid "
        rows = db.fetchall(
            "SELECT COALESCE(NULLIF(TRIM(payment_mode),''), 'Unspecified') AS mode, "
            "       SUM(gross_amount) AS n "
            "FROM vouchers v WHERE v.voucher_type IN ('RECEIPT','CASH_IN') "
            "AND v.voucher_date BETWEEN :fd AND :td " + cf +
            "GROUP BY mode ORDER BY n DESC",
            {"cid": comp, "fd": fd, "td": td})
        series = QPieSeries(); series.setHoleSize(0.5)
        for i, r in enumerate(rows):
            v = float(r["n"] or 0)
            if v <= 0: continue
            slc = series.append(f"{r['mode']} · {fmt_amt(v)}", v)
            slc.setBrush(QtGui.QColor(CHART_PALETTE[i % len(CHART_PALETTE)]))
            slc.setBorderColor(QtGui.QColor(TOKENS["bg_elev"])); slc.setBorderWidth(2); slc.setLabelVisible(False)
        if series.count() == 0:
            slc = series.append("No receipts in period", 1); slc.setBrush(QtGui.QColor(TOKENS["border"]))
        c = self._new_chart(); c.addSeries(series); c.legend().setAlignment(QtCore.Qt.AlignRight)
        self.chart_mode.view.setChart(c)

    def _chart_expense_heads(self, db, comp, fd, td):
        """Horizontal bars: top 8 expense sub_sections."""
        cf = "" if comp is None else "AND v.company_id = :cid "
        rows = db.fetchall(
            "SELECT COALESCE(NULLIF(TRIM(sub_section),''),'(unlabelled)') AS head, "
            "       SUM(gross_amount) AS n "
            "FROM vouchers v WHERE v.voucher_type IN ('CASH_OUT','PAYMENT') "
            "AND v.voucher_date BETWEEN :fd AND :td " + cf +
            "GROUP BY head ORDER BY n DESC LIMIT 8",
            {"cid": comp, "fd": fd, "td": td})
        bset = QBarSet("Spend"); bset.setColor(QtGui.QColor(TOKENS["danger"])); bset.setBorderColor(QtGui.QColor(TOKENS["danger"]))
        cats = []; max_y = 1.0
        for r in rows:
            bset.append(float(r["n"] or 0))
            cats.append(str(r["head"])[:30])
            max_y = max(max_y, float(r["n"] or 0))
        if not rows:
            bset.append(0); cats.append("No expenses in period")
        series = QHorizontalBarSeries(); series.append(bset)
        c = self._new_chart(); c.addSeries(series); c.legend().hide()
        ay = QBarCategoryAxis(); ay.append(cats); ay.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        ax = QValueAxis(); ax.setRange(0, max_y * 1.1); ax.setLabelFormat("%.0f")
        ax.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        c.addAxis(ay, QtCore.Qt.AlignLeft); c.addAxis(ax, QtCore.Qt.AlignBottom)
        series.attachAxis(ay); series.attachAxis(ax)
        self.chart_expense.view.setChart(c)

    def _chart_gst_breakdown(self, gst_row):
        """CGST / SGST / IGST collected in the period, as a 3-bar chart."""
        set_c = QBarSet("CGST"); set_c.setColor(QtGui.QColor(CHART_PALETTE[0]))
        set_s = QBarSet("SGST"); set_s.setColor(QtGui.QColor(CHART_PALETTE[1]))
        set_i = QBarSet("IGST"); set_i.setColor(QtGui.QColor(CHART_PALETTE[2]))
        set_c.append(gst_row["c"]); set_s.append(gst_row["s"]); set_i.append(gst_row["i"])
        series = QBarSeries(); series.append(set_c); series.append(set_s); series.append(set_i)
        c = self._new_chart(); c.addSeries(series)
        ax = QBarCategoryAxis(); ax.append(["GST Output"])
        ax.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        max_y = max(1.0, gst_row["c"], gst_row["s"], gst_row["i"])
        ay = QValueAxis(); ay.setRange(0, max_y * 1.15); ay.setLabelFormat("%.0f")
        ay.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        c.addAxis(ax, QtCore.Qt.AlignBottom); c.addAxis(ay, QtCore.Qt.AlignLeft)
        series.attachAxis(ax); series.attachAxis(ay)
        self.chart_gst.view.setChart(c)
