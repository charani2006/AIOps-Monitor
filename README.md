# AIOps Monitor — Multi-System Log Monitoring

Flask + MySQL application for collecting application log-file events from enrolled Windows/Linux computers, recording system identity, detecting ERROR/CRITICAL volume, and displaying incidents and alerts.

## Important: what this version monitors
- The central Flask application receives logs from an installed agent over HTTP using an API token.
- The included cross-platform agent tails a **configured text log file** and sends newly appended lines. It does not silently collect every Windows Event Viewer entry, every process, or every server log automatically. Configure the correct application log path and grant the agent read permission.
- The agent needs network access to the central Flask host. For use across untrusted networks, put Flask behind HTTPS (for example, a reverse proxy/VPN); do not expose the development server directly to the public internet.
- Windows startup task starts at the user's sign-in, not before Windows sign-in. Linux service example uses systemd.

## Database safety
- Configure the existing database `aiops_monitor` in `.env`.
- The app creates only missing support tables: `users`, `monitored_systems`, `agent_logs`, and `monitor_settings`.
- It does not drop, truncate, recreate, or alter existing `incidents` or `alerts` tables or their records.
- Agent WARNING/ERROR/CRITICAL events are also inserted into the existing `incidents` table using its expected columns: `log_level, message, incident_time, status`.
- Existing table structure is expected to match the original project. If yours differs, inspect column names and adapt the insert safely; never reset the database.
- Back up your database before deploying any update.

## 1. Central monitor setup (Windows)
1. Extract the ZIP and open the `AIOps_Monitor_Complete` folder in VS Code.
2. Copy `.env.example` to `.env`.
3. Fill in your own MySQL password and a long random `AGENT_API_TOKEN`. Do not send these secrets to anyone or commit `.env` to GitHub.
4. Keep `DB_NAME=aiops_monitor` so the app uses your existing database.
5. In PowerShell:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

6. Open `http://127.0.0.1:5000`. Existing login should continue to work. If first time, register an account.
7. On the central monitor computer, find its LAN IP with `ipconfig`. Other agents use `http://CENTRAL-PC-IP:5000` as API_URL. Allow port 5000 only on a trusted private network / firewall scope.

## 2. Configure an agent on a Windows laptop
1. Copy the `agent` folder to the laptop (or copy the whole project folder without the central `.env`).
2. In that laptop's project root, create a separate `agent.env` file containing:

```ini
API_URL=http://CENTRAL-PC-IP:5000
AGENT_API_TOKEN=THE_SAME_LONG_TOKEN_AS_CENTRAL_SERVER
SYSTEM_NAME=Charani-Laptop
LOG_FILE=C:\path\to\your\application.log
AGENT_POLL_SECONDS=2
```

3. In `agent/log_agent.py`, change the dotenv load line to load `agent.env`, or simplest: copy `agent.env` as `.env` in that agent's project root. Do not put central MySQL credentials on the monitored laptop.
4. Ensure `LOG_FILE` is a real text log file that the signed-in user can read. The agent sends newly appended lines containing a severity word such as INFO, WARNING, ERROR or CRITICAL.
5. Run `agent\start_agent_windows.bat` to test. Keep the central Flask app running. Confirm the system appears on the dashboard.
6. For automatic start at user sign-in, open PowerShell in the project and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\agent\install_windows_startup_task.ps1
```

To remove the task: `Unregister-ScheduledTask -TaskName AIOpsMonitorLogAgent -Confirm:$false`.

## 3. Configure a Linux server agent
1. Copy `agent/log_agent.py` to the server and install Python 3, pip, and dependencies (`pip install requests python-dotenv`).
2. Create an environment file with `API_URL`, `AGENT_API_TOKEN`, `SYSTEM_NAME`, `LOG_FILE`, and `AGENT_POLL_SECONDS` (see Windows example). Do not copy central DB credentials.
3. Run `python agent/log_agent.py` to test. Then adapt `agent/aiops-agent.service.example` paths/user and install it as `/etc/systemd/system/aiops-agent.service`.
4. Enable and start: `sudo systemctl daemon-reload && sudo systemctl enable --now aiops-agent`.

## 4. Alert threshold
Open Dashboard → Alerts. Set the ERROR/CRITICAL event limit (default 5) for agent events in a rolling 24-hour window and save. A generated alert is recorded in the existing `alerts` table. The existing standalone `src/detect_incidents.py` retains its `.env` threshold fallback for legacy imported logs.

## 5. Test safely
Use a dedicated test log file on an enrolled machine, set `LOG_FILE` to it, then append a line such as:

```text
2026-12-17 12:00:00 ERROR Example test failure
```

The agent should send it; the dashboard should show the system and log. Avoid generating test entries in production logs.

## Limitations / production hardening
- This is a project prototype, not an enterprise-grade observability platform. The agent tails configured text files; Windows Event Viewer, journald, cloud logs, metrics, and tracing require dedicated collectors/integrations.
- Use HTTPS/VPN, rotate tokens, restrict firewall access, run agents with least privilege, and consider a durable local queue for guaranteed delivery before production use.
- Windows scheduled task starts at user logon. For true pre-logon service operation, package and install it as a Windows service with appropriate service credentials.
