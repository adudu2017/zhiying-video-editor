import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from .core import db, init_db, password_ok, capabilities, video_row, save_segments, enqueue, audit, data_dir
from . import storage, ai
from .worker import start_worker


@asynccontextmanager
async def lifespan(app):
    init_db()
    stop = thread = None
    if os.getenv('WORKER_ENABLED', 'true') == 'true':
        stop, thread = start_worker()
    yield
    if stop:
        stop.set()
        thread.join(timeout=3)


app = FastAPI(title='知映 · 企业视频知识平台', lifespan=lifespan, docs_url=None, redoc_url=None)
STATIC = Path(__file__).parent / 'static'


@app.middleware('http')
async def protect(request, call_next):
    path = request.url.path
    public = path in ('/', '/api/login', '/healthz') or path.startswith('/static/')
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        origin = request.headers.get('origin')
        allowed = os.getenv('APP_ORIGIN', '').rstrip('/') or str(request.base_url).rstrip('/')
        if request.headers.get('x-requested-with') != 'video-platform' or (origin and origin != allowed):
            return JSONResponse({'detail': '请求来源校验失败'}, status_code=403)
    if path.startswith('/api/') and not public:
        cookie = request.cookies.get('vp_session', '')
        digest = hashlib.sha256(cookie.encode()).hexdigest()
        with db() as c:
            session = c.execute('SELECT expires FROM sessions WHERE token=?', (digest,)).fetchone()
        if not session or session[0] < time.time():
            return JSONResponse({'detail': '请先登录'}, status_code=401)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"
    if path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    return response


@app.exception_handler(ai.AIError)
async def ai_error(request, exc):
    return JSONResponse({'detail': str(exc)}, status_code=503)


@app.get('/healthz')
def health():
    with db() as c:
        c.execute('SELECT 1')
    return {'status': 'ok'}


@app.get('/')
def index():
    return FileResponse(STATIC / 'index.html')


class Login(BaseModel):
    password: str = Field(min_length=1, max_length=1024)


@app.post('/api/login')
def login(body: Login, request: Request, response: Response):
    encoded = os.getenv('ADMIN_PASSWORD_HASH', '')
    if not encoded:
        raise HTTPException(503, '管理员密码尚未初始化，请运行部署初始化命令')
    ip = request.client.host if request.client else 'unknown'
    now = time.time()
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM login_attempts WHERE ip=?', (ip,)).fetchone()
        if row and row['since'] > now-900 and row['attempts'] >= 10:
            raise HTTPException(429, '登录尝试过多，请15分钟后再试')
        if not row or row['since'] < now-900:
            c.execute('INSERT OR REPLACE INTO login_attempts VALUES(?,?,?)', (ip, 1, now))
        else:
            c.execute('UPDATE login_attempts SET attempts=attempts+1 WHERE ip=?', (ip,))
    if not password_ok(body.password, encoded):
        raise HTTPException(401, '密码不正确')
    token = secrets.token_urlsafe(32)
    with db() as c:
        c.execute('DELETE FROM login_attempts WHERE ip=?', (ip,))
        c.execute('DELETE FROM sessions WHERE expires<?', (now,))
        c.execute('INSERT INTO sessions VALUES(?,?)', (hashlib.sha256(token.encode()).hexdigest(), now+28800))
    response.set_cookie('vp_session', token, httponly=True, samesite='strict', secure=os.getenv('COOKIE_SECURE','true')=='true', max_age=28800)
    audit('login')
    return {'ok': True}


@app.post('/api/logout')
def logout(request: Request, response: Response):
    with db() as c:
        c.execute('DELETE FROM sessions WHERE token=?', (hashlib.sha256(request.cookies.get('vp_session','').encode()).hexdigest(),))
    response.delete_cookie('vp_session')
    return {'ok': True}


@app.get('/api/status')
def status():
    result = capabilities()
    with db() as c:
        result['video_count'] = c.execute("SELECT count(*) FROM videos WHERE status!='uploading' AND withdrawn=0").fetchone()[0]
        result['segment_count'] = c.execute('SELECT count(*) FROM segments s JOIN videos v ON v.id=s.video_id WHERE v.withdrawn=0').fetchone()[0]
        result['storage_bytes'] = c.execute('SELECT coalesce(sum(size),0) FROM videos').fetchone()[0]
        result['active_jobs'] = c.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
    return result


def require_video(video_id):
    row = video_row(video_id)
    if not row:
        raise HTTPException(404, '视频不存在')
    return row


def public_video(row):
    result = dict(row)
    result.pop('object_key', None)
    result['chapters'] = json.loads(result['chapters'])
    return result


@app.get('/api/videos')
def videos():
    with db() as c:
        rows = c.execute("SELECT v.*, (SELECT count(*) FROM segments s WHERE s.video_id=v.id) AS segment_count FROM videos v WHERE status!='uploading' AND withdrawn=0 AND (expires IS NULL OR expires>?) ORDER BY created DESC",(time.time(),)).fetchall()
    return [public_video(r) for r in rows]


@app.get('/api/videos/{video_id}')
def detail(video_id: str):
    result = public_video(require_video(video_id))
    with db() as c:
        result['segments'] = [dict(r) for r in c.execute('SELECT id,start_ms,end_ms,text FROM segments WHERE video_id=? ORDER BY start_ms', (video_id,))]
    return result


def probe(path):
    try:
        p = subprocess.run(['ffprobe','-v','error','-show_format','-show_streams','-of','json',str(path)], capture_output=True, timeout=30, check=True)
        meta = json.loads(p.stdout)
        streams = meta.get('streams', [])
        if not any(s.get('codec_type')=='video' and s.get('codec_name')=='h264' for s in streams):
            raise ValueError()
        if any(s.get('codec_type')=='audio' and s.get('codec_name') not in ('aac','mp3') for s in streams):
            raise ValueError()
        duration = float(meta['format']['duration'])
        if not 0 < duration <= 18000:
            raise ValueError()
        return duration
    except FileNotFoundError:
        raise HTTPException(503, '服务器尚未安装 ffmpeg/ffprobe') from None
    except (subprocess.SubprocessError, ValueError, KeyError):
        raise HTTPException(422, '请上传5小时以内的 H.264 编码 MP4，音轨使用 AAC 或 MP3') from None


@app.post('/api/videos')
async def upload(request: Request, title: str, filename: str, category: str = '通用培训'):
    title = title.strip()
    if not title or len(title)>160 or len(category)>40 or len(filename)>240 or Path(filename).suffix.lower()!='.mp4':
        raise HTTPException(422, '请填写标题并上传 MP4 文件')
    if capabilities()['storage'] == 'cos' and not capabilities()['cos_ready']:
        raise HTTPException(503, 'COS 尚未配置，不能上传视频')
    max_size = int(os.getenv('MAX_UPLOAD_MB','1024'))*1024*1024
    temp_dir = data_dir() / 'tmp'
    temp_dir.mkdir(exist_ok=True)
    fd, path = tempfile.mkstemp(suffix='.mp4', dir=str(temp_dir))
    total = 0
    video_id = secrets.token_hex(12)
    key = os.getenv('COS_PREFIX','video-platform').strip('/') + '/originals/' + video_id + '.mp4'
    try:
        with os.fdopen(fd, 'wb') as f:
            async for block in request.stream():
                total += len(block)
                if total>max_size:
                    raise HTTPException(413, '文件超过上传上限')
                await run_in_threadpool(f.write, block)
        duration = await run_in_threadpool(probe, path)
        with db() as c:
            c.execute('INSERT INTO videos(id,title,category,filename,object_key,size,status,created,duration) VALUES(?,?,?,?,?,?,?,?,?)',
                      (video_id,title,category,Path(filename).name,key,total,'uploading',time.time(),duration))
        try:
            await run_in_threadpool(storage.put_file, key, path)
        except Exception:
            with db() as c:
                c.execute("UPDATE videos SET status='upload_failed' WHERE id=?", (video_id,))
            raise HTTPException(502, '对象存储写入失败，请检查桶名、地域和权限') from None
        with db() as c:
            c.execute("UPDATE videos SET status='uploaded' WHERE id=?", (video_id,))
        audit('upload', video_id)
        return {'id': video_id}
    finally:
        Path(path).unlink(missing_ok=True)


def byte_range(header, size):
    if not header:
        return 0, size-1, False
    match = re.fullmatch(r'bytes=(\d*)-(\d*)', header)
    if not match or not any(match.groups()):
        raise ValueError()
    a,b = match.groups()
    if not a:
        if int(b)<=0:
            raise ValueError()
        start,end = max(0,size-int(b)),size-1
    else:
        start,end = int(a), min(size-1,int(b)) if b else size-1
    if not 0<=start<=end<size:
        raise ValueError()
    return start,end,True


@app.get('/api/videos/{video_id}/media')
def media(video_id: str, request: Request):
    row = require_video(video_id)
    if row['status'] in ('uploading', 'upload_failed'):
        raise HTTPException(409, '视频尚未完成上传')
    try:
        start,end,partial = byte_range(request.headers.get('range'), row['size'])
    except ValueError:
        raise HTTPException(416, 'Range 不可用', headers={'Content-Range': f"bytes */{row['size']}"})
    headers = {'Accept-Ranges':'bytes','Content-Length': str(end-start+1), 'Content-Disposition':'inline'}
    if partial:
        headers['Content-Range'] = f"bytes {start}-{end}/{row['size']}"
    return StreamingResponse(storage.read_stream(row['object_key'],start,end,row.get('storage_backend')), media_type='video/mp4', status_code=206 if partial else 200, headers=headers)


class Segment(BaseModel):
    start_ms: int = Field(ge=0, le=18000000)
    end_ms: int = Field(gt=0, le=18000000)
    text: str = Field(min_length=1,max_length=4000)


class Transcript(BaseModel):
    segments: list[Segment] = Field(min_length=1,max_length=20000)


@app.put('/api/videos/{video_id}/transcript')
def transcript(video_id: str, body: Transcript):
    video = require_video(video_id)
    rows = [r.model_dump() for r in body.segments]
    if any(r['end_ms']<=r['start_ms'] or (video['duration'] and r['end_ms']>video['duration']*1000+1000) for r in rows):
        raise HTTPException(422, '字幕时间范围无效或超过视频时长')
    with db() as c:
        active = c.execute("SELECT 1 FROM jobs WHERE video_id=? AND status IN ('queued','running')", (video_id,)).fetchone()
    if active:
        raise HTTPException(409, '请等待当前任务完成后再修改字幕')
    save_segments(video_id, sorted(rows, key=lambda r:r['start_ms']))
    audit('update_transcript',video_id)
    return {'ok':True}


@app.get('/api/videos/{video_id}/subtitles')
def subtitles(video_id: str):
    require_video(video_id)
    def stamp(ms):
        h,rem = divmod(ms,3600000)
        m,rem = divmod(rem,60000)
        s,frac = divmod(rem,1000)
        return f'{h:02}:{m:02}:{s:02}.{frac:03}'
    with db() as c:
        rows = c.execute('SELECT * FROM segments WHERE video_id=? ORDER BY start_ms',(video_id,)).fetchall()
    text='WEBVTT\n\n'+'\n\n'.join(f"{stamp(r['start_ms'])} --> {stamp(r['end_ms'])}\n{r['text'].replace('<','&lt;').replace('>','&gt;')}" for r in rows)
    return Response(text,media_type='text/vtt')


class Job(BaseModel):
    kind: str


@app.post('/api/videos/{video_id}/jobs')
def job(video_id: str, body: Job):
    video = require_video(video_id)
    if video['status'] in ('uploading', 'upload_failed'):
        raise HTTPException(409, '请先完成视频上传')
    mapping={'transcribe':'asr','summarize':'llm','index':'semantic_search'}
    if body.kind not in mapping:
        raise HTTPException(422,'未知任务类型')
    if not capabilities()[mapping[body.kind]]:
        raise HTTPException(503,'对应的 AI 服务尚未配置或启用')
    try:
        job_id = enqueue(video_id,body.kind)
    except ValueError as e:
        raise HTTPException(409,str(e))
    audit(body.kind,video_id)
    return {'id':job_id}


@app.get('/api/jobs')
def jobs():
    with db() as c:
        rows=c.execute('SELECT j.id,j.video_id,j.kind,j.status,j.stage,j.created,j.updated,j.error,v.title FROM jobs j JOIN videos v ON v.id=j.video_id ORDER BY j.created DESC LIMIT 100').fetchall()
    return [dict(r) for r in rows]


@app.get('/api/search')
def search(q: str, video_id: Optional[str]=None):
    if not 1<=len(q.strip())<=500:
        raise HTTPException(422,'搜索词长度需为1到500字符')
    rows,warnings=ai.retrieve(q,video_id)
    return {'results':rows,'warnings':warnings}


class Question(BaseModel):
    question: str=Field(min_length=1,max_length=1000)
    video_id: Optional[str]=None


@app.post('/api/ask')
def ask(body: Question):
    if body.video_id:
        require_video(body.video_id)
    audit('ask',body.video_id or 'library')
    return ai.answer(body.question,body.video_id)


app.mount('/static',StaticFiles(directory=STATIC),name='static')
