"""Loopback-only bridge. Paired origins get separate, revocable bearer sessions."""
import hashlib
import html
import ipaddress
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from .store import data_dir
from .companion_version import VERSION

PROTOCOL = 1
router = APIRouter()
_lock = threading.RLock()
_code = None
_code_until = 0
_attempts = []
_capabilities = None
_capability_at = 0
_activity = 0
_stopping = False
MEDIA = re.compile(r'^/api/(?:assets|projects|jobs|outputs)/[a-f0-9]{24}/(?:media|cover)$|^/api/platform/assets/[a-f0-9]{24}/media$')


def reset_for_tests():
    global _code, _code_until, _attempts, _capabilities, _capability_at, _activity, _stopping
    _code=None;_code_until=0;_attempts=[];_capabilities=None;_capability_at=0
    _activity=0;_stopping=False


def enabled():return os.getenv('EDITOR_COMPANION')=='1'


def valid_origin(value):
    if not value or len(value)>300:return False
    try:
        u=urlsplit(value)
        return (u.scheme in ('http','https') and bool(u.hostname) and u.path=='' and not u.query
                and not u.fragment and not u.username and not u.password and u.port!=0)
    except ValueError:return False


def state_path():return data_dir()/'companion-sessions.json'


def sessions():
    p=state_path()
    return json.loads(p.read_text('utf-8')) if p.is_file() else {}


def save_sessions(value):
    p=state_path();temp=p.with_suffix('.tmp')
    temp.write_text(json.dumps(value),encoding='utf-8');os.replace(temp,p)


def digest(value):return hashlib.sha256(value.encode()).hexdigest()


def new_code():
    global _code,_code_until
    with _lock:
        _code=f'{secrets.randbelow(1_000_000):06d}';_code_until=time.time()+300
        return _code


def authenticated(request):
    origin=request.headers.get('origin')
    bearer=request.headers.get('authorization','').removeprefix('Bearer ')
    media=request.query_params.get('local_media','') if request.method in ('GET','HEAD') and MEDIA.fullmatch(request.url.path) else ''
    with _lock:
        for site,session in sessions().items():
            if session['expires']<time.time():continue
            if bearer and site==origin and secrets.compare_digest(session['token_hash'],digest(bearer)):
                return site
            if media and (not origin or site==origin) and any(t['expires']>time.time() and secrets.compare_digest(t['hash'],digest(media)) for t in session.get('media',[])):
                return site
    return None


def cors(response,origin):
    if valid_origin(origin):
        response.headers['Access-Control-Allow-Origin']=origin
        response.headers['Vary']='Origin'
        response.headers['Access-Control-Allow-Methods']='GET, HEAD, POST, PUT, DELETE, OPTIONS'
        response.headers['Access-Control-Allow-Headers']='Authorization, Content-Type, X-Editor-Token, Range'
        response.headers['Access-Control-Expose-Headers']='Content-Range, Content-Length, Content-Disposition'
        response.headers['Access-Control-Allow-Private-Network']='true'
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Content-Security-Policy']="default-src 'none'; media-src 'self'; img-src 'self'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    return response


async def guard(request,call_next):
    global _activity
    origin=request.headers.get('origin')
    def error(message,code):return cors(JSONResponse({'detail':message},code),origin)
    try:loopback=ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:loopback=False
    if not loopback or request.url.hostname not in ('127.0.0.1','localhost','::1'):
        return error('本地计算组件只接受本机回环连接',403)
    if origin and not valid_origin(origin):return error('无效的网页来源',403)
    if request.method=='OPTIONS':return cors(Response(status_code=204),origin)
    if request.url.path in ('/connect','/agent/local-reset','/agent/local-stop'):
        same=str(request.base_url).rstrip('/')
        if (origin and origin!=same) or (request.headers.get('sec-fetch-site')=='cross-site' and request.headers.get('sec-fetch-mode')!='navigate'):
            return error('请在本机新标签页中打开连接面板',403)
        if request.method not in ('GET','HEAD') and origin!=same:return error('需要本机面板确认',403)
    elif request.url.path not in ('/agent/health','/agent/pair'):
        site=authenticated(request)
        if not site:return error('本地组件尚未授权或授权已失效，请重新连接',401)
        request.state.companion_origin=site
    activity=request.method not in ('GET','HEAD','OPTIONS') and request.url.path!='/agent/local-stop'
    with _lock:
        if activity and _stopping:return error('助手正在退出，请重新启动后操作',503)
        if activity:_activity+=1
    try:
        response=await call_next(request)
        return cors(response,origin)
    finally:
        if activity:
            with _lock:_activity-=1


@router.get('/agent/health')
def health():
    return {'product':'zhiying-companion','version':VERSION,'protocol':PROTOCOL,'status':'running'}


@router.get('/connect',response_class=HTMLResponse)
def connect():
    code=new_code()
    with _lock: sites=list(sessions())
    listing=''.join('<li>'+html.escape(s)+'</li>' for s in sites) or '<li>暂无已授权网页</li>'
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>知映本地剪辑助手</title>
    <style>body{{font:16px/1.7 "Microsoft YaHei",sans-serif;background:#f5f6fa;color:#202431;margin:0;padding:48px 24px}}main{{max-width:640px;margin:auto;background:white;padding:36px;border-radius:16px}}h1{{font-size:24px}}strong{{display:block;font-size:44px;letter-spacing:12px;color:#c8152d}}button{{background:#c8152d;color:white;border:0;border-radius:8px;padding:12px 20px}}p{{color:#596174}}</style>
    <main><h1>本地剪辑助手已启动</h1><p>回到你信任的知映网页，输入下方连接码。连接后，该网页可访问本机助手中的素材、草稿和成片，并提交计算任务。</p>
    <strong id="pair-code">{code}</strong><p>连接码 5 分钟内有效，仅使用一次。请勿向其他网站或他人提供。</p>
    <h2>已授权的网页</h2><ul>{listing}</ul>
    <form method="post" action="/agent/local-reset"><button>撤销全部网页授权</button></form>
    <form method="post" action="/agent/local-stop"><button style="margin-top:12px;background:#596174">退出助手（有任务时不可退出）</button></form>
    <p>版本 {VERSION} · 关闭此标签页不会停止助手。升级、卸载请使用 Windows 应用管理；素材与草稿独立保存在用户数据目录。</p></main></html>'''


@router.post('/agent/local-reset',response_class=HTMLResponse)
def reset_authorizations():
    with _lock:save_sessions({})
    return '<meta charset="utf-8"><p>全部网页授权已撤销。</p><a href="/connect">返回连接面板</a>'


@router.post('/agent/local-stop')
def stop(request:Request):
    global _stopping
    from .store import db
    with _lock:
        if _activity:raise HTTPException(409,'有导入、发布或检测请求正在执行，请稍后再退出 / 升级')
        with db() as c:
            if c.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running')").fetchone():raise HTTPException(409,'有计算任务正在执行，请完成或取消后再退出 / 升级')
        callback=getattr(request.app.state,'companion_shutdown',None)
        if callback is None:raise HTTPException(409,'请在启动助手的终端停止开发服务')
        _stopping=True
    threading.Timer(.5,callback).start()
    return {'ok':True,'message':'助手正在退出；已保存的数据保留'}


class Pair(BaseModel):code:str=Field(pattern=r'^\d{6}$')


@router.post('/agent/pair')
def pair(body:Pair,request:Request):
    global _code
    origin=request.headers.get('origin','')
    if not valid_origin(origin):raise HTTPException(403,'请从知映网页发起连接')
    with _lock:
        now=time.time();_attempts[:]=[t for t in _attempts if t>now-60]
        if len(_attempts)>=8:raise HTTPException(429,'尝试次数过多，请一分钟后重试')
        _attempts.append(now)
        if not _code or now>_code_until or not secrets.compare_digest(body.code,_code):
            raise HTTPException(403,'连接码无效或已过期，请重新打开本地连接面板')
        _code=None
        token=secrets.token_urlsafe(32);media=secrets.token_urlsafe(32)
        values=sessions()
        values[origin]={'token_hash':digest(token),'expires':now+30*86400,'media':[{'hash':digest(media),'expires':now+86400}]}
        save_sessions(values)
    return {'token':token,'media_token':media,'expires':now+30*86400}


class SessionRefresh(BaseModel):
    media_token:str=Field(default='',max_length=200)


@router.post('/agent/session')
def session(request:Request,body:SessionRefresh|None=None):
    now=time.time();media=body.media_token if body else ''
    with _lock:
        values=sessions();value=values.get(request.state.companion_origin)
        # A concurrent explicit revoke must never be undone by renewal.
        bearer=request.headers.get('authorization','').removeprefix('Bearer ')
        if not value or value['expires']<=now or not secrets.compare_digest(value['token_hash'],digest(bearer)):
            raise HTTPException(401,'授权已失效，请重新连接')
        tickets=[t for t in value.get('media',[]) if t['expires']>now]
        ticket=next((t for t in tickets if media and secrets.compare_digest(t['hash'],digest(media))),None)
        if ticket is None:
            media=secrets.token_urlsafe(32);ticket={'hash':digest(media),'expires':now+86400};tickets=tickets[-49:]+[ticket]
        ticket['expires']=now+86400
        value['media']=tickets;value['expires']=now+30*86400
        save_sessions(values)
    return {'media_token':media,'media_expires':ticket['expires'],'expires':value['expires'],'version':VERSION,'protocol':PROTOCOL}


@router.post('/agent/revoke')
def revoke(request:Request):
    with _lock:
        values=sessions();values.pop(request.state.companion_origin,None);save_sessions(values)
    return {'ok':True}


@router.get('/agent/capabilities')
def capabilities():
    global _capabilities,_capability_at
    if _capabilities and time.monotonic()-_capability_at<30:return _capabilities
    from .media import ffmpeg
    from .server import config
    result=config();checks=[]
    try:
        r=subprocess.run([ffmpeg(),'-hide_banner','-filters'],capture_output=True,timeout=10,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        ok=r.returncode==0 and b'subtitles' in r.stdout
        checks.append({'id':'ffmpeg','name':'FFmpeg 视频引擎','ready':ok,'detail':'已启动并检测到字幕滤镜' if ok else '引擎不可用或缺少字幕滤镜，请修复安装'})
    except Exception:
        checks.append({'id':'ffmpeg','name':'FFmpeg 视频引擎','ready':False,'detail':'无法启动，请重新安装本地剪辑助手'})
    checks.append({'id':'sensevoice','name':'SenseVoice 中文字幕','ready':result['asr'],'detail':'模型和运行库已安装，首次识别时加载' if result['asr'] else result['asr_unavailable']['reason']})
    try:
        probe=data_dir()/('.write-'+secrets.token_hex(4));probe.write_bytes(b'1');probe.unlink();writable=True
    except OSError:writable=False
    free=shutil.disk_usage(data_dir()).free
    checks.append({'id':'storage','name':'本地工作目录','ready':writable and free>512*1024**2,'detail':f'可用空间 {free/1024**3:.1f} GB；长视频导出还需预留中间文件空间' if writable else '目录不可写，请检查权限'})
    checks.append({'id':'pptx','name':'PPT 导入（可选）','ready':result['pptx'],'detail':'依赖已就绪' if result['pptx'] else '需另装 LibreOffice 和 Poppler；不影响视频与音频剪辑'})
    _capabilities={'version':VERSION,'protocol':PROTOCOL,'checks':checks,'ready':all(c['ready'] for c in checks if c['id'] in ('ffmpeg','storage')),'scope':'local','workers':1}
    _capability_at=time.monotonic()
    return _capabilities


_diagnostic_lock=threading.Lock()


@router.post('/agent/diagnostics')
def diagnostics():
    from .store import db,ROOT
    with db() as c:
        if c.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running')").fetchone():
            raise HTTPException(409,'有任务正在处理，请完成后再验证模型加载')
    if not _diagnostic_lock.acquire(blocking=False):raise HTTPException(409,'正在验证模型，请稍候')
    try:
        result=subprocess.run([sys.executable,'-m','companion.selfcheck'],cwd=ROOT.parent,capture_output=True,timeout=100,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode:raise HTTPException(422,'SenseVoice 实际加载失败，请修复安装并检查模型完整性；不影响已就绪的 FFmpeg 导出')
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:raise HTTPException(504,'模型加载超时，请关闭其他高负载程序后重试') from None
    finally:_diagnostic_lock.release()
