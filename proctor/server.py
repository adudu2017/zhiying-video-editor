"""Loopback-only local proctoring prototype. No cloud calls or production auth."""
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from .engine import RULES, MODEL, advance, camera_observation, audio_observation

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv('PROCTOR_DATA', str(ROOT.parent / 'data' / 'proctor'))).resolve()
DATA.mkdir(parents=True, exist_ok=True)
LOCK = threading.RLock()
TOKEN = secrets.token_urlsafe(32)
@asynccontextmanager
async def lifespan(app):
    stop = threading.Event()
    def monitor():
        while not stop.wait(3):
            with connect() as c:
                ids = [r[0] for r in c.execute("SELECT id FROM attempts WHERE status='running' AND mode='real'")]
            for aid in ids:
                try:
                    health_check(aid)
                except HTTPException:
                    pass
    worker = threading.Thread(target=monitor, daemon=True)
    worker.start()
    yield
    stop.set();worker.join(timeout=4)

app = FastAPI(title='知映本地监考', lifespan=lifespan, docs_url=None, redoc_url=None)

def connect():
    c = sqlite3.connect(DATA / 'proctor.sqlite3', timeout=20)
    c.row_factory = sqlite3.Row
    return c

with connect() as c:
    c.executescript('''
    CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY, name TEXT, mode TEXT, status TEXT, started REAL, elapsed INTEGER, state TEXT, latest TEXT, policy TEXT);
    CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, attempt TEXT, kind TEXT, start INTEGER, end INTEGER, status TEXT, note TEXT, detail TEXT, evidence TEXT, created INTEGER);
    CREATE TABLE IF NOT EXISTS recordings(attempt TEXT, track TEXT, mime TEXT, next_seq INTEGER, bytes INTEGER, complete INTEGER, start_offset INTEGER, PRIMARY KEY(attempt,track));
    CREATE TABLE IF NOT EXISTS chunks(attempt TEXT, track TEXT, seq INTEGER, hash TEXT, PRIMARY KEY(attempt,track,seq));
    CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY, event TEXT, status TEXT, note TEXT, at REAL);
    ''')
    # A process restart is an explicit coverage break, never silently resume recording.
    c.execute("UPDATE attempts SET status='interrupted' WHERE status='running'")
    c.execute("UPDATE events SET end=(SELECT elapsed FROM attempts WHERE attempts.id=events.attempt), detail='服务重启，监考中断' WHERE end IS NULL")

@app.middleware('http')
async def local_boundary(request, call_next):
    host = request.url.hostname
    if host not in ('127.0.0.1', 'localhost', 'testserver'):
        return JSONResponse({'detail': '仅允许本机访问'}, status_code=403)
    if request.method not in ('GET', 'HEAD'):
        origin = request.headers.get('origin')
        if origin and origin != str(request.base_url).rstrip('/'):
            return JSONResponse({'detail': '请求来源不匹配'}, status_code=403)
        if request.headers.get('x-proctor-token') != TOKEN:
            return JSONResponse({'detail': '本地请求令牌无效，请刷新页面'}, status_code=403)
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"
    return response

class NewAttempt(BaseModel):
    name: str = Field(default='本地体验考生', min_length=1, max_length=80)
    mode: Literal['real', 'simulation'] = 'real'
    consent: bool = False

class Telemetry(BaseModel):
    hidden: bool
    camera: bool
    mic: bool
    screen: bool

class Review(BaseModel):
    status: Literal['正常行为', '技术故障', '证据不足', '违反考试规则']
    note: str = Field(min_length=2, max_length=2000)

def get_attempt(c, aid):
    a = c.execute('SELECT * FROM attempts WHERE id=?', (aid,)).fetchone()
    if not a:
        raise HTTPException(404, '考试会话不存在')
    return dict(a)

def ensure_running(c, aid, real=False):
    a = get_attempt(c, aid)
    if a['status'] != 'running':
        raise HTTPException(409, '会话已结束')
    if real and a['mode'] != 'real':
        raise HTTPException(409, '模拟会话不可上传真实媒体')
    return a

def start_attempt(name, mode):
    aid = secrets.token_hex(12)
    with LOCK, connect() as c:
        if c.execute("SELECT COUNT(*) FROM attempts WHERE status='running' AND mode='real'").fetchone()[0] and mode == 'real':
            raise HTTPException(409, '已有真实采集会话，请先在管理端结束该会话')
        c.execute('INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?)', (aid, name, mode, 'running', time.time(), 0, '{}', '{}', json.dumps({k: v[2] for k,v in RULES.items()})))
    return aid

def observe(aid, channel, value, frame=None, simulation_ms=None):
    with LOCK, connect() as c:
        a = ensure_running(c, aid)
        now = max(a['elapsed'], round((time.time()-a['started'])*1000)) if simulation_ms is None else simulation_ms
        states, latest = json.loads(a['state']), json.loads(a['latest'])
        latest[channel] = {'at': now, **value}
        transitions = advance(states, channel, value, now, json.loads(a['policy']))
        for action, key, at, detail in transitions:
            if action == 'open':
                eid = secrets.token_hex(12)
                evidence = ''
                if frame:
                    folder = DATA / aid
                    folder.mkdir(exist_ok=True)
                    evidence = eid + '.jpg'
                    (folder / evidence).write_bytes(frame)
                c.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?)', (eid, aid, key, at, None, '待复核', '', detail, evidence, now))
            else:
                c.execute('UPDATE events SET end=?,detail=? WHERE attempt=? AND kind=? AND end IS NULL', (at, detail, aid, key))
        c.execute('UPDATE attempts SET elapsed=?,state=?,latest=? WHERE id=?', (now, json.dumps(states), json.dumps(latest), aid))
        progress = {k: {'duration_ms': now-s['since'] if s['since'] is not None else 0,
                        'threshold_ms': json.loads(a['policy']).get(k, RULES[k][2]), 'open': s['open']}
                    for k,s in states.items() if RULES[k][1]==channel}
        return {'observation': value, 'elapsed': now, 'transitions': len(transitions), 'rule_progress':progress}

def health_check(aid):
    with LOCK, connect() as c:
        a = get_attempt(c, aid)
    if a['status'] != 'running' or a['mode'] != 'real':
        return
    latest = json.loads(a['latest']); now = int((time.time()-a['started'])*1000)
    observe(aid, 'health', {
        'connection_lost': now-latest.get('telemetry', {}).get('at', 0)>15000,
        'camera_analysis_lost': now-latest.get('camera', {}).get('at', 0)>12000,
        'audio_analysis_lost': now-latest.get('audio', {}).get('at', 0)>12000,
    })

def finish_attempt(aid):
    with LOCK, connect() as c:
        a = get_attempt(c, aid)
        elapsed = a['elapsed'] if a['mode']=='simulation' or a['status']!='running' else max(a['elapsed'], int((time.time()-a['started'])*1000))
        c.execute("UPDATE attempts SET status='finished', elapsed=? WHERE id=?", (elapsed, aid))
        c.execute("UPDATE events SET end=?,detail='会话结束；不表示行为已恢复' WHERE attempt=? AND end IS NULL", (elapsed, aid))
    return {'status': 'finished'}

@app.get('/api/bootstrap')
def bootstrap():
    return {'token': TOKEN, 'rules': {k:{'label':v[0], 'channel':v[1], 'duration_ms':v[2], 'category':v[3]} for k,v in RULES.items()}, 'model_ready': MODEL.exists(), 'storage': str(DATA), 'local_only': True}

@app.get('/healthz')
def health():
    return {'status':'ok', 'mode':'local-proctor', 'model_ready':MODEL.exists()}

@app.post('/api/attempts')
def create_attempt(body: NewAttempt):
    if body.mode=='real' and not body.consent:
        raise HTTPException(400, '需要确认本地采集与保存说明')
    return {'id': start_attempt(body.name, body.mode)}

@app.get('/api/attempts')
def list_attempts():
    with connect() as c:
        ids = [r[0] for r in c.execute("SELECT id FROM attempts WHERE status='running'")]
    for aid in ids:
        health_check(aid)
    with connect() as c:
        return [dict(r) for r in c.execute('SELECT a.id,a.name,a.mode,a.status,a.started,a.elapsed,COUNT(e.id) AS events,SUM(CASE WHEN e.status=\'待复核\' THEN 1 ELSE 0 END) AS pending FROM attempts a LEFT JOIN events e ON a.id=e.attempt GROUP BY a.id ORDER BY a.started DESC')]

@app.get('/api/attempts/{aid}')
def detail(aid: str):
    health_check(aid)
    with connect() as c:
        a = get_attempt(c, aid)
        for field in ['state','latest','policy']:
            a[field] = json.loads(a[field])
        a['events'] = [dict(e) for e in c.execute('SELECT * FROM events WHERE attempt=? ORDER BY start', (aid,))]
        a['recordings'] = [dict(r) for r in c.execute('SELECT * FROM recordings WHERE attempt=?', (aid,))]
        a['reviews'] = [dict(r) for r in c.execute('SELECT r.* FROM reviews r JOIN events e ON e.id=r.event WHERE e.attempt=? ORDER BY r.at', (aid,))]
        return a

async def limited_body(request, limit):
    out = bytearray()
    async for chunk in request.stream():
        out.extend(chunk)
        if len(out)>limit:
            raise HTTPException(413, '上传数据过大')
    return bytes(out)

@app.post('/api/attempts/{aid}/camera')
async def camera(aid: str, request: Request):
    with connect() as c:
        ensure_running(c, aid, True)
    raw = await limited_body(request, 2_000_000)
    try:
        value = await run_in_threadpool(camera_observation, raw)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return observe(aid, 'camera', value, raw)

@app.post('/api/attempts/{aid}/audio')
async def audio(aid: str, request: Request):
    with connect() as c:
        ensure_running(c, aid, True)
    raw = await limited_body(request, 32000)
    try:
        value = audio_observation(raw)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return observe(aid, 'audio', value)

@app.post('/api/attempts/{aid}/telemetry')
def telemetry(aid: str, body: Telemetry):
    with connect() as c:
        ensure_running(c, aid, True)
    return observe(aid, 'telemetry', body.model_dump())

@app.post('/api/attempts/{aid}/finish')
def finish(aid: str):
    return finish_attempt(aid)

@app.post('/api/events/{eid}/review')
def review(eid: str, body: Review):
    with LOCK, connect() as c:
        if not c.execute('SELECT id FROM events WHERE id=?', (eid,)).fetchone():
            raise HTTPException(404, '事件不存在')
        c.execute('UPDATE events SET status=?,note=? WHERE id=?', (body.status, body.note, eid))
        c.execute('INSERT INTO reviews(event,status,note,at) VALUES(?,?,?,?)', (eid, body.status, body.note, time.time()))
    return {'ok':True}

@app.post('/api/attempts/{aid}/recordings/{track}/chunks/{seq}')
async def recording(aid: str, track: Literal['camera','screen'], seq: int, request: Request, start_offset: int=0):
    if seq<0 or start_offset<0:
        raise HTTPException(400, '无效序号或时间')
    raw = await limited_body(request, 16*1024*1024)
    mime = request.headers.get('content-type','').split(';')[0]
    if mime not in ('video/webm','video/mp4') or not raw:
        raise HTTPException(400, '不支持的录像类型或空数据')
    digest = hashlib.sha256(raw).hexdigest()
    with LOCK, connect() as c:
        ensure_running(c, aid, True)
        previous = c.execute('SELECT hash FROM chunks WHERE attempt=? AND track=? AND seq=?', (aid,track,seq)).fetchone()
        if previous:
            if previous[0]!=digest:
                raise HTTPException(409, '重复序号的内容不一致')
            return {'ok':True,'duplicate':True}
        row = c.execute('SELECT * FROM recordings WHERE attempt=? AND track=?', (aid,track)).fetchone()
        if seq != (row['next_seq'] if row else 0) or (row and (row['mime']!=mime or row['complete'])):
            raise HTTPException(409, '录像块必须按顺序上传，且格式保持一致')
        if row and row['bytes']+len(raw)>2*1024**3:
            raise HTTPException(413, '单轨录像达到本地原型 2GB 上限')
        folder = DATA / aid;folder.mkdir(exist_ok=True)
        target = folder / (track+'.media')
        # Correct an interrupted append using the last committed byte offset.
        with target.open('r+b' if target.exists() else 'w+b') as f:
            f.truncate(row['bytes'] if row else 0);f.seek(0,2);f.write(raw)
        c.execute('INSERT INTO recordings VALUES(?,?,?,?,?,?,?) ON CONFLICT(attempt,track) DO UPDATE SET next_seq=excluded.next_seq,bytes=excluded.bytes', (aid,track,mime,seq+1,(row['bytes'] if row else 0)+len(raw),0,start_offset))
        c.execute('INSERT INTO chunks VALUES(?,?,?,?)', (aid,track,seq,digest))
    return {'ok':True,'sha256':digest}

@app.post('/api/attempts/{aid}/recordings/{track}/complete')
def complete(aid: str, track: Literal['camera','screen'], expected_chunks: int):
    with LOCK, connect() as c:
        ensure_running(c, aid, True)
        r = c.execute('SELECT * FROM recordings WHERE attempt=? AND track=?',(aid,track)).fetchone()
        if not r or r['next_seq']!=expected_chunks:
            raise HTTPException(409,'录像块尚未完整上传')
        c.execute('UPDATE recordings SET complete=1 WHERE attempt=? AND track=?',(aid,track))
    return {'ok':True}

@app.get('/api/attempts/{aid}/media/{track}')
def media(aid: str, track: Literal['camera','screen']):
    with connect() as c:
        get_attempt(c, aid)
        r = c.execute('SELECT * FROM recordings WHERE attempt=? AND track=?',(aid,track)).fetchone()
    if not r:
        raise HTTPException(404,'尚无录像')
    return FileResponse(DATA/aid/(track+'.media'), media_type=r['mime'])

@app.get('/api/events/{eid}/image')
def event_image(eid: str):
    with connect() as c:
        r = c.execute('SELECT attempt,evidence FROM events WHERE id=?',(eid,)).fetchone()
    if not r or not r['evidence']:
        raise HTTPException(404,'该事件无关键帧')
    return FileResponse(DATA/r['attempt']/r['evidence'], media_type='image/jpeg')

@app.post('/api/simulate')
def simulate():
    """Seed deterministic facts through the production rule pipeline; never pretend inference."""
    aid = start_attempt('模拟验证 · 90 秒异常场景', 'simulation')
    for sec in range(91):
        dark = 38<=sec<44
        count = 0 if 5<=sec<18 else 2 if 25<=sec<32 else 1
        observe(aid,'camera',{'face_count':None if dark else count,'brightness':12 if dark else 120,'dark':dark,'boxes':[],'model':'模拟事实输入'},simulation_ms=sec*1000)
        observe(aid,'audio',{'speech':48<=sec<61,'speech_ratio':.9 if 48<=sec<61 else 0,'model':'模拟事实输入'},simulation_ms=sec*1000)
        observe(aid,'telemetry',{'hidden':65<=sec<73,'camera':True,'mic':True,'screen':not 77<=sec<82},simulation_ms=sec*1000)
    finish_attempt(aid)
    return {'id':aid,'expected_events':6,'note':'合成观察值验证规则；不代表模型识别准确率，不包含真实录像'}

app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')

@app.get('/')
def index():
    return FileResponse(ROOT/'static'/'index.html')
