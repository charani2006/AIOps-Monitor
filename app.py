import os
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
import mysql.connector
from mysql.connector import Error

load_dotenv()
app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'change-this-secret-key')


def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv('DB_HOST', 'localhost'), user=os.getenv('DB_USER', 'root'),
        password=os.getenv('DB_PASSWORD', ''), database=os.getenv('DB_NAME', 'aiops_monitor'),
        port=int(os.getenv('DB_PORT', '3306')))


def ensure_support_tables():
    """Additive-only setup. Never drops, truncates, or alters existing user tables."""
    conn = get_db_connection(); cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INT AUTO_INCREMENT PRIMARY KEY, username VARCHAR(100) NOT NULL UNIQUE,
        email VARCHAR(150) NOT NULL UNIQUE, password_hash VARCHAR(255) NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS monitored_systems (
        system_id BIGINT AUTO_INCREMENT PRIMARY KEY, system_name VARCHAR(150) NOT NULL UNIQUE,
        operating_system VARCHAR(100) NOT NULL DEFAULT 'Unknown', last_seen DATETIME NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    cur.execute('''CREATE TABLE IF NOT EXISTS agent_logs (
        log_id BIGINT AUTO_INCREMENT PRIMARY KEY, system_name VARCHAR(150) NOT NULL,
        operating_system VARCHAR(100) NOT NULL DEFAULT 'Unknown', log_level VARCHAR(20) NOT NULL,
        message TEXT NOT NULL, event_time DATETIME NOT NULL, received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_agent_time(event_time), INDEX idx_agent_system(system_name))''')
    cur.execute('''CREATE TABLE IF NOT EXISTS monitor_settings (
        setting_id TINYINT PRIMARY KEY, alert_threshold INT NOT NULL DEFAULT 5,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP)''')
    cur.execute('INSERT IGNORE INTO monitor_settings (setting_id, alert_threshold) VALUES (1, 5)')
    conn.commit(); cur.close(); conn.close()


def get_threshold():
    conn = get_db_connection(); cur = conn.cursor()
    cur.execute('SELECT alert_threshold FROM monitor_settings WHERE setting_id=1')
    row = cur.fetchone(); cur.close(); conn.close()
    return int(row[0]) if row else 5


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session: return redirect(url_for('login'))
        return fn(*args, **kwargs)
    return wrapper


def fetch_one(query, params=()):
    conn=get_db_connection(); cur=conn.cursor(dictionary=True); cur.execute(query,params)
    result=cur.fetchone(); cur.close(); conn.close(); return result


def fetch_all(query, params=()):
    conn=get_db_connection(); cur=conn.cursor(dictionary=True); cur.execute(query,params)
    result=cur.fetchall(); cur.close(); conn.close(); return result


@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        username=request.form.get('username','').strip(); email=request.form.get('email','').strip().lower(); password=request.form.get('password','')
        if not username or not email or len(password)<6:
            flash('Enter all details. Password must contain at least 6 characters.','error'); return render_template('register.html')
        try:
            ensure_support_tables(); conn=get_db_connection(); cur=conn.cursor()
            cur.execute('INSERT INTO users (username,email,password_hash) VALUES (%s,%s,%s)',(username,email,generate_password_hash(password)))
            conn.commit(); cur.close(); conn.close(); flash('Account created. Please log in.','success'); return redirect(url_for('login'))
        except Error as exc:
            app.logger.error('Registration database error: %s',exc); flash('Could not create account. Username/email may already exist.','error')
    return render_template('register.html')


@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email=request.form.get('email','').strip().lower(); password=request.form.get('password','')
        try:
            ensure_support_tables(); user=fetch_one('SELECT user_id,username,email,password_hash FROM users WHERE email=%s',(email,))
            if user and check_password_hash(user['password_hash'],password):
                session['user_id']=user['user_id']; session['username']=user['username']; return redirect(url_for('dashboard'))
            flash('Invalid email or password.','error')
        except Error as exc:
            app.logger.error('Login database error: %s',exc); flash('Database connection failed. Check .env settings.','error')
    return render_template('login.html')


@app.route('/logout')
def logout(): session.clear(); return redirect(url_for('login'))


@app.route('/')
@login_required
def dashboard():
    try:
        stats=fetch_one("SELECT COUNT(*) total_incidents, COALESCE(SUM(log_level='ERROR'),0) errors, COALESCE(SUM(log_level='WARNING'),0) warnings, COALESCE(SUM(log_level='CRITICAL'),0) criticals FROM incidents") or {}
        alert_data=fetch_one('SELECT COUNT(*) total_alerts FROM alerts') or {}
        incidents=fetch_all('SELECT log_level,message,incident_time,status FROM incidents ORDER BY incident_time DESC LIMIT 8')
        systems=fetch_all('SELECT system_name,operating_system,last_seen FROM monitored_systems ORDER BY last_seen DESC')
        agent_logs=fetch_all('SELECT system_name,operating_system,log_level,message,event_time FROM agent_logs ORDER BY event_time DESC LIMIT 10')
        logs_path=os.path.join(app.root_path,'logs','server.log'); latest_logs=[]
        if os.path.exists(logs_path):
            with open(logs_path,'r',encoding='utf-8',errors='replace') as f: latest_logs=f.readlines()[-12:][::-1]
        return render_template('index.html',stats=stats,total_alerts=alert_data.get('total_alerts',0),incidents=incidents,latest_logs=latest_logs,systems=systems,agent_logs=agent_logs,threshold=get_threshold())
    except Error as exc:
        app.logger.exception('Dashboard database error'); return render_template('error.html',message=f'Database error: {exc}'),500


@app.route('/alerts', methods=['GET','POST'])
@login_required
def alerts():
    try:
        if request.method=='POST':
            threshold=int(request.form.get('threshold','5'))
            if not 1 <= threshold <= 100000: raise ValueError('Threshold must be between 1 and 100000.')
            conn=get_db_connection(); cur=conn.cursor(); cur.execute('UPDATE monitor_settings SET alert_threshold=%s WHERE setting_id=1',(threshold,)); conn.commit(); cur.close(); conn.close()
            flash(f'Alert threshold updated to {threshold}.','success'); return redirect(url_for('alerts'))
        alert_rows=fetch_all('SELECT alert_id,alert_message,error_count,created_at FROM alerts ORDER BY created_at DESC')
        return render_template('alerts.html',alerts=alert_rows,threshold=get_threshold())
    except (Error,ValueError) as exc:
        return render_template('error.html',message=f'Could not update/load alerts: {exc}'),400


@app.route('/analytics')
@login_required
def analytics():
    try:
        by_level=fetch_all('SELECT log_level,COUNT(*) total FROM incidents GROUP BY log_level ORDER BY total DESC')
        daily=fetch_all('SELECT DATE(incident_time) day,COUNT(*) total FROM incidents WHERE incident_time >= NOW()-INTERVAL 7 DAY GROUP BY DATE(incident_time) ORDER BY day')
        return render_template('analytics.html',by_level=by_level,daily=daily)
    except Error as exc: return render_template('error.html',message=f'Could not load analytics: {exc}'),500


@app.route('/api/v1/logs', methods=['POST'])
def receive_agent_log():
    expected=os.getenv('AGENT_API_TOKEN','')
    supplied=request.headers.get('X-Agent-Token','')
    if not expected or supplied != expected: return jsonify({'status':'error','message':'Unauthorized agent'}),401
    data=request.get_json(silent=True) or {}
    name=str(data.get('system_name','')).strip()[:150]; os_name=str(data.get('operating_system','Unknown')).strip()[:100]
    level=str(data.get('log_level','')).upper().strip(); message=str(data.get('message','')).strip()
    if not name or not message or level not in {'INFO','WARNING','ERROR','CRITICAL','DEBUG'}:
        return jsonify({'status':'error','message':'system_name, message and valid log_level are required'}),400
    try:
        event_time=datetime.fromisoformat(str(data.get('event_time','')).replace('Z','+00:00')).replace(tzinfo=None) if data.get('event_time') else datetime.now()
        conn=get_db_connection(); cur=conn.cursor()
        cur.execute('INSERT INTO monitored_systems(system_name,operating_system,last_seen) VALUES(%s,%s,NOW()) ON DUPLICATE KEY UPDATE operating_system=VALUES(operating_system),last_seen=NOW()',(name,os_name))
        cur.execute('INSERT INTO agent_logs(system_name,operating_system,log_level,message,event_time) VALUES(%s,%s,%s,%s,%s)',(name,os_name,level,message[:4000],event_time))
        # Keep the existing incidents table/dashboard in sync for actionable severities.
        if level in {'WARNING','ERROR','CRITICAL'}:
            cur.execute('INSERT INTO incidents(log_level,message,incident_time,status) VALUES(%s,%s,%s,%s)',(level,f'[{name}] {message}'[:1000],event_time,'Open'))
        conn.commit()
        if level in {'ERROR','CRITICAL'}:
            cur.execute("SELECT COUNT(*) FROM agent_logs WHERE log_level IN ('ERROR','CRITICAL') AND event_time >= NOW()-INTERVAL 24 HOUR")
            count=int(cur.fetchone()[0]); threshold=get_threshold()
            if count >= threshold:
                cur.execute("SELECT alert_id FROM alerts WHERE alert_message LIKE 'Agent error threshold%' AND created_at >= NOW()-INTERVAL 1 HOUR LIMIT 1")
                if not cur.fetchone():
                    cur.execute('INSERT INTO alerts(alert_message,error_count) VALUES(%s,%s)',(f'Agent error threshold reached: {count} errors/critical events in the last 24 hours (limit {threshold}).',count)); conn.commit()
        cur.close(); conn.close()
        return jsonify({'status':'accepted','system_name':name,'stored':True}),201
    except (Error,ValueError) as exc:
        app.logger.exception('Agent log receive failed'); return jsonify({'status':'error','message':'Could not store log; check server configuration'}),500


@app.route('/health')
def health():
    try:
        conn=get_db_connection(); conn.ping(reconnect=True,attempts=1,delay=0); conn.close()
        return {'status':'ok','database':'connected'}
    except Error as exc: return {'status':'error','database':str(exc)},503


if __name__=='__main__':
    try: ensure_support_tables()
    except Error as exc: print('Database setup warning:',exc,'\nCheck DB settings in .env')
    # Bind to LAN so enrolled agents on trusted networks can reach the API.
    app.run(host=os.getenv('APP_HOST','0.0.0.0'),port=int(os.getenv('APP_PORT','5000')),debug=False)
