import os
import sys
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv
import mysql.connector
from mysql.connector import Error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

def connect():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "aiops_monitor"),
        port=int(os.getenv("DB_PORT", "3306")),
    )

def parse_line(line):
    # Expected: 2026-12-14 14:14:12 ERROR message text
    parts = line.strip().split(" ", 2)
    if len(parts) < 3:
        return None
    try:
        timestamp = datetime.strptime(parts[0] + " " + parts[1], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
    remainder = parts[2].split(" ", 1)
    if len(remainder) < 2:
        return None
    level, message = remainder[0].upper(), remainder[1]
    if level not in {"WARNING", "ERROR", "CRITICAL"}:
        return None
    return level, message, timestamp

def store_logs():
    log_file = ROOT / "logs" / "server.log"
    if not log_file.exists():
        print("Log file not found:", log_file)
        return
    conn = connect()
    cur = conn.cursor()
    inserted = 0
    with log_file.open("r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            parsed = parse_line(line)
            if not parsed:
                continue
            level, message, timestamp = parsed
            cur.execute("""
                SELECT 1 FROM incidents
                WHERE log_level=%s AND message=%s AND incident_time=%s LIMIT 1
            """, (level, message, timestamp))
            if cur.fetchone():
                continue
            cur.execute("""
                INSERT INTO incidents (log_level, message, incident_time, status)
                VALUES (%s, %s, %s, %s)
            """, (level, message, timestamp, "Open"))
            inserted += 1
    conn.commit()
    cur.close()
    conn.close()
    print(f"Log import complete. New incidents inserted: {inserted}")

if __name__ == "__main__":
    try:
        store_logs()
    except Error as exc:
        print("MySQL error:", exc)
