"""Cross-platform file log tailer. Configure API_URL, AGENT_API_TOKEN and LOG_FILE."""
import json, os, platform, re, socket, time
from datetime import datetime, timezone
from pathlib import Path
import requests
from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/'agent.env')
load_dotenv(ROOT/'.env', override=False)
API_URL=os.getenv('API_URL','http://127.0.0.1:5000').rstrip('/')+'/api/v1/logs'
TOKEN=os.getenv('AGENT_API_TOKEN','')
LOG_FILE=Path(os.getenv('LOG_FILE', str(ROOT/'logs'/'server.log'))).expanduser()
SYSTEM_NAME=os.getenv('SYSTEM_NAME',socket.gethostname())
OS_NAME=os.getenv('SYSTEM_OS',f'{platform.system()} {platform.release()}')
STATE_FILE=Path(os.getenv('AGENT_STATE_FILE',str(Path.home()/'.aiops_monitor_offset.json')))
PATTERN=re.compile(r'\b(DEBUG|INFO|WARNING|WARN|ERROR|CRITICAL|FATAL)\b\s*[:\]-]?\s*(.*)',re.I)


def send_line(line):
    match=PATTERN.search(line)
    if not match: return True  # ignore lines without a recognized severity
    level=match.group(1).upper(); level='WARNING' if level=='WARN' else ('CRITICAL' if level=='FATAL' else level)
    message=match.group(2).strip() or line.strip()
    payload={'system_name':SYSTEM_NAME,'operating_system':OS_NAME,'log_level':level,'message':message,'event_time':datetime.now(timezone.utc).isoformat()}
    try:
        response=requests.post(API_URL,json=payload,headers={'X-Agent-Token':TOKEN},timeout=10)
        if response.status_code==201: print('Sent',level,'log from',SYSTEM_NAME); return True
        print('API rejected log:',response.status_code,response.text[:200]); return False
    except requests.RequestException as exc:
        print('Monitor unavailable; will retry this line:',exc); return False


def main():
    if not TOKEN: raise SystemExit('Set AGENT_API_TOKEN in this computer\'s .env file.')
    if not LOG_FILE.exists(): raise SystemExit(f'Log file does not exist: {LOG_FILE}. Set LOG_FILE to a real application log.')
    try: offset=int(json.loads(STATE_FILE.read_text()).get('offset',0))
    except Exception: offset=0
    print(f'Monitoring {LOG_FILE} as {SYSTEM_NAME}; Ctrl+C to stop.')
    while True:
        try:
            if not LOG_FILE.exists(): time.sleep(3); continue
            size=LOG_FILE.stat().st_size
            if size < offset: offset=0  # log rotated/truncated
            with LOG_FILE.open('r',encoding='utf-8',errors='replace') as handle:
                handle.seek(offset)
                while True:
                    line=handle.readline()
                    if not line: break
                    if not send_line(line): break
                    offset=handle.tell()
                    STATE_FILE.parent.mkdir(parents=True,exist_ok=True)
                    STATE_FILE.write_text(json.dumps({'offset':offset}))
        except (OSError,PermissionError) as exc: print('Log read issue:',exc)
        time.sleep(float(os.getenv('AGENT_POLL_SECONDS','2')))

if __name__=='__main__': main()
