"""Publish a completed immutable export into the platform's real asset database."""
import json
import os
import shutil
import threading
import time
from fastapi import HTTPException
from fastapi.responses import FileResponse,StreamingResponse
from app import core,storage
from .store import db,job,uid,data_dir

LOCK=threading.Lock()

def initialize():core.init_db()

def publish(jid,category='培训微课'):
    with LOCK:
        j=job(jid)
        if j.get('deleted_at'):raise ValueError('成品已删除')
        if j['status']!='done' or j['kind'] not in ('export','audio_export'):raise ValueError('只能发布已完成的正式导出')
        if j['expires'] and j['expires']<=time.time():raise ValueError('成片已到期')
        with db() as c:previous=c.execute('SELECT * FROM publications WHERE job_id=?',(jid,)).fetchone()
        if previous and previous['status']=='published' and core.video_row(previous['video_id']):return dict(previous)
        backend=os.getenv('EDITOR_PUBLISH_BACKEND','local')
        if backend not in ('local','cos'):raise ValueError('发布存储配置无效')
        ext='mp3' if j['kind']=='audio_export' else 'mp4'
        pid=previous['id'] if previous else uid();vid=pid;key=f'video-platform/edited/{vid}.{ext}'
        p=j['body']['project'];source=data_dir()/'renders'/f'{jid}.{ext}'
        if not source.is_file():raise ValueError('导出文件缺失')
        # Durable claim makes crash recovery idempotent using the same object key.
        with db() as c:c.execute('INSERT OR REPLACE INTO publications VALUES(?,?,?,?,?,?,?,?,?,?)',(pid,jid,vid,p['name'],category,'publishing',backend,time.time(),j['expires'],''))
        try:
            if backend=='local':
                target=storage.local_path(key);target.parent.mkdir(parents=True,exist_ok=True)
                temp=target.with_suffix('.tmp');shutil.copyfile(source,temp);os.replace(temp,target)
            else:storage.cos_client().upload_file(Bucket=os.environ['COS_BUCKET'],Key=key,LocalFilePath=str(source),PartSize=8,MAXThread=2)
            if j['expires'] and j['expires']<=time.time():raise ValueError('发布期间成片已到期')
            with core.db() as c:
                c.execute('INSERT INTO videos(id,title,category,filename,object_key,size,status,created,transcript_version,duration,expires,storage_backend) VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,category=excluded.category,status=excluded.status,withdrawn=0,storage_backend=excluded.storage_backend',
                          (vid,p['name'],category,p['name']+'.'+ext,key,source.stat().st_size,'ready',time.time(),1,j['result']['duration'],j['expires'],backend))
                c.execute('DELETE FROM segments WHERE video_id=?',(vid,))
                for r in p.get('subtitles',[]):c.execute('INSERT INTO segments(id,video_id,start_ms,end_ms,text) VALUES(?,?,?,?,?)',(uid(),vid,round(r['start']*1000),round(r['end']*1000),r['text']))
                c.execute('INSERT INTO audit(created,action,resource) VALUES(?,?,?)',(time.time(),'editor.publish',vid))
            with db() as c:c.execute("UPDATE publications SET status='published',error='' WHERE id=?",(pid,))
        except Exception:
            with db() as c:c.execute("UPDATE publications SET status='failed',error='发布失败，可重试' WHERE id=?",(pid,))
            raise ValueError('资产发布失败，请检查本地磁盘或 COS 配置') from None
        return {'id':pid,'video_id':vid,'title':p['name'],'category':category,'status':'published','backend':backend}

def unpublish(jid):
    """Hide the platform asset, retaining the export and publication identity."""
    with LOCK:
        j=job(jid)
        if j.get('deleted_at'):raise ValueError('成品已删除')
        if j['status']!='done' or j['kind'] not in ('export','audio_export'):
            raise ValueError('只能撤销正式成品的发布')
        with db() as c:previous=c.execute('SELECT * FROM publications WHERE job_id=?',(jid,)).fetchone()
        if not previous:return {'job_id':jid,'status':'unpublished'}
        # Withdraw access first; a failed second write can be retried safely.
        with core.db() as c:
            changed=c.execute('UPDATE videos SET withdrawn=1 WHERE id=? AND withdrawn=0',(previous['video_id'],)).rowcount
            if changed:c.execute('INSERT INTO audit(created,action,resource) VALUES(?,?,?)',(time.time(),'editor.unpublish',previous['video_id']))
        with db() as c:c.execute("UPDATE publications SET status='unpublished',error='' WHERE job_id=?",(jid,))
        return {'job_id':jid,'video_id':previous['video_id'],'status':'unpublished'}


def listing():
    with db() as c:ids=[r[0] for r in c.execute("SELECT video_id FROM publications WHERE status='published' AND (expires IS NULL OR expires>?) ORDER BY created DESC",(time.time(),))]
    result=[]
    for vid in ids:
        row=core.video_row(vid)
        if row:
            row.pop('object_key',None);result.append(row)
    return result

def media(vid,request):
    with db() as c:published=c.execute("SELECT id FROM publications WHERE video_id=? AND status='published' AND (expires IS NULL OR expires>?)",(vid,time.time())).fetchone()
    row=core.video_row(vid) if published else None
    if not row:raise HTTPException(404,'资产不存在或已到期')
    content_type='audio/mpeg' if row['filename'].endswith('.mp3') else 'video/mp4'
    if row['storage_backend']=='local':return FileResponse(storage.local_path(row['object_key']),media_type=content_type)
    from app.main import byte_range
    try:start,end,partial=byte_range(request.headers.get('range'),row['size'])
    except ValueError:raise HTTPException(416,'Range 不可用',headers={'Content-Range':f"bytes */{row['size']}"}) from None
    headers={'Accept-Ranges':'bytes','Content-Length':str(end-start+1)}
    if partial:headers['Content-Range']=f"bytes {start}-{end}/{row['size']}"
    return StreamingResponse(storage.read_stream(row['object_key'],start,end,'cos'),media_type=content_type,status_code=206 if partial else 200,headers=headers)

def cleanup():
    with db() as c:rows=c.execute("SELECT * FROM publications WHERE expires IS NOT NULL AND expires<=? AND status!='expired'",(time.time(),)).fetchall()
    for r in rows:
        ext='mp3' if job(r['job_id'])['kind']=='audio_export' else 'mp4'
        key=f"video-platform/edited/{r['video_id']}.{ext}"
        if r['backend']=='local':storage.local_path(key).unlink(missing_ok=True)
        else:storage.cos_client().delete_object(Bucket=os.environ['COS_BUCKET'],Key=key)
        with core.db() as c:
            c.execute('DELETE FROM jobs WHERE video_id=?',(r['video_id'],));c.execute('DELETE FROM segments WHERE video_id=?',(r['video_id'],));c.execute('DELETE FROM videos WHERE id=?',(r['video_id'],))
        with db() as c:c.execute("UPDATE publications SET status='expired' WHERE id=?",(r['id'],))
