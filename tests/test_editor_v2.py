import io,json,time
from pathlib import Path
import av
import numpy as np
import pytest
from PIL import Image
from test_editor import client,sample
from editor import server,publishing
from editor.domain import Project,Clip,Keyframe,Redaction,Rect,Subtitle
from editor.media import fitted_rect
from editor.store import job,db,update_job,data_dir
from app import core,storage

def execute(client,p):
    r=client.post('/api/jobs',json={'kind':'export','project':p.model_dump()});assert r.status_code==200,r.text
    jid=r.json()['id'];result=server.run_job(job(jid));update_job(jid,status='done',result=json.dumps(result));return jid,result

def test_image_zoom_mask_and_audio_mute(client,tmp_path):
    a,_=sample(client,tmp_path,duration=2)
    c=Clip(asset=a['id'],start=0,end=2,keyframes=[Keyframe(time=0),Keyframe(time=1,zoom=2)],redactions=[Redaction(start=.4,end=1.5,rect=Rect(x=.2,y=.2,w=.4,h=.4),mute=True)])
    p=Project(clips=[c],watermark='',resolution=480)
    jid,_=execute(client,p);path=data_dir()/'renders'/f'{jid}.mp4'
    with av.open(str(path)) as v:
        for f in v.decode(video=0):
            if .8<float(f.time)<1:
                frame=f.to_ndarray(format='rgb24');assert frame[240,350].mean()<20;break
    quiet=[];loud=[]
    with av.open(str(path)) as v:
        for f in v.decode(audio=0):
            t=float(f.time or 0)
            if .6<t<1.3:quiet.append(np.abs(f.to_ndarray()).mean())
            if .1<t<.3:loud.append(np.abs(f.to_ndarray()).mean())
    assert np.mean(quiet)<np.mean(loud)*.02
    image=Image.new('RGB',(200,100),'blue');buff=io.BytesIO();image.save(buff,format='PNG')
    r=client.post('/api/assets?name=still.png',content=buff.getvalue());assert r.status_code==200
    img=r.json();assert img['media_kind']=='image'
    jid,_=execute(client,Project(clips=[Clip(asset=img['id'],start=2,end=3)],watermark=''))

def test_publish_idempotent_expiry_and_retry(client,tmp_path,monkeypatch):
    a,_=sample(client,tmp_path,duration=1)
    jid,result=execute(client,Project(clips=[Clip(asset=a['id'],start=0,end=1)],subtitles=[Subtitle(start=0,end=.8,text='索引测试')]))
    monkeypatch.setenv('EDITOR_PUBLISH_BACKEND','local')
    pub=publishing.publish(jid);assert publishing.publish(jid)['id']==pub['id']
    with db() as c:c.execute("UPDATE publications SET status='failed' WHERE id=?",(pub['id'],))
    assert publishing.publish(jid)['id']==pub['id']
    row=core.video_row(pub['video_id']);path=storage.local_path(row['object_key']);assert path.exists()
    with db() as c:c.execute('UPDATE publications SET expires=? WHERE id=?',(time.time()-1,pub['id']))
    with core.db() as c:c.execute('UPDATE videos SET expires=? WHERE id=?',(time.time()-1,pub['video_id']))
    assert core.video_row(pub['video_id']) is None
    from app import ai
    assert ai.retrieve('索引测试')[0]==[]
    assert client.get('/api/platform/assets/'+pub['video_id']+'/media').status_code==404
    publishing.cleanup();assert not path.exists()
    with core.db() as c:assert c.execute('SELECT count(*) FROM segments WHERE video_id=?',(pub['video_id'],)).fetchone()[0]==0

def test_transform_and_ppt_rejection(client):
    a={'width':100,'height':100};c=Clip(asset='a'*24,start=0,end=1,rotation=90)
    assert fitted_rect(Rect(x=.1,y=.2,w=.2,h=.3),c,a,100,100)==pytest.approx((50,10,30,20))
    assert client.post('/api/assets?name=bad.pptx',content=b'not a zip').status_code==400
    assert client.post('/api/jobs',json={'kind':'semantic','min_seconds':20,'max_seconds':5}).status_code==400
