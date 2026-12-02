"""One-to-one WebRTC signaling. Media stays between authorized browser peers.

Management is loopback-only. LAN role endpoints require an explicit HTTPS origin.
Room capabilities are random, role-bound, short-lived and never placed in query URLs.
"""
import asyncio
import ipaddress
import json
import os
import secrets
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT=Path(__file__).parent
ORIGIN=os.getenv('REMOTE_PUBLIC_ORIGIN','').rstrip('/')
if ORIGIN and (urlparse(ORIGIN).scheme!='https' or not urlparse(ORIGIN).hostname or urlparse(ORIGIN).path):
    raise RuntimeError('REMOTE_PUBLIC_ORIGIN 必须是无路径的 HTTPS 地址')
ADMIN=secrets.token_urlsafe(32)
ROOMS={}
ICE=json.loads(os.getenv('REMOTE_ICE_SERVERS','[]'))

def loopback(host):
    try:return ipaddress.ip_address(host).is_loopback
    except ValueError:return host=='testclient'

def allowed_origin(origin):
    if not origin:return False
    u=urlparse(origin)
    return origin==ORIGIN or (u.hostname in ('localhost','127.0.0.1','testserver') and u.scheme in ('http','https'))

async def emit(ws, payload):
    try:await ws.send_json(payload)
    except (RuntimeError,WebSocketDisconnect):pass

async def shutdown_room(room,reason):
    room['closed']=True
    for ws in list(room['peers'].values()):
        await emit(ws,{'type':'closed','reason':reason})
        try:await ws.close(code=1000)
        except RuntimeError:pass
    room['peers'].clear()

@asynccontextmanager
async def life(app):
    async def expire():
        while True:
            await asyncio.sleep(5)
            for rid,room in list(ROOMS.items()):
                if not room['closed'] and time.time()>room['expires']:await shutdown_room(room,'房间已到期')
                if time.time()>room['expires']+300:ROOMS.pop(rid,None)
    task=asyncio.create_task(expire())
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):await task
    for room in list(ROOMS.values()):await shutdown_room(room,'服务已停止')

app=FastAPI(lifespan=life,docs_url=None,redoc_url=None)

@app.middleware('http')
async def boundary(request,call_next):
    host=request.url.hostname
    if host not in ('127.0.0.1','localhost','testserver',urlparse(ORIGIN).hostname):
        return JSONResponse({'detail':'访问地址未配置'},403)
    if request.url.path.startswith('/api/admin'):
        if not loopback(request.client.host):return JSONResponse({'detail':'管理操作仅限服务所在电脑'},403)
        if request.url.path!='/api/admin/bootstrap' and request.headers.get('x-admin-token')!=ADMIN:
            return JSONResponse({'detail':'管理授权无效，请刷新页面'},403)
    if request.method not in ('GET','HEAD'):
        origin=request.headers.get('origin')
        if origin and origin!=str(request.base_url).rstrip('/'):return JSONResponse({'detail':'请求来源不匹配'},403)
    r=await call_next(request)
    r.headers['Cache-Control']='no-store';r.headers['Referrer-Policy']='no-referrer';r.headers['X-Content-Type-Options']='nosniff'
    r.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; media-src 'self' blob:; img-src 'self' data:; connect-src 'self'; frame-ancestors 'self'; base-uri 'self'"
    return r

class RoomRequest(BaseModel):
    name:str=Field(default='远程监考体验',min_length=1,max_length=80)
    mode:str=Field(default='simulation',pattern='^(simulation|real)$')
    minutes:int=Field(default=60,ge=5,le=120)

@app.get('/healthz')
def health():return {'status':'ok','transport':'webrtc-peer-to-peer','cloud':False}

@app.get('/api/admin/bootstrap')
def bootstrap():return {'token':ADMIN,'public_origin':ORIGIN,'ice_configured':bool(ICE)}

@app.post('/api/admin/rooms')
async def create(body:RoomRequest):
    if sum(not r['closed'] for r in ROOMS.values())>=20:raise HTTPException(429,'请先关闭不再使用的房间')
    rid=secrets.token_hex(12);caps={role:secrets.token_urlsafe(32) for role in ('candidate','viewer')}
    ROOMS[rid]={'id':rid,'name':body.name,'mode':body.mode,'expires':time.time()+body.minutes*60,'caps':caps,'peers':{},'closed':False,'epoch':0}
    return {'id':rid,'name':body.name,'mode':body.mode,'expires':ROOMS[rid]['expires'],'capabilities':caps}

@app.get('/api/admin/rooms')
async def rooms():return [{k:r[k] for k in ('id','name','mode','expires','closed')}|{'online':list(r['peers'])} for r in ROOMS.values()]

@app.get('/api/rooms/{rid}')
async def info(rid:str,request:Request):
    room=ROOMS.get(rid);token=request.headers.get('x-room-token','')
    if not room or room['closed'] or time.time()>=room['expires'] or not any(secrets.compare_digest(token,t) for t in room['caps'].values()):raise HTTPException(403,'邀请无效、房间已结束或已到期')
    return {k:room[k] for k in ('id','name','mode','expires')}

@app.post('/api/admin/rooms/{rid}/close')
async def close_room(rid:str):
    if rid not in ROOMS:raise HTTPException(404,'房间不存在')
    await shutdown_room(ROOMS[rid],'监考管理员已结束房间');return {'ok':True}

@app.websocket('/signal/{rid}')
async def signal(ws:WebSocket,rid:str):
    if not allowed_origin(ws.headers.get('origin')):await ws.close(code=4403);return
    if not loopback(ws.client.host) and ws.headers.get('origin')!=ORIGIN:await ws.close(code=4403);return
    await ws.accept();room=None;role=None
    try:
        raw=await asyncio.wait_for(ws.receive_text(),10)
        if len(raw)>4096:raise ValueError('invalid auth')
        auth=json.loads(raw);role=auth.get('role');room=ROOMS.get(rid)
        if not room or room['closed'] or time.time()>=room['expires'] or role not in ('candidate','viewer') or not secrets.compare_digest(str(auth.get('token','')),room['caps'][role]):
            await ws.close(code=4403);return
        if role in room['peers']:
            await emit(ws,{'type':'error','message':'该角色已有连接，请先在原页面断开'});await ws.close(code=4409);return
        room['peers'][role]=ws
        await emit(ws,{'type':'welcome','role':role,'name':room['name'],'mode':room['mode'],'expires':room['expires'],'iceServers':ICE})
        if len(room['peers'])==2:
            room['epoch']+=1
            for peer in list(room['peers'].values()):await emit(peer,{'type':'ready','epoch':room['epoch']})
        while True:
            raw=await asyncio.wait_for(ws.receive_text(),25)
            if room['closed'] or time.time()>=room['expires']:await shutdown_room(room,'房间已到期');break
            if len(raw)>64000:raise ValueError('signal too large')
            message=json.loads(raw);kind=message.get('type')
            if kind=='ping':await emit(ws,{'type':'pong'});continue
            if message.get('epoch')!=room['epoch']:continue
            allowed={'candidate':{'offer','ice','track-state'},'viewer':{'answer','ice'}}[role]
            if kind not in allowed:
                await emit(ws,{'type':'error','message':'当前角色不允许发送此类消息'});continue
            if kind in ('offer','answer'):
                if not isinstance(message.get('sdp'),str):raise ValueError('invalid SDP')
                if kind=='offer':
                    sources=message.get('sources',{})
                    if not isinstance(sources,dict) or set(sources.values())-{'camera','screen','microphone'} or len(sources)!=len(set(sources.values())) or not {'camera','screen'}<=set(sources.values()):raise ValueError('invalid sources')
            if kind=='track-state' and (message.get('source') not in ('camera','screen','microphone') or not isinstance(message.get('live'),bool)):raise ValueError('invalid track state')
            other=room['peers'].get('viewer' if role=='candidate' else 'candidate')
            if other:await emit(other,{k:v for k,v in message.items() if k in ('type','epoch','sdp','sources','candidate','source','live')})
    except (WebSocketDisconnect,asyncio.TimeoutError,ValueError,TypeError):
        try:await ws.close(code=4400)
        except RuntimeError:pass
    finally:
        if room and role and room['peers'].get(role) is ws:
            del room['peers'][role]
            for peer in list(room['peers'].values()):await emit(peer,{'type':'peer-left','role':role})

app.mount('/static',StaticFiles(directory=ROOT/'remote_static'),name='static')
@app.get('/')
def index():return FileResponse(ROOT/'remote_static'/'index.html')
