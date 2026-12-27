@echo off
cd /d "%~dp0"
call venv\Scripts\activate.bat
python src\store_logs.py
python src\detect_incidents.py
pause
