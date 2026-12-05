@echo off
REM ======================================================================
REM  Portable Accounting — Windows build script
REM  Produces  dist\PortableAccounting.exe  that you can copy onto a USB
REM  drive together with the  data\  and  backups\  folders.
REM ======================================================================

setlocal
cd /d "%~dp0"

echo.
echo === [1/4] Checking Python ===
where python >nul 2>nul || (echo Python not found in PATH. & exit /b 1)
python -c "import sys; print(sys.version)"

echo.
echo === [2/4] Creating virtual environment (build-venv) ===
if not exist build-venv (
    python -m venv build-venv
)
call build-venv\Scripts\activate.bat

echo.
echo === [3/4] Installing dependencies ===
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo.
echo === [4/4] Building portable .exe with PyInstaller ===
pyinstaller ^
  --noconfirm ^
  --onefile ^
  --windowed ^
  --name PortableAccounting ^
  --add-data "app;app" ^
  --hidden-import sqlcipher3 ^
  --hidden-import PySide6.QtCore ^
  --hidden-import PySide6.QtGui ^
  --hidden-import PySide6.QtWidgets ^
  --hidden-import PySide6.QtCharts ^
  main.py

echo.
echo === Building debug console .exe (PortableAccounting-debug.exe) ===
pyinstaller ^
  --noconfirm ^
  --onefile ^
  --console ^
  --name PortableAccounting-debug ^
  --add-data "app;app" ^
  --hidden-import sqlcipher3 ^
  --hidden-import PySide6.QtCore ^
  --hidden-import PySide6.QtGui ^
  --hidden-import PySide6.QtWidgets ^
  --hidden-import PySide6.QtCharts ^
  main.py

echo.
echo ======================================================================
echo  Build complete.
echo  Output: dist\PortableAccounting.exe   (normal — no console)
echo          dist\PortableAccounting-debug.exe   (with console for debugging)
echo.
echo  To deploy to a USB pendrive:
echo    1. Copy  dist\PortableAccounting.exe        to  E:\  (your drive)
echo    2. Create empty folders  E:\data   and   E:\backups
echo    3. Run  E:\PortableAccounting.exe  — on first launch set the
echo       master password and PIN. The database is bound to the USB
echo       volume serial — it will refuse to open from any other drive.
echo ======================================================================
endlocal
