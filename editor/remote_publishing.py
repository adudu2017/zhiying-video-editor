"""Local engine streams only the completed export to the explicitly paired portal."""
import json
import time
import httpx
from fastapi import APIRouter,Request,HTTPException
from pydantic import BaseModel,Field
from .store import db,job,data_dir
from .publishing import LOCK

router=APIRouter()


def initialize():
    with db() as c:c.execute('CREATE TABLE IF NOT EXISTS remote_publications(job_id TEXT PRIMARY KEY,origin TEXT,remote_id TEXT,secret TEXT)')


def source(jid):
    j=job(jid)
    if j.get('deleted_at') or j['status']!='done' or j['kind'] not in ('export','audio_export'):raise HTTPException(409,'请先完成正式导出')
    if j['expires'] and j['expires']<=time.time():raise HTTPException(410,'成片已到期')
    ext='mp3' if j['kind']=='audio_export' else 'mp4';p=data_dir()/'renders'/f'{jid}.{ext}'
    if not p.is_file():raise HTTPException(404,'成片文件缺失')
    return j,p,ext


@router.get('/agent/publications/{jid}')
def metadata(jid:str,request:Request):
    initialize();j,path,ext=source(jid)
    with db() as c:claim=c.execute('SELECT * FROM remote_publications WHERE job_id=?',(jid,)).fetchone()
    if claim and claim['origin']!=request.state.companion_origin:raise HTTPException(409,'该成片已关联其他门户，请返回原门户操作')
    return {'metadata':{'title':j['body']['project']['name'],'format':ext,'duration':j['result']['duration'],'size':path.stat().st_size,'expires':j['expires'],'subtitles':j['body']['project'].get('subtitles',[])},'claimed':bool(claim)}


class Claim(BaseModel):
    id:str|None=Field(default=None,pattern='^[a-f0-9]{24}$')
    secret:str|None=Field(default=None,min_length=32,max_length=100)
    category:str=Field(default='培训微课',min_length=1,max_length=40)


@router.post('/agent/publications/{jid}/publish')
def publish(jid:str,body:Claim,request:Request):
    initialize();origin=request.state.companion_origin
    with LOCK:
        j,path,ext=source(jid)
        with db() as c:
            claim=c.execute('SELECT * FROM remote_publications WHERE job_id=?',(jid,)).fetchone()
            if not claim:
                if not body.id or not body.secret:raise HTTPException(400,'缺少门户发布授权')
                c.execute('INSERT INTO remote_publications VALUES(?,?,?,?)',(jid,origin,body.id,body.secret))
                claim={'remote_id':body.id,'secret':body.secret,'origin':origin}
            if claim['origin']!=origin:raise HTTPException(403,'不能向其他门户转发此发布授权')
        def chunks():
            with path.open('rb') as f:
                while chunk:=f.read(1024*1024):
                    if j['expires'] and j['expires']<=time.time():raise ValueError('成片已到期')
                    yield chunk
        try:
            with httpx.Client(timeout=httpx.Timeout(600,connect=10),follow_redirects=False,trust_env=False) as client:
                response=client.put(origin+'/api/transfers/'+claim['remote_id']+'/media',headers={'Authorization':'Bearer '+claim['secret'],'Content-Length':str(path.stat().st_size)},content=chunks())
            if response.status_code not in (200,201):raise ValueError(f'门户接收失败（{response.status_code}），请检查企业网络或重新发布')
        except httpx.HTTPError:raise HTTPException(502,'无法将成片上传到门户，请检查网络后重新发布；本地成片保留') from None
        with db() as c:
            c.execute('INSERT OR REPLACE INTO publications VALUES(?,?,?,?,?,?,?,?,?,?)',(claim['remote_id'],jid,claim['remote_id'],j['body']['project']['name'],body.category,'published','portal',time.time(),j['expires'],''))
        return {'status':'published','id':claim['remote_id']}


@router.post('/agent/publications/{jid}/unpublish')
def unpublish(jid:str,request:Request):
    initialize();origin=request.state.companion_origin
    with db() as c:
        claim=c.execute('SELECT * FROM remote_publications WHERE job_id=?',(jid,)).fetchone()
        legacy=c.execute("SELECT backend FROM publications WHERE job_id=?",(jid,)).fetchone()
    if not claim and legacy and legacy['backend']=='local':
        # Existing local publications remain reversible after adopting the companion.
        from .publishing import unpublish as unpublish_legacy
        return unpublish_legacy(jid)
    with LOCK:
        if not claim:raise HTTPException(404,'没有门户发布记录')
        if claim['origin']!=origin:raise HTTPException(403,'请返回原发布门户撤销')
        try:
            with httpx.Client(timeout=30,follow_redirects=False,trust_env=False) as client:
                response=client.post(origin+'/api/transfers/'+claim['remote_id']+'/withdraw',headers={'Authorization':'Bearer '+claim['secret']})
            if response.status_code!=200:raise HTTPException(502,'门户撤销失败，本地状态未更改')
        except httpx.HTTPError:raise HTTPException(502,'无法连接门户，本地发布状态未更改，请稍后重试') from None
        with db() as c:c.execute("UPDATE publications SET status='unpublished' WHERE job_id=?",(jid,))
        return {'status':'unpublished'}
