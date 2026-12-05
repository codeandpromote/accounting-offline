"""Seed companies, parties, bank accounts, the 05-Jun-2026 cash sheet, the
Baba Agro Food Limited ledger and the Sundry Debtors pending bills, all taken
verbatim from the user's uploaded files and the specification."""
from __future__ import annotations
import time
from datetime import datetime, timedelta
from .database import DB

ISO = "%Y-%m-%d"


def _d(s: str) -> str:
    """Convert '05-Jun-26' or '05-06-2026' to ISO 'YYYY-MM-DD'."""
    for fmt in ("%d-%b-%y", "%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).strftime(ISO)
        except ValueError:
            pass
    raise ValueError(s)


# ----------------------------------------------------------------------
# Companies (slots 1-13+)
# ----------------------------------------------------------------------
COMPANIES = [
    dict(short_code="TPPL", legal_name="Tricon Polyfabs Pvt Ltd",
         address="Vill-Alipur, P.O-Debipur (RS), P.S-Memari, Dist-Burdwan",
         state_pin="West Bengal - 713146",
         udyam_no="WB-03-0000706 (Medium)",
         cin_no="U74900WB2014PTC203474",
         gstin="", email="info@triconpolyfabs.com", phone="",
         fy_start="2026-04-01", fy_end="2027-03-31", opening_cash=1257335),
    dict(short_code="SPPL", legal_name="SPPL", address="", state_pin="",
         udyam_no="", cin_no="", gstin="", email="", phone="",
         fy_start="2026-04-01", fy_end="2027-03-31", opening_cash=0),
    dict(short_code="MPI", legal_name="MPI", address="", state_pin="",
         udyam_no="", cin_no="", gstin="", email="", phone="",
         fy_start="2026-04-01", fy_end="2027-03-31", opening_cash=0),
    dict(short_code="NAVIN", legal_name="Navin Singhal", address="", state_pin="",
         udyam_no="", cin_no="", gstin="", email="", phone="",
         fy_start="2026-04-01", fy_end="2027-03-31", opening_cash=0),
    dict(short_code="MWP", legal_name="Mahadeva Woven Polysack", address="", state_pin="",
         udyam_no="", cin_no="", gstin="", email="", phone="",
         fy_start="2026-04-01", fy_end="2027-03-31", opening_cash=0),
] + [
    dict(short_code=f"COMP-{n:02d}", legal_name=f"Company Slot {n}",
         address="", state_pin="", udyam_no="", cin_no="", gstin="",
         email="", phone="",
         fy_start="2026-04-01", fy_end="2027-03-31", opening_cash=0)
    for n in range(6, 14)
]


# ----------------------------------------------------------------------
# Bank / cash accounts
# ----------------------------------------------------------------------
BANK_ACCOUNTS = [
    ("TPPL", "HDFC TPPL", "BANK"),
    ("SPPL", "HDFC SPPL", "BANK"),
    ("MPI", "HDFC MPI", "BANK"),
    ("TPPL", "MEMARI ACCOUNT", "CASH"),
    ("TPPL", "MAIN CASH", "CASH"),
    ("TPPL", "PARTY RTGS", "BANK"),
    ("TPPL", "EXPENSES", "CASH"),
    ("TPPL", "R.A", "CASH"),
    ("NAVIN", "PARTY RTGS (NAVIN SINGHAL)", "BANK"),
    ("MWP", "MWP CASH", "CASH"),
]


# ----------------------------------------------------------------------
# Sundry Debtors — pending bills (18 parties, 36 bills, from report)
# ----------------------------------------------------------------------
# tuples: (party, address, bills)
# bill: (bill_date, ref_no, opening_amt, pending_amt, dr_cr, due_date)
DEBTORS: list[tuple[str, str, list[tuple]]] = [
    ("Adarsh Food Product", "", [
        ("24-Nov-26", "1289", 100000.00, 100000.00, "Cr", "24-Nov-26"),
    ]),
    ("Agarwal Modern Rice Mill", "", [
        ("14-Nov-26", "TPPL/1104/26-27", 408883.00, 408883.00, "Dr", "29-Nov-26"),
    ]),
    ("Amar Nath Sadhukhan", "", [
        ("16-Oct-26", "1104", 500000.00, 45000.00, "Cr", "16-Oct-26"),
        ("21-Nov-26", "1264", 300000.00, 300000.00, "Cr", "21-Nov-26"),
        ("23-Nov-26", "1284", 200000.00, 200000.00, "Cr", "23-Nov-26"),
    ]),
    ("ANANDAMAYEE FOOD PRODUCTS PRIVATE LIMITED", "", [
        ("31-Oct-26", "TPPL/1045/26-27", 683672.00, 683672.00, "Dr", "15-Nov-26"),
    ]),
    ("Annapurna Foods", "", [
        ("21-Jul-25", "649", 10109.00, 10109.00, "Cr", "21-Jul-25"),
    ]),
    ("ARBIND SHAW", "", [
        ("13-Aug-26", "TPPL/0669/26-27", 400056.00, 29965.00, "Dr", "28-Aug-26"),
        ("20-Aug-26", "TPPL/0696/26-27", 250616.00, 250616.00, "Dr", "04-Sep-26"),
        ("13-Sep-26", "TPPL/0823/26-27", 385242.00, 385242.00, "Dr", "28-Sep-26"),
        ("21-Sep-26", "TPPL/0853/26-27", 239448.00, 239448.00, "Dr", "06-Oct-26"),
        ("03-Oct-26", "TPPL/0904/26-27", 115603.00, 115603.00, "Dr", "18-Oct-26"),
        ("05-Oct-26", "TPPL/0912/26-27", 135857.00, 135857.00, "Dr", "20-Oct-26"),
        ("06-Oct-26", "TPPL/0921/26-27",  85449.00,  85449.00, "Dr", "21-Oct-26"),
        ("13-Oct-26", "TPPL/0963/26-27", 225368.00, 225368.00, "Dr", "28-Oct-26"),
        ("17-Oct-26", "TPPL/0986/26-27", 110293.00, 110293.00, "Dr", "01-Nov-26"),
        ("03-Nov-26", "TPPL/1060/26-27", 355538.00, 355538.00, "Dr", "18-Nov-26"),
        ("21-Nov-26", "TPPL/1129/26-27",  96168.00,  96168.00, "Dr", "06-Dec-26"),
        ("23-Nov-26", "TPPL/1144/26-27", 142254.00, 142254.00, "Dr", "08-Dec-26"),
        ("24-Nov-26", "TPPL/1148/26-27", 141245.00, 141245.00, "Dr", "09-Dec-26"),
    ]),
    ("Ashirvad Food Products Private Limited(Purulia)", "", [
        ("19-May-26", "TPPL/0217/26-27", 1095876.00, 7506.00, "Dr", "03-Jun-26"),
        ("10-Oct-26", "TPPL/0946/26-27",  613116.00, 4866.00, "Dr", "25-Oct-26"),
    ]),
    ("ATC Polyplast Industry", "", [
        ("06-Nov-26", "TPPL/1076/26-27", 1912635.00, 1745834.00, "Dr", "21-Nov-26"),
        ("22-Nov-26", "TPPL/1141/26-27",   69825.00,   69825.00, "Dr", "07-Dec-26"),
    ]),
    ("Ayesha Export Pvt Ltd", "", [
        ("23-Nov-26", "1274", 57000.00, 57000.00, "Cr", "23-Nov-26"),
    ]),
    ("BABA AGRO FOOD LIMITED", "BANDHEY, BANDHTOLI, NAGRI, RANCHI-835303", [
        ("03-Sep-22", "TPPL/1147/22-23", 500541.00, 500541.00, "Dr", "03-Sep-22"),
        ("03-Mar-25", "TPPL/1992/24-25",  10905.50,  10905.50, "Dr", "10-Mar-25"),
    ]),
    ("Baba Baidyanath Rice Mill", "", [
        ("14-Sep-25", "TPPL/0894/25-26", 468765.00, 257500.00, "Dr", "29-Sep-25"),
        ("06-Feb-26", "TPPL/1535/25-26", 152449.00, 152449.00, "Dr", "21-Feb-26"),
        ("20-Jun-26", "TPPL/0383/26-27", 188205.00, 188205.00, "Dr", "05-Jul-26"),
        ("17-Sep-26", "TPPL/0832/26-27", 235687.00, 235687.00, "Dr", "02-Oct-26"),
    ]),
    ("Baba Biswanath Agro Products Pvt. Ltd.", "", [
        ("05-May-25", "TPPL/0193/25-26", 242552.00, 94368.00, "Dr", "20-May-25"),
    ]),
    ("BABA FOOD PROCESSING (INDIA) LIMITED", "", [
        ("19-Aug-24", "TPPL/0897/24-25", 15957.00, 15957.00, "Dr", "03-Sep-24"),
        ("19-Dec-24", "TPPL/1543/24-25", 36222.00, 36222.00, "Dr", "03-Jan-25"),
    ]),
    ("BABA FOOD PROCESSING INDIA PVT LTD", "", [
        ("04-Oct-21", "TPPL/1416/21-22", 25763.00, 25763.00, "Dr", "11-Oct-21"),
        ("05-Oct-22", "TPPL/1360/22-23", 21393.00, 21393.00, "Dr", "25-Oct-22"),
    ]),
    ("BABA MALLESHWAR RICE MILL PRIVATE LIMITED", "", [
        ("04-Jul-26", "TPPL/0466/26-27", 869402.00, 728.00, "Dr", "19-Jul-26"),
    ]),
    ("Baharampur Mini Rice Mile", "", [
        ("22-Jul-26", "TPPL/0564/26-27", 162846.00, 3.00, "Dr", "06-Aug-26"),
    ]),
    ("BAIDYANATH FLOUR INDUSTRIES PVT LTD", "", [
        ("27-Oct-26", "1131", 88927.00, 88927.00, "Cr", "27-Oct-26"),
    ]),
]


# ----------------------------------------------------------------------
# BABA AGRO FOOD LIMITED — ledger statement (9 rows + opening)
# ----------------------------------------------------------------------
BABA_AGRO_LEDGER = [
    # (date, to_by, particulars, vch_type, vch_no, debit, credit)
    ("01-Apr-26", "To", "Opening Balance", "",         "",                  511446.50, 0.0),
    ("16-Jun-26", "To", "IGST SALES",      "01.Sales", "TPPL/0363/26-27",    76922.00, 0.0),
    ("23-Jun-26", "To", "IGST SALES",      "01.Sales", "TPPL/0396/26-27",   711274.00, 0.0),
    ("24-Jun-26", "By", "HDFC BANK LTD",   "Receipt",  "404",                      0.0, 76922.00),
    ("01-Jul-26", "By", "HDFC BANK LTD",   "Receipt",  "434",                      0.0, 711274.00),
    ("25-Jul-26", "To", "IGST SALES",      "01.Sales", "TPPL/0574/26-27",    94898.00, 0.0),
    ("01-Aug-26", "By", "HDFC BANK LTD",   "Receipt",  "621",                      0.0, 94898.00),
    ("07-Oct-26", "To", "IGST SALES",      "01.Sales", "TPPL/0925/26-27",   181300.00, 0.0),
    ("14-Oct-26", "By", "HDFC BANK LTD",   "Receipt",  "1087",                     0.0, 181300.00),
]


# ----------------------------------------------------------------------
# 05-Jun-2026 Cash Sheet rows (opening 1,257,335)
# ----------------------------------------------------------------------
# (sl, flow_type, party, amount, mode, company, section)
CASH_SHEET_DATE = "2026-06-05"
CASH_SHEET_OPENING = 1257335.00
CASH_SHEET_ROWS = [
    ("Shiv Shakti Polyfab",                               150000, "HDFC",  "TPPL",  "MAIN CASH SHEET"),
    ("Sri Durgamata Rice Mills",                          250000, "HDFC",  "TPPL",  "MAIN CASH SHEET"),
    ("Arun Agarwal, A/c. New Hitech Agro Industries",     200000, "HDFC",  "TPPL",  "MAIN CASH SHEET"),
    ("Larica Agro",                                       752271, "HDFC",  "TPPL",  "MAIN CASH SHEET"),
    ("Biharijee Rice Mill",                               185500, "HDFC",  "TPPL",  "MAIN CASH SHEET"),
    ("Shree Maa Kali Polymers",                          4000000, "HDFC",  "TPPL",  "MAIN CASH SHEET"),
    ("HDFC TPPL (sub-total)",                            5974325, "HDFC",  "TPPL",  "HDFC TPPL"),
    ("Satish Kr Binod Kr",                                770660, "HDFC",  "SPPL",  "MAIN CASH SHEET"),
    ("Satish Kr Binod Kr",                                706966, "HDFC",  "SPPL",  "MAIN CASH SHEET"),
    ("HDFC SPPL (sub-total)",                              12107, "HDFC",  "SPPL",  "HDFC SPPL"),
    ("Sri Narayan Traders",                               498000, "HDFC",  "MPI",   "MAIN CASH SHEET"),
    ("Anand Nigania, A/c. Hindustan Polytex",            2000000, "HDFC",  "MPI",   "MAIN CASH SHEET"),
    ("Advika Enterprises",                                150000, "HDFC",  "MPI",   "MAIN CASH SHEET"),
    ("Biseswar Enterprises",                              200000, "HDFC",  "MPI",   "MAIN CASH SHEET"),
    ("Harsh Trading Co",                                  149850, "HDFC",  "MPI",   "MAIN CASH SHEET"),
    ("Nigania Udyog",                                     400000, "HDFC",  "MPI",   "MAIN CASH SHEET"),
    ("Maa Sarada, PATNA",                                 198117, "HDFC",  "MPI",   "MAIN CASH SHEET"),
    ("Birbhum Rice & General Mill",                       300000, "HDFC",  "MPI",   "MAIN CASH SHEET"),
    ("HDFC MPI (sub-total)",                             4095000, "HDFC",  "MPI",   "HDFC MPI"),
    ("Memari Factory",                                    920000, "CASH",  "TPPL",  "MEMARI ACCOUNT"),
    ("Badal Da, Beldanga",                                200000, "CASH",  "TPPL",  "MEMARI ACCOUNT"),
    ("Ashok Shaw, Bainchi",                                42000, "CASH",  "TPPL",  "MEMARI ACCOUNT"),
    ("Ashok Shaw, Bainchi",                               350000, "CHEQUE","NAVIN", "PARTY RTGS (NAVIN SINGHAL)"),
]

# Right-side sub-schedules (totals already embedded above)
CASH_SHEET_EXPENSES = [
    ("Taraknath Shaw", 95000),
    ("Petrol", 4520),
    ("Trade License", 360),
    ("AC Mistri", 1300),
]
CASH_SHEET_RA = [("Flat Mutation", 43260)]
CASH_SHEET_PARTY_RTGS = [
    ("Shree Maa Kali Polymers", 4000000),
    ("Hindustan Polytex (Anand Nigania)", 2000000),
]
CASH_SHEET_MWP = [("Sourav Expenses", 4100)]


# ----------------------------------------------------------------------
# Loader
# ----------------------------------------------------------------------

def seed_all(db: DB, user: str = "ADMIN") -> None:
    if db.is_seeded():
        return
    now = int(time.time())
    with db.tx():
        # Users
        db.execute("INSERT OR IGNORE INTO users(username,role,is_active,created_at) VALUES(?,?,1,?)",
                   ("ADMIN", "ADMIN", now))

        # Companies — all seeded entities are West Bengal registrations
        for c in COMPANIES:
            db.execute(
                "INSERT OR IGNORE INTO companies(short_code,legal_name,address,state_pin,"
                "udyam_no,cin_no,gstin,email,phone,fy_start,fy_end,opening_cash,is_active,state_code)"
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1,?)",
                (c["short_code"], c["legal_name"], c["address"], c["state_pin"],
                 c["udyam_no"], c["cin_no"], c["gstin"], c["email"], c["phone"],
                 c["fy_start"], c["fy_end"], c["opening_cash"], "19"),
            )

        comp_id = {r["short_code"]: r["company_id"]
                   for r in db.fetchall("SELECT company_id,short_code FROM companies")}

        # Bank accounts
        for code, name, mode in BANK_ACCOUNTS:
            db.execute(
                "INSERT INTO bank_accounts(company_id,account_name,mode,opening_balance,is_active)"
                "VALUES(?,?,?,0,1)",
                (comp_id.get(code), name, mode),
            )

        # Parties — union of debtors + cash-sheet parties + expense/other heads
        party_names: set[str] = set()
        for pname, _addr, _ in DEBTORS:
            party_names.add(pname)
        for row in CASH_SHEET_ROWS:
            party_names.add(row[0])
        for e, _ in CASH_SHEET_EXPENSES + CASH_SHEET_RA + CASH_SHEET_PARTY_RTGS + CASH_SHEET_MWP:
            party_names.add(e)
        party_names.add("HDFC BANK LTD")  # ledger counter-party
        party_names.add("IGST SALES")      # sales ledger head

        for name in sorted(party_names):
            ptype = "DEBTOR"
            if name in {"Taraknath Shaw", "Petrol", "Trade License", "AC Mistri",
                        "Flat Mutation", "Sourav Expenses"}:
                ptype = "EXPENSE"
            if name in {"HDFC BANK LTD"}:
                ptype = "RA_OTHER"
            db.execute(
                "INSERT INTO parties(party_name,alias_name,party_type,address,"
                "gstin,phone,default_credit_days,is_active) VALUES(?,?,?,?,?,?,15,1)",
                (name, "", ptype, "", "", ""),
            )

        party_id = {r["party_name"]: r["party_id"]
                    for r in db.fetchall("SELECT party_id,party_name FROM parties")}

        # Pending bills + opening balances
        tppl = comp_id["TPPL"]
        for pname, addr, bills in DEBTORS:
            if addr:
                db.execute("UPDATE parties SET address=? WHERE party_id=?",
                           (addr, party_id[pname]))
            for bd, ref, opn, pend, dc, due in bills:
                db.execute(
                    "INSERT INTO pending_bills(company_id,party_id,bill_date,ref_no,"
                    "opening_amount,pending_amount,dr_cr,due_date,status) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (tppl, party_id[pname], _d(bd), ref, opn, pend, dc, _d(due),
                     "OPEN" if pend == opn else "PARTIAL"),
                )

        # BABA AGRO FOOD LIMITED ledger rows
        baba_id = party_id["BABA AGRO FOOD LIMITED"]
        for d, tb, part, vty, vno, deb, cre in BABA_AGRO_LEDGER:
            db.execute(
                "INSERT INTO voucher_ledger_lines(voucher_id,company_id,entry_date,"
                "party_id,to_by,particulars,vch_type_label,vch_no,debit,credit) "
                "VALUES(NULL,?,?,?,?,?,?,?,?,?)",
                (tppl, _d(d), baba_id, tb, part, vty, vno, deb, cre),
            )

        # 05-Jun-2026 cash sheet → vouchers
        for pname, amt, mode, comp_code, section in CASH_SHEET_ROWS:
            db.execute(
                "INSERT INTO vouchers(company_id,voucher_date,voucher_type,voucher_no,"
                "party_id,bank_account_id,payment_mode,sub_section,gross_amount,"
                "discount_type,discount_value,discount_amount,net_amount,due_date,"
                "narration,created_by,created_at) "
                "VALUES(?,?,?,?,?,NULL,?,?,?,?,0,0,?,NULL,?,?,?)",
                (comp_id.get(comp_code, tppl), CASH_SHEET_DATE, "CASH_IN", "",
                 party_id.get(pname), mode, section, amt, "NONE", amt,
                 f"Cash sheet {CASH_SHEET_DATE}", user, now),
            )

        # Expenses / R.A / RTGS / MWP sub-schedules → outflow vouchers
        def _out(items, section, comp_code, mode):
            for pname, amt in items:
                db.execute(
                    "INSERT INTO vouchers(company_id,voucher_date,voucher_type,voucher_no,"
                    "party_id,bank_account_id,payment_mode,sub_section,gross_amount,"
                    "discount_type,discount_value,discount_amount,net_amount,due_date,"
                    "narration,created_by,created_at) "
                    "VALUES(?,?,?,?,?,NULL,?,?,?,?,0,0,?,NULL,?,?,?)",
                    (comp_id.get(comp_code, tppl), CASH_SHEET_DATE, "CASH_OUT", "",
                     party_id.get(pname), mode, section, amt, "NONE", amt,
                     f"Cash sheet {CASH_SHEET_DATE}", user, now),
                )
        _out(CASH_SHEET_EXPENSES, "EXPENSES", "TPPL", "CASH")
        _out(CASH_SHEET_RA, "R.A", "TPPL", "CASH")
        _out(CASH_SHEET_PARTY_RTGS, "PARTY RTGS", "TPPL", "PARTY RTGS")
        _out(CASH_SHEET_MWP, "Mahadeva Woven Polysack", "MWP", "CASH")

        db.log(user, "SEED", "ALL", "", {"companies": len(COMPANIES)})
        db.mark_seeded()
