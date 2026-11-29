@echo off
rem Double-click to rebuild the good proxy list. Uses the local venv if one exists.
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py
) else (
    python main.py
)
echo.
pause
