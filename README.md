# Portable Accounting — Pendrive Edition

AES-256-encrypted, USB-bound multi-company accounting software that runs from a
Windows pendrive with zero host-PC installation. Written in Python + PySide6 +
SQLCipher; packaged into a single `.exe` with PyInstaller.

## 1. What's in the box

| Module | File | Notes |
| --- | --- | --- |
| Entry point                       | `main.py` | Shows login, opens DB, seeds data, launches UI |
| USB binding + password / key      | `app/security.py` | Argon2id → AES-256 key, binds to USB Volume Serial |
| Encrypted database                | `app/database.py` | SQLCipher (AES-256) via `sqlcipher3`, falls back to plain sqlite for dev |
| Full seed data from your uploads  | `app/seed_data.py` | 13 companies, 18 debtor parties, 36 pending bills, Baba Agro ledger, 05-Jun-26 cash sheet |
| Login / idle lock / main window   | `app/ui/login.py`, `app/ui/mainwindow.py` | First-run setup, PIN quick-unlock, Lock Now, auto-lock timer |
| Dashboard                         | `app/ui/dashboard.py` | KPI cards, overdue table, company-wise position |
| Cash book                         | `app/ui/cashbook.py` | Entry form + day view with opening/received/released/closing |
| Sales + receipts                  | `app/ui/sales_receipts.py` | Dual-type discounts, bill-by-bill allocation, FIFO auto-allocate |
| Ledger statement                  | `app/ui/ledger.py` | Tally-style layout with totals and closing balance |
| Sundry debtors & aging            | `app/ui/debtors.py` | Pending bills, overdue days, party subtotals, grand total |
| Masters                           | `app/ui/masters.py` | Companies / parties / banks / security / backup / audit |
| Reports hub                       | `app/ui/reports.py` | One-click Excel / PDF export of every report |
| Excel exports                     | `app/exports/excel_export.py` | openpyxl with borders, `#,##0.00`, SUM formulas, frozen headers |
| PDF exports                       | `app/exports/pdf_export.py` | reportlab, A4 layout matching uploaded samples |

## 2. Build the Windows `.exe`

PyInstaller produces native binaries for the OS it runs on, so the `.exe`
**must be built from Windows** (or an equivalent cloud runner). Three options:

### 2.a On a Windows PC
```bat
cd accountingpendrive
build_exe.bat
```
Creates `dist\PortableAccounting.exe` (~45 MB, single file, no host install).

### 2.b On macOS / Linux via GitHub Actions (no Windows machine needed)
Push this repo to GitHub — the included workflow
[`.github/workflows/build-windows-exe.yml`](.github/workflows/build-windows-exe.yml)
runs on `windows-latest`, builds the `.exe`, and uploads it as a workflow
artifact you can download. Tag a release (`git tag v1.0 && git push --tags`)
and the same workflow attaches it to the GitHub Release.

### 2.c In a Windows VM on macOS
Parallels, UTM (free, Apple Silicon) or VirtualBox + Microsoft's free
Windows 11 dev VM. Inside the VM, run `build_exe.bat` as in 2.a.

## 3. Deploy to a pendrive

1. Copy `dist\PortableAccounting.exe` to the root of the pendrive, e.g. `E:\`.
2. Leave `E:\data\` and `E:\backups\` empty — the app will create them.
3. On first launch:
   - Set a master password (≥ 8 chars) and a 4–8 digit quick-unlock PIN.
   - The app reads the USB **Volume Serial Number** (`VOL-XXXXXXXX`) and binds
     the derived encryption key to it. Copying the exe + `data\accounting.db`
     to another drive or a local HDD will refuse to unlock.
4. The uploaded sample data (5 Jun 2026 cash sheet, Baba Agro ledger, 36 pending
   bills across 18 parties) is seeded automatically on the first run.

## 4. Security notes

- Encryption: SQLCipher AES-256 (via `sqlcipher3-wheels`, the community fork
  that ships prebuilt Windows wheels), 64 000 KDF iterations at the DB layer
  plus Argon2id (`t=3, m=64 MiB, p=2`) for password → key derivation.
- The key is derived from `password` + `USB_volume_serial` + per-drive salt;
  moving files alone cannot unlock the DB.
- Quick-unlock PIN wraps the DB key with an Argon2id-stretched XOR; the PIN
  alone is useless without the correct USB drive.
- Idle lock (configurable 1–60 min) and manual **🔒 Lock Now** on the top bar.
- Full audit log (`audit_logs` table) for all CREATE / UPDATE / DELETE /
  EXPORT / BACKUP actions.
- Encrypted backups (`backups\*.enc`) use AES-GCM; restore is manual to prevent
  accidental overwrites.

## 5. Keyboard shortcuts

- **Ctrl+S** — save entry on the Cash Book, Sales and Receipt pages.
- **Enter** on the login tab — submit.
- The **🔒 Lock Now** button on the top toolbar locks the session immediately.

## 6. Development (macOS / Linux)

```bash
cd accountingpendrive
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

On non-Windows systems the USB Volume Serial is replaced by a per-machine
fallback (`DEV-…`) so the UI is testable; **ship only the Windows build** for
real deployments.

## 7. Keyboard shortcuts & navigation

- **Sidebar** jumps between Dashboard, Cash Book, Sales / Receipts,
  Journal / CN·DN, Ledger, Sundry Debtors, Reports & Exports, Masters.
- **Ctrl+S** saves on the Cash Book, Sales, Receipt and Journal pages.
- **🔒 Lock Now** on the top toolbar locks the session; it auto-locks after
  the configured idle minutes.

## 8. Debugging from the pendrive

Every build is now produced in two flavours:

| File                              | Console? | Use for                         |
|-----------------------------------|----------|---------------------------------|
| `PortableAccounting.exe`          | no       | Normal day-to-day use           |
| `PortableAccounting-debug.exe`    | yes      | Diagnosing crashes / weird UI   |

Both write every uncaught exception and every Qt warning to
`data\errors.log` on the pendrive — no console needed to read them later.

**Three ways to debug, from easiest to most invasive:**

1. **Look at the error log in-app.**
   Open *Masters → Security / Backup → Diagnostics* and click
   *Show last 50 errors* or *Open error log*. The *Copy diagnostics*
   button copies a JSON blob (platform, Python, volume serial, DB state)
   you can paste into a bug report.

2. **Run the debug exe from a Command Prompt.**
   On the Windows machine with the pendrive plugged in:
   ```cmd
   E:
   PortableAccounting-debug.exe --debug
   ```
   You get a live console showing every `print()`, Qt warning and
   traceback as it happens. The `--debug` flag also works on the
   normal exe (it allocates a console on the fly). Equivalent:
   `set PORTABLE_ACCT_DEBUG=1` before launching.

3. **Run from source on a dev PC, pointing at the pendrive's DB.**
   Because the DB is bound to the USB volume serial, you need to tell
   the dev machine which serial to derive the key from:
   ```bash
   git clone <this-repo>
   cd accountingpendrive
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   cp -r /Volumes/USB/data ./data   # or robocopy on Windows
   # Look up the pendrive's serial: the login error message prints it,
   # or read it from  data/config.json  → "volume_serial"
   PORTABLE_ACCT_SERIAL=VOL-ABCD1234 python main.py
   ```
   You can then attach `pdb`, VS Code, or PyCharm to `main.py` as normal.
   **Warning:** `PORTABLE_ACCT_SERIAL` defeats USB binding — only use it
   on a trusted dev machine, and never commit a `data/` folder.

## 9. Notes

- The 13 company slots (`TPPL`, `SPPL`, `MPI`, `NAVIN`, `MWP`, `COMP-06` …
  `COMP-13`) are created automatically; rename them inside **Masters →
  Companies** before use.
- Operator accounts (role `OPERATOR`) are created in **Masters → Users**;
  each has its own PIN, enabling multi-user audit trails.
- Excel exports use live `SUM()` formulas (subtotals, grand totals) so
  manual edits recalculate correctly.
- PDF layouts match the uploaded reports' structure and totals; pixel-perfect
  letterhead tuning is a one-screen tweak in `app/exports/pdf_export.py`.
