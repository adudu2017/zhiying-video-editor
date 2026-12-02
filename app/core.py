import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path


def data_dir():
    path = Path(os.getenv('APP_DATA', './data')).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def db():
    conn = sqlite3.connect(str(data_dir() / 'platform.db'), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS login_attempts(ip TEXT PRIMARY KEY, attempts INTEGER, since REAL);
        CREATE TABLE IF NOT EXISTS videos(
          id TEXT PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL,
          filename TEXT NOT NULL, object_key TEXT NOT NULL, size INTEGER DEFAULT 0,
          status TEXT NOT NULL, created REAL NOT NULL, transcript_version INTEGER DEFAULT 0,
          summary TEXT DEFAULT '', chapters TEXT DEFAULT '[]', duration REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS segments(
          id TEXT PRIMARY KEY, video_id TEXT NOT NULL REFERENCES videos(id),
          start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL, text TEXT NOT NULL,
          embedding TEXT, embedding_model TEXT);
        CREATE INDEX IF NOT EXISTS segments_video ON segments(video_id);
        CREATE TABLE IF NOT EXISTS jobs(
          id TEXT PRIMARY KEY, video_id TEXT NOT NULL REFERENCES videos(id),
          kind TEXT NOT NULL, status TEXT NOT NULL, stage TEXT NOT NULL,
          created REAL NOT NULL, updated REAL NOT NULL, remote_id INTEGER,
          error TEXT DEFAULT '', attempts INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS audit(
          id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, action TEXT, resource TEXT);
        ''')
        columns={r[1] for r in c.execute('PRAGMA table_info(videos)')}
        if 'expires' not in columns:c.execute('ALTER TABLE videos ADD COLUMN expires REAL')
        if 'storage_backend' not in columns:c.execute('ALTER TABLE videos ADD COLUMN storage_backend TEXT')
        if 'withdrawn' not in columns:c.execute('ALTER TABLE videos ADD COLUMN withdrawn INTEGER NOT NULL DEFAULT 0')


def audit(action, resource=''):
    with db() as c:
        c.execute('INSERT INTO audit(created,action,resource) VALUES(?,?,?)', (time.time(), action, resource))


def password_hash(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 600000).hex()
    return 'pbkdf2$600000$' + salt + '$' + digest


def password_ok(password, encoded):
    try:
        kind, rounds, salt, digest = encoded.split('$')
        if kind != 'pbkdf2' or not 100000 <= int(rounds) <= 2000000:
            return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), int(rounds)).hex()
        return hmac.compare_digest(actual, digest)
    except (ValueError, TypeError):
        return False


def capabilities():
    cos = bool(os.getenv('COS_BUCKET') and os.getenv('TENCENTCLOUD_SECRET_ID') and os.getenv('TENCENTCLOUD_SECRET_KEY'))
    return {
        'storage': os.getenv('STORAGE_BACKEND', 'cos'), 'cos_ready': cos,
        'asr': cos and os.getenv('ASR_ENABLED') == 'true',
        'llm': bool(os.getenv('LLM_API_KEY') and os.getenv('LLM_MODEL') and os.getenv('LLM_BASE_URL')),
        'semantic_search': bool(os.getenv('EMBEDDING_MODEL') and os.getenv('EMBEDDING_BASE_URL')),
        'max_upload_mb': int(os.getenv('MAX_UPLOAD_MB', '1024')),
    }


def video_row(video_id):
    with db() as c:
        row = c.execute('SELECT * FROM videos WHERE id=? AND withdrawn=0 AND (expires IS NULL OR expires>?)', (video_id,time.time())).fetchone()
    return dict(row) if row else None


def save_segments(video_id, rows):
    # One transaction: no partial index is exposed to queries.
    with db() as c:
        c.execute('DELETE FROM segments WHERE video_id=?', (video_id,))
        for row in rows:
            c.execute('INSERT INTO segments(id,video_id,start_ms,end_ms,text) VALUES(?,?,?,?,?)',
                      (secrets.token_hex(12), video_id, row['start_ms'], row['end_ms'], row['text']))
        c.execute("UPDATE videos SET transcript_version=transcript_version+1,summary='',chapters='[]',status='ready' WHERE id=?", (video_id,))


def enqueue(video_id, kind):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        existing = c.execute("SELECT id FROM jobs WHERE video_id=? AND status IN ('queued','running')", (video_id,)).fetchone()
        if existing:
            raise ValueError('该视频已有处理任务，请等待完成')
        job_id = secrets.token_hex(12)
        now = time.time()
        c.execute('INSERT INTO jobs(id,video_id,kind,status,stage,created,updated) VALUES(?,?,?,?,?,?,?)',
                  (job_id, video_id, kind, 'queued', '等待处理', now, now))
    return job_id
