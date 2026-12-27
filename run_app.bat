@echo off
cd /d "%~dp0"
if not exist venv (
  py -m venv venv
)
call venv\Scripts\activate.bat
python -m pip install -r requirements.txt
if not exist .env (
  copy .env.example .env
  echo Please edit .env and enter your MySQL password, then run this file again.
  pause
  exit /b
)
python app.py
pause
