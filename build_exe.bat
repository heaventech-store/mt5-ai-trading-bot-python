@echo off
title ZAMAN QUANT AI v10.0 - Build Standalone Windows EXE
cd /d "%~dp0"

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
    if errorlevel 1 rmdir /s /q ".venv"
)

if not exist ".venv\Scripts\python.exe" %PYTHON_CMD% -m venv ".venv"

set VENV_PY="%~dp0.venv\Scripts\python.exe"
%VENV_PY% -m pip install --prefer-binary -r requirements.txt pyinstaller
%VENV_PY% generate_icon.py

if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
if exist "Zaman_Quant_AI_v10.spec" del /q "Zaman_Quant_AI_v10.spec"

%VENV_PY% -m PyInstaller --noconfirm --clean --onefile --windowed --paths "." --icon "zaman_quant_ai.ico" --name "Zaman_Quant_AI_v10" --collect-all MetaTrader5 --collect-submodules google.genai --hidden-import dotenv --hidden-import sqlite3 app.py

copy ".env.example" "dist\.env.example" >nul
if exist ".env" copy ".env" "dist\.env" >nul
copy "README.md" "dist\README.md" >nul
echo [OK] Build selesai! Pastikan file .env berada satu folder dengan Zaman_Quant_AI_v10.exe.
explorer "dist"
pause
