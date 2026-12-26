@echo off
title ZAMAN QUANT AI v10.0 FULL - 5 Strategies, Free News, Local Quant
cd /d "%~dp0"

if not exist "app.py" (
    echo [ERROR] File app.py tidak ditemukan di folder ini. Ekstrak ulang ZIP ke folder baru.
    pause
    exit /b 1
)

set PYTHON_CMD=
for %%V in (3.12 3.11 3.10 3.13) do (
    if not defined PYTHON_CMD (
        py -%%V -c "import sys" >nul 2>nul
        if not errorlevel 1 set PYTHON_CMD=py -%%V
    )
)
if not defined PYTHON_CMD (
    where py >nul 2>nul
    if not errorlevel 1 (
        set PYTHON_CMD=py -3
    ) else (
        set PYTHON_CMD=python
    )
)

if exist ".venv" (
    ".venv\Scripts\python.exe" -c "import sys" >nul 2>nul
    if errorlevel 1 (
        echo [ZAMAN QUANT AI v10.0] Menghapus .venv lama yang rusak...
        rmdir /s /q ".venv"
    )
)

if not exist ".venv\Scripts\python.exe" (
    echo [ZAMAN QUANT AI v10.0] Membuat virtual environment bersih dengan %PYTHON_CMD%...
    %PYTHON_CMD% -m venv ".venv"
)

set VENV_PY="%~dp0.venv\Scripts\python.exe"

%VENV_PY% -c "import numpy, MetaTrader5, PySide6, pandas, google.genai" >nul 2>nul
if not %errorlevel%==0 (
    echo [ZAMAN QUANT AI v10.0] Memasang dependensi ke .venv...
    %VENV_PY% -m pip install --prefer-binary -r requirements.txt
    %VENV_PY% -c "import numpy, MetaTrader5" >nul 2>nul
    if not %errorlevel%==0 (
        echo [FIX] Menyelaraskan paket biner NumPy dan MetaTrader5...
        %VENV_PY% -m pip install --only-binary=:all: --force-reinstall "numpy==1.26.4" MetaTrader5
    )
)

if not exist ".env" (
    if exist ".env.example" (
        copy ".env.example" ".env" >nul
        echo [INFO] File .env dibuat otomatis dari .env.example.
    )
)

echo [START] Meluncurkan ZAMAN QUANT AI v10.0 Full...
%VENV_PY% app.py
if errorlevel 1 (
    echo.
    echo [ERROR] Aplikasi keluar dengan kode error. Cek file crash_log.txt di folder ini.
    pause
)
