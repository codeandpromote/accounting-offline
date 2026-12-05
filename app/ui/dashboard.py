"""Modern dashboard: KPI cards + 4 Qt charts (cash-flow line, receivables
aging donut, top-10 debtors bar, company-wise distribution pie) + two
compact tables.  Drop-in replacement for the earlier text-only dashboard."""
from __future__ import annotations
from datetime import date, datetime, timedelta
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCharts import (QChart, QChartView, QLineSeries, QAreaSeries,
                              QBarCategoryAxis, QValueAxis, QDateTimeAxis,
                              QPieSeries, QBarSeries, QBarSet, QHorizontalBarSeries)

from .. import database
from .common import fmt_amt, iso_to_display, overdue_days
from .theme import TOKENS, CHART_PALETTE, soft


# ---------- KPI card ----------
class KpiCard(QtWidgets.QFrame):
    def __init__(self, title: str, icon: str = "", accent: str = None):
        super().__init__()
        accent = accent or TOKENS["primary"]
        self.setProperty("card", True)
        self.setMinimumHeight(110)
        self.setStyleSheet(
            f"QFrame {{ background: {TOKENS['bg_elev']}; "
            f"  border: 1px solid {TOKENS['border']}; border-radius: 14px; }}"
            f"QLabel#kpiTitle {{ color: {TOKENS['text_muted']}; font-size: 9pt; "
            f"  letter-spacing: 0.5px; text-transform: uppercase; font-weight: 600; }}"
            f"QLabel#kpiValue {{ color: {TOKENS['text']}; font-size: 19pt; font-weight: 700; }}"
            f"QLabel#kpiIcon  {{ color: {accent}; font-size: 20pt; font-weight: 700; }}"
            f"QLabel#kpiDelta {{ color: {TOKENS['text_muted']}; font-size: 8.5pt; }}"
        )
        outer = QtWidgets.QHBoxLayout(self); outer.setContentsMargins(16, 12, 16, 12); outer.setSpacing(12)
        ico_wrap = QtWidgets.QFrame()
        ico_wrap.setFixedSize(44, 44)
        ico_wrap.setStyleSheet(
            f"QFrame {{ background: {soft(accent, 0.14)}; border-radius: 10px; }}")
        iv = QtWidgets.QVBoxLayout(ico_wrap); iv.setContentsMargins(0,0,0,0)
        self.icon = QtWidgets.QLabel(icon); self.icon.setObjectName("kpiIcon"); self.icon.setAlignment(QtCore.Qt.AlignCenter)
        iv.addWidget(self.icon)
        text = QtWidgets.QVBoxLayout(); text.setSpacing(2)
        self.title = QtWidgets.QLabel(title); self.title.setObjectName("kpiTitle")
        self.value = QtWidgets.QLabel("—");    self.value.setObjectName("kpiValue")
        self.delta = QtWidgets.QLabel("");     self.delta.setObjectName("kpiDelta")
        text.addWidget(self.title); text.addWidget(self.value); text.addWidget(self.delta)
        outer.addWidget(ico_wrap); outer.addLayout(text, 1)

    def set(self, value: str, delta: str = ""):
        self.value.setText(value)
        self.delta.setText(delta)


# ---------- Chart container with title + body ----------
class ChartCard(QtWidgets.QFrame):
    def __init__(self, title: str, subtitle: str = ""):
        super().__init__()
        self.setProperty("card", True)
        self.setStyleSheet(
            f"QFrame {{ background: {TOKENS['bg_elev']}; "
            f"  border: 1px solid {TOKENS['border']}; border-radius: 14px; }}"
            f"QLabel#cardTitle    {{ color: {TOKENS['text']}; font-size: 11pt; font-weight: 700; }}"
            f"QLabel#cardSubtitle {{ color: {TOKENS['text_muted']}; font-size: 9pt; }}"
        )
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(6)
        head = QtWidgets.QVBoxLayout(); head.setSpacing(0)
        self.title = QtWidgets.QLabel(title); self.title.setObjectName("cardTitle")
        self.subtitle = QtWidgets.QLabel(subtitle); self.subtitle.setObjectName("cardSubtitle")
        head.addWidget(self.title); head.addWidget(self.subtitle)
        v.addLayout(head)
        self.view = QChartView()
        self.view.setRenderHint(QtGui.QPainter.Antialiasing)
        self.view.setMinimumHeight(220)
        v.addWidget(self.view, 1)


# ---------- Page ----------
class DashboardPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main

        scroll = QtWidgets.QScrollArea(self); scroll.setWidgetResizable(True); scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        host = QtWidgets.QWidget(); scroll.setWidget(host)
        root = QtWidgets.QVBoxLayout(host); root.setContentsMargins(22, 18, 22, 22); root.setSpacing(16)
        page_layout = QtWidgets.QVBoxLayout(self); page_layout.setContentsMargins(0,0,0,0); page_layout.addWidget(scroll)

        # Welcome + quick actions
        head = QtWidgets.QHBoxLayout()
        w = QtWidgets.QLabel("<div style='font-size:20pt;font-weight:700;color:" + TOKENS["text"] + "'>Executive Dashboard</div>"
                             "<div style='color:" + TOKENS["text_muted"] + ";margin-top:2px'>Real-time position across all companies</div>")
        w.setTextFormat(QtCore.Qt.RichText)
        head.addWidget(w); head.addStretch(1)
        for label, slot, primary in [
            ("＋ New Sale",       lambda: self.main.sidebar.setCurrentRow(2), True),
            ("＋ Receive Money",  lambda: self.main.sidebar.setCurrentRow(2), False),
            ("＋ Cash Entry",     lambda: self.main.sidebar.setCurrentRow(1), False),
            ("Reports",           lambda: self.main.sidebar.setCurrentRow(6), False),
        ]:
            b = QtWidgets.QPushButton(label)
            if primary: b.setProperty("primary", True)
            b.clicked.connect(slot); head.addWidget(b)
        root.addLayout(head)

        # KPI grid (7 cards in 2 rows)
        kpi_row = QtWidgets.QGridLayout(); kpi_row.setHorizontalSpacing(14); kpi_row.setVerticalSpacing(14)
        self.k_open   = KpiCard("Opening Balance",      "₹", TOKENS["chart_1"])
        self.k_in     = KpiCard("Payments Received",    "↓", TOKENS["chart_3"])
        self.k_out    = KpiCard("Payments Released",    "↑", TOKENS["chart_5"])
        self.k_close  = KpiCard("Closing Balance",      "=", TOKENS["chart_2"])
        self.k_deb    = KpiCard("Net Sundry Debtors",   "📒", TOKENS["chart_6"])
        self.k_over   = KpiCard("Overdue Receivables",  "⏰", TOKENS["chart_4"])
        self.k_disc   = KpiCard("Discounts Allowed",    "%",  TOKENS["chart_5"])
        for i, w in enumerate([self.k_open, self.k_in, self.k_out, self.k_close,
                               self.k_deb, self.k_over, self.k_disc]):
            kpi_row.addWidget(w, i // 4, i % 4)
        root.addLayout(kpi_row)

        # Chart row 1: cash flow + aging donut
        cards1 = QtWidgets.QHBoxLayout(); cards1.setSpacing(14)
        self.chart_cf   = ChartCard("Cash Flow — Last 30 Days", "Inflow vs Outflow, running closing balance")
        self.chart_age  = ChartCard("Receivables Aging",         "Pending debtor balances by bucket")
        cards1.addWidget(self.chart_cf, 2); cards1.addWidget(self.chart_age, 1)
        root.addLayout(cards1)

        # Chart row 2: top debtors + company pie
        cards2 = QtWidgets.QHBoxLayout(); cards2.setSpacing(14)
        self.chart_top  = ChartCard("Top 10 Debtors (Pending)", "Highest outstanding receivables")
        self.chart_comp = ChartCard("Company-Wise Distribution","Pending Dr share across companies")
        cards2.addWidget(self.chart_top, 2); cards2.addWidget(self.chart_comp, 1)
        root.addLayout(cards2)

        # Tables row (compact)
        tables = QtWidgets.QHBoxLayout(); tables.setSpacing(14)
        self.tbl_overdue = self._table(["Party", "Ref", "Pending", "Overdue"])
        self.tbl_recent  = self._table(["Date", "Party", "Type", "Amount"])
        gb1 = self._wrap_table("Top Overdue Debtors", self.tbl_overdue)
        gb2 = self._wrap_table("Recent Transactions", self.tbl_recent)
        tables.addWidget(gb1, 1); tables.addWidget(gb2, 1)
        root.addLayout(tables)

        QtCore.QTimer.singleShot(0, lambda: self.refresh(self.main.current_filters()))

    def _table(self, headers):
        t = QtWidgets.QTableWidget(0, len(headers))
        t.setHorizontalHeaderLabels(headers)
        t.horizontalHeader().setStretchLastSection(True)
        t.setAlternatingRowColors(True)
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        t.setShowGrid(False)
        t.setMinimumHeight(220)
        return t

    def _wrap_table(self, title, tbl):
        card = QtWidgets.QFrame(); card.setProperty("card", True)
        card.setStyleSheet(f"QFrame {{ background: {TOKENS['bg_elev']}; "
                           f"border: 1px solid {TOKENS['border']}; border-radius: 14px; }}")
        v = QtWidgets.QVBoxLayout(card); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(8)
        v.addWidget(QtWidgets.QLabel(f"<b style='font-size:11pt'>{title}</b>"))
        v.addWidget(tbl, 1)
        return card

    # ------------------------------------------------------------------
    def refresh(self, f: dict):
        db = database.current()
        comp = f.get("company_id")
        fd, td = f["from_date"], f["to_date"]
        params = {"cid": comp, "fd": fd, "td": td}
        cf = "" if comp is None else "AND v.company_id = :cid "

        # KPIs
        inflow  = db.fetchone(
            "SELECT COALESCE(SUM(gross_amount),0) AS n FROM vouchers v "
            "WHERE v.voucher_type IN ('CASH_IN','RECEIPT') "
            "AND v.voucher_date BETWEEN :fd AND :td " + cf, params)["n"]
        outflow = db.fetchone(
            "SELECT COALESCE(SUM(gross_amount),0) AS n FROM vouchers v "
            "WHERE v.voucher_type IN ('CASH_OUT','PAYMENT') "
            "AND v.voucher_date BETWEEN :fd AND :td " + cf, params)["n"]
        opening = db.fetchone(
            "SELECT COALESCE(SUM(opening_cash),0) AS n FROM companies "
            + ("WHERE company_id=:cid" if comp is not None else ""),
            {"cid": comp})["n"]
        closing = opening + inflow - outflow
        self.k_open.set(fmt_amt(opening))
        self.k_in.set(fmt_amt(inflow), "received in period")
        self.k_out.set(fmt_amt(outflow), "released in period")
        self.k_close.set(fmt_amt(closing))

        dr = db.fetchone(
            "SELECT COALESCE(SUM(CASE WHEN dr_cr='Dr' THEN pending_amount END),0) AS dr, "
            "       COALESCE(SUM(CASE WHEN dr_cr='Cr' THEN pending_amount END),0) AS cr "
            "FROM pending_bills WHERE status<>'SETTLED' "
            + ("AND company_id=:cid" if comp is not None else ""), {"cid": comp})
        net = (dr["dr"] - dr["cr"]) if dr else 0
        self.k_deb.set(f"{fmt_amt(abs(net))} {'Dr' if net>=0 else 'Cr'}")

        today = date.today().strftime("%Y-%m-%d")
        rows = db.fetchall(
            "SELECT p.party_name, b.ref_no, b.pending_amount, b.due_date "
            "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
            "WHERE b.status<>'SETTLED' AND b.dr_cr='Dr' AND b.due_date < :today "
            + ("AND b.company_id=:cid" if comp is not None else "")
            + " ORDER BY b.due_date",
            {"today": today, "cid": comp})
        over_total = sum(r["pending_amount"] for r in rows)
        self.k_over.set(fmt_amt(over_total), f"{len(rows)} bills past due")

        disc = db.fetchone(
            "SELECT COALESCE(SUM(discount_amount),0) AS n FROM vouchers v "
            "WHERE discount_amount>0 AND v.voucher_date BETWEEN :fd AND :td " + cf,
            params)["n"]
        self.k_disc.set(fmt_amt(disc))

        # Tables
        self._fill_table(self.tbl_overdue,
                         [(r["party_name"], r["ref_no"] or "",
                           fmt_amt(r["pending_amount"]),
                           str(overdue_days(r["due_date"], today))) for r in rows[:12]])
        recent = db.fetchall(
            "SELECT v.voucher_date, p.party_name, v.voucher_type, v.gross_amount "
            "FROM vouchers v LEFT JOIN parties p ON p.party_id=v.party_id "
            "ORDER BY v.created_at DESC LIMIT 12")
        self._fill_table(self.tbl_recent,
                         [(iso_to_display(r["voucher_date"]), r["party_name"] or "",
                           r["voucher_type"], fmt_amt(r["gross_amount"])) for r in recent])

        # Charts
        self._chart_cashflow(db, comp, td)
        self._chart_aging(db, comp, today)
        self._chart_top_debtors(db, comp)
        self._chart_company_split(db)

    def _fill_table(self, t: QtWidgets.QTableWidget, rows):
        t.setRowCount(0)
        for row in rows:
            i = t.rowCount(); t.insertRow(i)
            for j, v in enumerate(row):
                it = QtWidgets.QTableWidgetItem(v)
                if j == len(row) - 1:
                    it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
                t.setItem(i, j, it)

    # ---------- Charts ----------
    def _new_chart(self) -> QChart:
        c = QChart()
        c.setBackgroundVisible(False)
        c.setMargins(QtCore.QMargins(0, 0, 0, 0))
        c.legend().setLabelColor(QtGui.QColor(TOKENS["text_muted"]))
        c.legend().setFont(QtGui.QFont(TOKENS["font_family"].split(",")[0].strip(), 8))
        return c

    def _chart_cashflow(self, db, comp, to_iso):
        cf = "" if comp is None else "AND v.company_id = :cid "
        end = datetime.strptime(to_iso, "%Y-%m-%d").date()
        start = end - timedelta(days=29)

        buckets = {start + timedelta(days=i): [0.0, 0.0] for i in range(30)}
        rows = db.fetchall(
            "SELECT voucher_date AS d, voucher_type AS t, SUM(gross_amount) AS n "
            "FROM vouchers v "
            "WHERE v.voucher_date BETWEEN :fd AND :td "
            "  AND v.voucher_type IN ('CASH_IN','CASH_OUT','RECEIPT','PAYMENT') " + cf +
            "GROUP BY voucher_date, voucher_type",
            {"cid": comp, "fd": start.strftime("%Y-%m-%d"), "td": to_iso})
        for r in rows:
            d = datetime.strptime(r["d"], "%Y-%m-%d").date()
            if d not in buckets: continue
            if r["t"] in ("CASH_IN", "RECEIPT"): buckets[d][0] += r["n"]
            else:                                buckets[d][1] += r["n"]

        s_in  = QLineSeries(); s_in.setName("Inflow")
        s_out = QLineSeries(); s_out.setName("Outflow")
        s_bal = QLineSeries(); s_bal.setName("Net")
        pen_in = QtGui.QPen(QtGui.QColor(TOKENS["chart_3"]));  pen_in.setWidth(2);  s_in.setPen(pen_in)
        pen_out= QtGui.QPen(QtGui.QColor(TOKENS["chart_5"]));  pen_out.setWidth(2); s_out.setPen(pen_out)
        pen_bal= QtGui.QPen(QtGui.QColor(TOKENS["chart_1"]));  pen_bal.setWidth(2); s_bal.setPen(pen_bal)

        max_y = 1.0
        for d, (i, o) in buckets.items():
            ts = QtCore.QDateTime(d, QtCore.QTime(0, 0)).toMSecsSinceEpoch()
            s_in.append(ts, i); s_out.append(ts, o); s_bal.append(ts, i - o)
            max_y = max(max_y, i, o, abs(i - o))

        c = self._new_chart()
        c.addSeries(s_in); c.addSeries(s_out); c.addSeries(s_bal)
        ax = QDateTimeAxis(); ax.setFormat("dd MMM"); ax.setTickCount(6)
        ax.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        ay = QValueAxis(); ay.setLabelFormat("%.0f")
        ay.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
        ay.setRange(0, max_y * 1.1)
        c.addAxis(ax, QtCore.Qt.AlignBottom); c.addAxis(ay, QtCore.Qt.AlignLeft)
        for s in (s_in, s_out, s_bal):
            s.attachAxis(ax); s.attachAxis(ay)
        self.chart_cf.view.setChart(c)

    def _chart_aging(self, db, comp, today):
        buckets = [("Current",    0,  0),
                   ("1–30",       1, 30),
                   ("31–60",     31, 60),
                   ("61–90",     61, 90),
                   (">90 days",  91, 100000)]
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
            slc.setBorderWidth(2)
            slc.setLabelVisible(False)
        if series.count() == 0:
            slc = series.append("No overdue receivables", 1)
            slc.setBrush(QtGui.QColor(TOKENS["border"]))
        c = self._new_chart(); c.addSeries(series)
        c.legend().setAlignment(QtCore.Qt.AlignRight)
        self.chart_age.view.setChart(c)

    def _chart_top_debtors(self, db, comp):
        rows = db.fetchall(
            "SELECT p.party_name, SUM(b.pending_amount) AS n "
            "FROM pending_bills b JOIN parties p ON p.party_id=b.party_id "
            "WHERE b.status<>'SETTLED' AND b.dr_cr='Dr' "
            + ("AND b.company_id=:cid" if comp is not None else "")
            + " GROUP BY p.party_id ORDER BY n DESC LIMIT 10", {"cid": comp})
        bset = QBarSet("Pending")
        bset.setColor(QtGui.QColor(TOKENS["chart_1"]))
        bset.setBorderColor(QtGui.QColor(TOKENS["chart_1"]))
        categories = []
        max_y = 1.0
        for r in rows:
            bset.append(float(r["n"]))
            categories.append(r["party_name"][:28])
            max_y = max(max_y, float(r["n"]))
        series = QHorizontalBarSeries(); series.append(bset)
        series.setLabelsVisible(False)
        c = self._new_chart(); c.addSeries(series); c.legend().hide()
        ay = QBarCategoryAxis(); ay.append(categories)
        ay.setLabelsColor(QtGui.QColor(TOKENS["text_muted"]))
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
        series = QPieSeries()
        i = 0
        for r in rows:
            v = float(r["dr"] or 0)
            if v <= 0: continue
            slc = series.append(f"{r['code']}  ·  {fmt_amt(v)}", v)
            slc.setBrush(QtGui.QColor(CHART_PALETTE[i % len(CHART_PALETTE)]))
            slc.setBorderColor(QtGui.QColor(TOKENS["bg_elev"]))
            slc.setBorderWidth(2)
            i += 1
        if series.count() == 0:
            slc = series.append("No debtor balances", 1)
            slc.setBrush(QtGui.QColor(TOKENS["border"]))
        c = self._new_chart(); c.addSeries(series)
        c.legend().setAlignment(QtCore.Qt.AlignRight)
        self.chart_comp.view.setChart(c)
