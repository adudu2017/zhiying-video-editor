"""Publish completed client exports. Only streams bytes; never decodes or transcodes."""
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict, model_validator
from starlette.concurrency import run_in_threadpool
from app import core

router=APIRouter()
CSRF=secrets.token_urlsafe(32)


def initialize():
    core.init_db()
    with core.db() as c:
        c.execute('CREATE TABLE IF NOT EXISTS client_exports(id TEXT PRIMARY KEY,secret TEXT,metadata TEXT,state TEXT,size INTEGER DEFAULT 0,updated REAL)')
        c.execute("UPDATE client_exports SET state='failed' WHERE state='uploading'")


def root():
    p=core.data_dir()/'objects/client-exports';p.mkdir(parents=True,exist_ok=True);return p


def authorized(request):
    if not secrets.compare_digest(request.headers.get('x-portal-token',''),CSRF):raise HTTPException(403,'门户会话已更新，请刷新后再发布')
    origin=request.headers.get('origin')
    if origin and origin!=str(request.base_url).rstrip('/'):raise HTTPException(403,'发布请求来源不匹配')


@router.get('/api/portal-config')
def config():return {'token':CSRF}


class Caption(BaseModel):
    model_config=ConfigDict(extra='ignore',allow_inf_nan=False)
    start:float=Field(ge=0)
    end:float=Field(gt=0)
    text:str=Field(max_length=1000)


class Export(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    title:str=Field(min_length=1,max_length=100)
    category:str=Field(min_length=1,max_length=40)
    format:Literal['mp4','mp3']
    duration:float=Field(gt=0,le=18000)
    size:int=Field(gt=0,le=20*1024**3)
    expires:float|None=None
    subtitles:list[Caption]=Field(default_factory=list,max_length=5000)

    @model_validator(mode='after')
    def times(self):
        if any(r.end<=r.start or r.end>self.duration+.05 for r in self.subtitles):raise ValueError('字幕时间超出成片范围')
        return self


@router.post('/api/transfers')
def create(body:Export,request:Request):
    authorized(request)
    if body.expires and body.expires<=time.time():raise HTTPException(410,'成片已到期')
    vid=secrets.token_hex(12);secret=secrets.token_urlsafe(32)
    with core.db() as c:
        c.execute('INSERT INTO client_exports(id,secret,metadata,state,updated) VALUES(?,?,?,?,?)',(vid,hashlib.sha256(secret.encode()).hexdigest(),body.model_dump_json(),'pending',time.time()))
    return {'id':vid,'secret':secret}


def owned(vid,request):
    with core.db() as c:row=c.execute('SELECT * FROM client_exports WHERE id=?',(vid,)).fetchone()
    supplied=request.headers.get('authorization','').removeprefix('Bearer ')
    if not row or not secrets.compare_digest(row['secret'],hashlib.sha256(supplied.encode()).hexdigest()):raise HTTPException(403,'发布授权无效')
    return dict(row),json.loads(row['metadata'])


@router.put('/api/transfers/{vid}/media')
async def upload(vid:str,request:Request):
    row,meta=owned(vid,request)
    if row['state']=='published':return {'id':vid,'status':'published'}
    with core.db() as c:
        changed=c.execute("UPDATE client_exports SET state='uploading',updated=? WHERE id=? AND state IN ('pending','failed','withdrawn')",(time.time(),vid)).rowcount
    if not changed:raise HTTPException(409,'该成片正在上传，请稍后重试')
    target=root()/(vid+'.'+meta['format']);temp=target.with_suffix('.upload');size=0
    try:
        # Stream to disk with backpressure. No entire-video buffers and no FFmpeg.
        with temp.open('wb') as f:
            async for chunk in request.stream():
                size+=len(chunk)
                if size>meta['size']:raise HTTPException(413,'上传大小超过声明值')
                if meta['expires'] and meta['expires']<=time.time():raise HTTPException(410,'上传期间成片已到期')
                await run_in_threadpool(f.write,chunk)
        if size!=meta['size']:raise HTTPException(400,'上传不完整，请重新发布')
        os.replace(temp,target)
        with core.db() as c:
            c.execute('INSERT INTO videos(id,title,category,filename,object_key,size,status,created,duration,expires,storage_backend) VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET withdrawn=0,status=excluded.status,size=excluded.size',
                (vid,meta['title'],meta['category'],target.name,'client-exports/'+target.name,size,'ready',time.time(),meta['duration'],meta['expires'],'local'))
            c.execute('DELETE FROM segments WHERE video_id=?',(vid,))
            for caption in meta.get('subtitles',[]):
                c.execute('INSERT INTO segments(id,video_id,start_ms,end_ms,text) VALUES(?,?,?,?,?)',(secrets.token_hex(12),vid,round(caption['start']*1000),round(caption['end']*1000),caption['text']))
            c.execute('UPDATE videos SET transcript_version=1 WHERE id=?',(vid,))
            c.execute('INSERT INTO audit(created,action,resource) VALUES(?,?,?)',(time.time(),'companion.publish',vid))
            c.execute("UPDATE client_exports SET state='published',size=?,updated=? WHERE id=?",(size,time.time(),vid))
        return {'id':vid,'status':'published'}
    except BaseException:
        temp.unlink(missing_ok=True)
        with core.db() as c:c.execute("UPDATE client_exports SET state='failed',updated=? WHERE id=?",(time.time(),vid))
        raise


@router.post('/api/transfers/{vid}/withdraw')
def withdraw(vid:str,request:Request):
    row,meta=owned(vid,request)
    with core.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT state FROM client_exports WHERE id=?',(vid,)).fetchone()[0]=='uploading':raise HTTPException(409,'正在上传，暂不能撤销')
        c.execute('UPDATE videos SET withdrawn=1 WHERE id=?',(vid,))
        c.execute("UPDATE client_exports SET state='withdrawn',updated=? WHERE id=?",(time.time(),vid))
        c.execute('INSERT INTO audit(created,action,resource) VALUES(?,?,?)',(time.time(),'companion.unpublish',vid))
    return {'id':vid,'status':'unpublished'}


@router.get('/api/published-exports')
def listing():
    with core.db() as c:rows=c.execute("SELECT * FROM client_exports WHERE state='published' ORDER BY updated DESC").fetchall()
    return [{'id':r['id'],**json.loads(r['metadata']),'url':'/api/published-exports/'+r['id']+'/media'} for r in rows if not json.loads(r['metadata'])['expires'] or json.loads(r['metadata'])['expires']>time.time()]


@router.get('/api/published-exports/{vid}/media')
def media(vid:str):
    with core.db() as c:r=c.execute("SELECT metadata FROM client_exports WHERE id=? AND state='published'",(vid,)).fetchone()
    if not r:raise HTTPException(404)
    meta=json.loads(r['metadata'])
    if meta['expires'] and meta['expires']<=time.time():raise HTTPException(410,'成片已到期')
    return FileResponse(root()/(vid+'.'+meta['format']))
