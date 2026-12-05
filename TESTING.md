# Real-device smoke test

Run this on the actual Windows PC + USB pendrive you will ship with. Target: **≈20 minutes**. Tick each box; anything that fails, open [data/errors.log](data/errors.log) and copy *Masters → Diagnostics → Copy diagnostics*.

## 0. Prep (one-time)

- [ ] Download the CI build artifact from GitHub Actions → latest green run → `PortableAccounting-windows.zip`.
- [ ] Unzip. Copy **both** `PortableAccounting.exe` and `PortableAccounting-debug.exe` to the root of the pendrive (e.g. `E:\`).
- [ ] On the pendrive, create empty folders `E:\data` and `E:\backups` (the app also auto-creates them, this is belt-and-braces).
- [ ] Unplug the pendrive, re-plug it, note the drive letter.

## 1. First-run login

- [ ] Double-click `E:\PortableAccounting.exe`. The login dialog opens within ~3 s.
- [ ] Choose **Create new database**, set master password (≥ 8 chars) and 4–8 digit PIN. Submit.
- [ ] Main window opens with the dark sidebar on the left, toolbar on top, dashboard selected.
- [ ] Close the app. Re-open. Log in with PIN. Succeeds.
- [ ] Close the app. Re-open. Log in with master password. Succeeds.

## 2. USB binding (critical)

- [ ] Close the app. Copy `PortableAccounting.exe` + the whole `data\` folder to the PC's **local C:\** drive.
- [ ] Run the copied exe from `C:\`. Enter the same master password.
- [ ] Expected: **"Database could not be decrypted"** error. This is correct — it proves USB binding works.
- [ ] Delete the copies from `C:\`. Go back to running from `E:\`.

## 3. Seeded data check

- [ ] **Masters → Companies**: 13 rows present — `TPPL`, `SPPL`, `MPI`, `NAVIN`, `MWP`, `COMP-06` … `COMP-13`.
- [ ] **Masters → Bank Accounts**: 10 accounts including HDFC TPPL, HDFC SPPL, HDFC MPI, MEMARI ACCOUNT, MAIN CASH, PARTY RTGS, EXPENSES, R.A, PARTY RTGS (NAVIN SINGHAL), MWP CASH.
- [ ] **Masters → Parties**: 17 debtors from the Sundry Debtors report, including ARBIND SHAW, BABA AGRO, BABA FOOD PROCESSING LIMITED.
- [ ] **Debtors** page: aging strip shows 5 buckets with amounts > 0; ARBIND SHAW has 13 pending bills.
- [ ] **Ledger** page: select party **BABA AGRO** — 9 transactions visible: opening ₹5,11,446.50 Dr, IGST SALES 0363/0396/0574/0925, HDFC BANK receipts 404/434/621/1087.
- [ ] **Cash Book**: Opening ₹12,57,335 on 05-Jun-2026 with 23 line items.

## 4. Data entry

- [ ] Click **+ New Entry** in the toolbar (or Ctrl+N).
- [ ] Choose company **TPPL**. Record a **Money In** of ₹1,00,000 against party BABA AGRO. Save.
- [ ] Toast confirmation appears. Ledger for BABA AGRO now shows the new receipt.
- [ ] **Cash Book → New entry**: add an expense ₹500, save. Running balance updates.
- [ ] **Sales/Receipts → Sales tab**: create a sale with GST (see §5 below).

## 5. GST auto-split (new)

- [ ] On the Sales tab, choose a party whose state = "West Bengal" (same state as your company) → CGST + SGST fields auto-fill.
- [ ] Choose a party whose state ≠ company state → IGST field fills, CGST/SGST stay 0.
- [ ] Taxable + GST sum matches the invoice total.

## 6. Reports / exports

- [ ] **Reports → Trial Balance**: all accounts, debit = credit at the bottom.
- [ ] **Reports → P&L**: income − expenses = net profit.
- [ ] **Reports → Balance Sheet**: Assets = Liabilities + Equity.
- [ ] **Reports → Aging PDF (party-wise outstanding)**: opens a PDF; all 17 debtors listed with 5 bucket columns.
- [ ] **Reports → Export cash book to Excel**: opens Excel; subtotals use live `=SUM()` formulas (edit a row → totals recompute).
- [ ] **Reports → Export ledger to PDF**: PDF opens; contains party header, running balance column, page numbers.

## 7. Security / admin

- [ ] **Masters → Security → Change password**: change password, log out, log back in with new password. Succeeds.
- [ ] **Masters → Security → Backup Now**: `.enc` file written to `E:\backups\`.
- [ ] **Masters → Audit Log**: every action above is logged with timestamp + user.
- [ ] **Masters → Audit Log → Export CSV**: file opens in Excel.
- [ ] **Idle lock**: leave app idle for the configured minutes → locks automatically; PIN unlocks it.

## 8. Operator (RBAC)

- [ ] **Masters → Users → Add User**: create `op1` with role **OPERATOR**, PIN 1234.
- [ ] Lock the app, unlock as op1.
- [ ] Sidebar hides **Masters** (admin-only). Dashboard, Cash Book, Sales, Ledger, Debtors, Reports are visible.
- [ ] Attempting +New Entry still works; operator can post vouchers.

## 9. Debug tooling

- [ ] From Command Prompt: `E:\ && PortableAccounting-debug.exe --debug` → a black console opens, env report printed.
- [ ] Trigger an error (e.g. enter a malformed date). Console + `data\errors.log` both show the traceback.
- [ ] **Masters → Security → Diagnostics → Show last 50 errors**: entries appear.
- [ ] **Copy diagnostics**: JSON blob appears in clipboard with `volume_serial`, `python`, `frozen: true`, etc.

## 10. Housekeeping

- [ ] Eject pendrive. Nothing is left in the host PC's `%TEMP%`, `%APPDATA%`, or `C:\Users\…` referencing the app (grep for "PortableAccounting" to confirm).
- [ ] Plug into a **second** Windows PC. App runs. Login succeeds. All data intact.

---

## If something fails

1. Copy `data\errors.log` (or paste from the Diagnostics panel).
2. Note the exact step number above.
3. Send both back — most issues are five-minute fixes from the traceback.

## Known non-goals (by design)

- No password recovery (encryption would be defeated).
- First-run seed only runs on an empty DB. To reset, use **Masters → Security → Reset to sample data** (destructive; confirms twice).
- Operator role hides Masters; it does not partition data per-operator.
- PDF letterhead is a generic header until you supply a scan to match.
