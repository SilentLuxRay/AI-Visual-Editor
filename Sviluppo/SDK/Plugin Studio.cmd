@echo off
setlocal
cd /d "%~dp0"
python -B studio.py
if errorlevel 1 (
  echo See README.md / Leggi GUIDA.md
  pause
)
