import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def data_dir():
    p=Path(os.getenv('EDITOR_DATA',str(ROOT.parent/'data/editor'))).resolve()
    p.mkdir(parents=True,exist_ok=True)
    for name in ('assets','renders','work','covers'):
        (p/name).mkdir(exist_ok=True)
    return p


@contextmanager
def db():
    c=sqlite3.connect(data_dir()/'editor.db',timeout=20)
    c.row_factory=sqlite3.Row
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback(); raise
    finally:
        c.close()


def init():
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,name TEXT NOT NULL,path TEXT NOT NULL,
        duration REAL NOT NULL,width INTEGER,height INTEGER,audio INTEGER,video INTEGER,size INTEGER,
        created REAL,expires REAL,transcript TEXT DEFAULT '[]',origin TEXT DEFAULT 'upload');
        CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,body TEXT NOT NULL,revision INTEGER NOT NULL,updated REAL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,kind TEXT NOT NULL,body TEXT NOT NULL,status TEXT NOT NULL,
        progress INTEGER DEFAULT 0,stage TEXT,error TEXT DEFAULT '',result TEXT DEFAULT '{}',created REAL,updated REAL,expires REAL);
        ''')
        job_columns={r[1] for r in c.execute('PRAGMA table_info(jobs)')}
        if 'deleted_at' not in job_columns:c.execute('ALTER TABLE jobs ADD COLUMN deleted_at REAL')
        columns={r[1] for r in c.execute('PRAGMA table_info(assets)')}
        if 'media_kind' not in columns:
            c.execute("ALTER TABLE assets ADD COLUMN media_kind TEXT DEFAULT 'video'")
            c.execute("UPDATE assets SET media_kind='audio' WHERE video=0")
        if 'deleted_at' not in columns:
            c.execute('ALTER TABLE assets ADD COLUMN deleted_at REAL')
        c.executescript('''
        CREATE TABLE IF NOT EXISTS publications(id TEXT PRIMARY KEY,job_id TEXT UNIQUE,video_id TEXT,
        title TEXT,category TEXT,status TEXT,backend TEXT,created REAL,expires REAL,error TEXT DEFAULT '');
        ''')


def uid(): return secrets.token_hex(12)


def asset(aid):
    with db() as c:
        row=c.execute('SELECT * FROM assets WHERE id=?',(aid,)).fetchone()
    if not row: raise ValueError('素材不存在')
    result=dict(row)
    if result.get('deleted_at'): raise ValueError('素材已移入回收站，请先恢复')
    if result['expires'] and result['expires']<=time.time(): raise ValueError('考试素材已超过七天留存期')
    if not Path(result['path']).is_file(): raise ValueError('素材文件缺失，请重新导入')
    result['transcript']=json.loads(result['transcript'])
    return result


def public_asset(a):
    return {k:v for k,v in a.items() if k!='path'}


def update_job(jid,**values):
    values['updated']=time.time()
    with db() as c:
        c.execute('UPDATE jobs SET '+','.join(k+'=?' for k in values)+' WHERE id=?',(*values.values(),jid))


def job(jid):
    with db() as c: row=c.execute('SELECT * FROM jobs WHERE id=?',(jid,)).fetchone()
    if not row: raise ValueError('任务不存在')
    result=dict(row)
    for key in ('body','result'): result[key]=json.loads(result[key])
    return result
