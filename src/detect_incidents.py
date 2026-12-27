import os
from datetime import datetime
from dotenv import load_dotenv
import mysql.connector
from mysql.connector import Error

load_dotenv()

def connect():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "aiops_monitor"),
        port=int(os.getenv("DB_PORT", "3306")),
    )

def detect():
    conn = connect()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT COUNT(*) AS error_count
        FROM incidents
        WHERE log_level IN ('ERROR','CRITICAL')
          AND incident_time >= NOW() - INTERVAL 24 HOUR
    """)
    count = cur.fetchone()["error_count"]
    print(f"Errors/critical incidents in last 24 hours: {count}")
    # Prefer the threshold configured in the dashboard; fall back to .env for legacy setups.
    try:
        cur.execute("SELECT alert_threshold FROM monitor_settings WHERE setting_id=1")
        setting = cur.fetchone()
        threshold = int(setting["alert_threshold"]) if setting else int(os.getenv("ALERT_THRESHOLD", "5"))
    except Error:
        threshold = int(os.getenv("ALERT_THRESHOLD", "5"))
    if count >= threshold:
        cur.execute("""
            SELECT alert_id FROM alerts
            WHERE created_at >= NOW() - INTERVAL 1 HOUR
            ORDER BY created_at DESC LIMIT 1
        """)
        recent_alert = cur.fetchone()
        if recent_alert:
            print("Recent alert already exists. Duplicate alert skipped.")
        else:
            message = f"High incident volume detected: {count} ERROR/CRITICAL incidents in the last 24 hours."
            cur.execute("""
                INSERT INTO alerts (alert_message, error_count)
                VALUES (%s, %s)
            """, (message[:255], count))
            conn.commit()
            print("Alert created successfully.")
    else:
        print(f"System operating normally. Threshold: {threshold}")
    cur.close()
    conn.close()

if __name__ == "__main__":
    try:
        detect()
    except Error as exc:
        print("MySQL error:", exc)
