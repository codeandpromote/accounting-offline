"""Reports hub: pick report, scope, date range → export to Excel or PDF."""
from __future__ import annotations
from PySide6 import QtCore, QtWidgets

from .. import database
from ..exports import excel_export, pdf_export


class ReportsPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(16,16,16,16)
        v.addWidget(QtWidgets.QLabel("<h2>Reports & Exports</h2>"))

        f = QtWidgets.QFormLayout()
        self.cb_report = QtWidgets.QComboBox()
        self.cb_report.addItems([
            "Sundry Debtors — Pending Bills",
            "Ledger Statement (Party)",
            "Cash Sheet (Daily)",
            "Discount Allowed — Party/Company/Combined",
        ])
        self.cb_scope = QtWidgets.QComboBox()
        self.cb_scope.addItems(["Party-wise", "Company-wise", "Combined"])
        self.d_from = QtWidgets.QDateEdit(QtCore.QDate(2026, 4, 1)); self.d_from.setDisplayFormat("dd-MMM-yy"); self.d_from.setCalendarPopup(True)
        self.d_to   = QtWidgets.QDateEdit(QtCore.QDate(2026,11,25)); self.d_to.setDisplayFormat("dd-MMM-yy");   self.d_to.setCalendarPopup(True)
        self.cb_party   = QtWidgets.QComboBox()
        self.cb_company = QtWidgets.QComboBox()
        self._load_combos()

        f.addRow("Report",       self.cb_report)
        f.addRow("Scope",        self.cb_scope)
        f.addRow("From",         self.d_from)
        f.addRow("To",           self.d_to)
        f.addRow("Company (opt)", self.cb_company)
        f.addRow("Party (opt)",   self.cb_party)
        v.addLayout(f)

        btns = QtWidgets.QHBoxLayout()
        bx = QtWidgets.QPushButton("Export Excel"); bx.clicked.connect(self._export_xlsx); btns.addWidget(bx)
        bp = QtWidgets.QPushButton("Export PDF");   bp.clicked.connect(self._export_pdf);  btns.addWidget(bp)
        btns.addStretch(1)
        v.addLayout(btns)
        v.addStretch(1)

    def _load_combos(self):
        db = database.current()
        self.cb_company.clear(); self.cb_company.addItem("— All —", None)
        for r in db.fetchall("SELECT company_id, short_code FROM companies"):
            self.cb_company.addItem(r["short_code"], r["company_id"])
        self.cb_party.clear(); self.cb_party.addItem("— All —", None)
        for r in db.fetchall("SELECT party_id, party_name FROM parties ORDER BY party_name"):
            self.cb_party.addItem(r["party_name"], r["party_id"])

    def _get_path(self, ext):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save report", f"report.{ext}", f"{ext.upper()} (*.{ext})")
        return path

    def _export_xlsx(self):
        rep = self.cb_report.currentIndex()
        fd = self.d_from.date().toString("yyyy-MM-dd"); td = self.d_to.date().toString("yyyy-MM-dd")
        path = self._get_path("xlsx")
        if not path: return
        if rep == 0:
            excel_export.export_debtors_xlsx(path, td)
        elif rep == 1:
            excel_export.export_ledger_xlsx(path, self.cb_company.currentData() or 1,
                                            self.cb_party.currentData() or 1, fd, td)
        elif rep == 2:
            excel_export.export_cash_sheet_xlsx(path, td)
        else:
            excel_export.export_discounts_xlsx(path, fd, td, self.cb_scope.currentText())
        QtWidgets.QMessageBox.information(self, "Saved", path)

    def _export_pdf(self):
        rep = self.cb_report.currentIndex()
        fd = self.d_from.date().toString("yyyy-MM-dd"); td = self.d_to.date().toString("yyyy-MM-dd")
        path = self._get_path("pdf")
        if not path: return
        if rep == 0:
            pdf_export.export_debtors_pdf(path, td)
        elif rep == 1:
            pdf_export.export_ledger_pdf(path, self.cb_company.currentData() or 1,
                                         self.cb_party.currentData() or 1, fd, td)
        elif rep == 2:
            pdf_export.export_cash_sheet_pdf(path, td)
        else:
            pdf_export.export_discounts_pdf(path, fd, td, self.cb_scope.currentText())
        QtWidgets.QMessageBox.information(self, "Saved", path)

    def refresh(self, _f):
        self._load_combos()
