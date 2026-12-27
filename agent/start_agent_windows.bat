@echo off
cd /d "%~dp0.."
if not exist agent_venv\Scripts\python.exe py -m venv agent_venv
agent_venv\Scripts\python.exe -m pip install -r agent\requirements.txt
agent_venv\Scripts\python.exe agent\log_agent.py
