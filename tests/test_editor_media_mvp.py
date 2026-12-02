import io
import time
from pathlib import Path

import av
import numpy as np
import pytest
from PIL import Image

from test_editor import client, sample
from editor import server
from editor.domain import Project, Clip
from editor.store import db, job, update_job, data_dir


def test_portrait_cover_preserves_top_and_bottom(tmp_path):
    from PIL import ImageDraw
    from editor.media import run,cover_image
    source=Image.new('RGB',(180,320),'#ffffff');draw=ImageDraw.Draw(source)
    draw.rectangle((0,0,179,39),fill='red');draw.rectangle((0,280,179,319),fill='blue')
    source.save(tmp_path/'portrait.png')
    run(['-loop','1','-i',str(tmp_path/'portrait.png'),'-t','1','-c:v','libx264','-pix_fmt','yuv420p',str(tmp_path/'portrait.mp4')],tmp_path,timeout=30)
    cover=Image.open(cover_image(tmp_path/'portrait.mp4',tmp_path/'cover.jpg'))
    assert cover.size==(480,270)
    assert cover.getpixel((240,10))[0]>200  # top marker retained
    assert cover.getpixel((240,260))[2]>200 # bottom marker retained
    assert min(cover.getpixel((10,135)))>230 # lateral padding, not cropped content


def complete(client, kind, project):
    response=client.post('/api/jobs',json={'kind':kind,'project':project.model_dump()})
    assert response.status_code==200,response.text
    jid=response.json()['id'];result=server.run_job(job(jid));update_job(jid,status='done',result=__import__('json').dumps(result),progress=100)
    return jid,result


def test_real_video_cover_and_recoverable_delete(client,tmp_path):
    a,_=sample(client,tmp_path,color='red')
    r=client.get('/api/assets/'+a['id']+'/cover');assert r.status_code==200
    im=Image.open(io.BytesIO(r.content));assert im.size==(480,270)
    assert im.getpixel((240,135))[0]>200
    assert client.delete('/api/assets/'+a['id'],headers={'X-Editor-Token':'bad'}).status_code==403
    assert client.delete('/api/assets/'+a['id']).status_code==200
    assert client.get('/api/assets').json()==[]
    assert len(client.get('/api/assets?trash=true').json())==1
    assert client.get('/api/assets/'+a['id']+'/media').status_code==400
    assert client.post('/api/projects',json=Project(clips=[Clip(asset=a['id'],end=1)]).model_dump()).status_code==400
    assert client.post('/api/assets/'+a['id']+'/restore').status_code==200
    assert len(client.get('/api/assets').json())==1
    p=Project(name='引用保护',clips=[Clip(asset=a['id'],end=1)])
    saved=client.post('/api/projects',json=p.model_dump()).json()
    r=client.delete('/api/assets/'+a['id']);assert r.status_code==409 and '引用保护' in r.text
    p.clips=[]
    assert client.put('/api/projects/'+saved['id'],json={'revision':saved['revision'],'project':p.model_dump()}).status_code==200
    pending=client.post('/api/jobs',json={'kind':'asr','asset':a['id']}).json()['id']
    assert client.delete('/api/assets/'+a['id']).status_code==409
    client.post('/api/jobs/'+pending+'/cancel')
    assert client.delete('/api/assets/'+a['id']).status_code==200
    with db() as c:c.execute('UPDATE assets SET expires=? WHERE id=?',(time.time()-1,a['id']))
    assert client.post('/api/assets/'+a['id']+'/restore').status_code==410


def test_audio_timeline_mp3_mp4_outputs_and_publish(client,tmp_path):
    a,_=sample(client,tmp_path,video=False,duration=3)
    assert a['media_kind']=='audio'
    assert client.get('/api/assets/'+a['id']+'/cover').content==(Path('editor/static/audio-cover.png').read_bytes())
    # Two clips, first audible and second muted. Verify the actual audio samples.
    p=Project(name='音频剪辑验收',resolution=480,watermark='',clips=[Clip(asset=a['id'],start=.2,end=1.2,volume=.4),Clip(asset=a['id'],start=1.2,end=2.2,mute=True)])
    jid,result=complete(client,'audio_export',p)
    r=client.get('/api/jobs/'+jid+'/media',headers={'Range':'bytes=0-63'})
    assert r.status_code==206 and r.headers['content-type'].startswith('audio/mpeg') and len(r.content)==64
    with av.open(str(data_dir()/'renders'/f'{jid}.mp3')) as container:
        samples=np.concatenate([f.to_ndarray() for f in container.decode(audio=0)],axis=1)
        assert not container.streams.video
    assert np.max(np.abs(samples[:,:40000]))>.01
    assert np.max(np.abs(samples[:,60000:85000]))<.001
    vid,video_result=complete(client,'export',p)
    with av.open(str(data_dir()/'renders'/f'{vid}.mp4')) as container:
        frame=next(container.decode(video=0)).to_ndarray(format='rgb24')
    assert frame.mean()>80 # not a black output; shared audio artwork was encoded.
    assert video_result['duration']>=1.9
    rows=client.get('/api/outputs').json();assert rows['total']==2
    assert {a['format'] for a in rows['items']}=={'mp3','mp4'}
    assert client.get('/api/outputs?status=unpublished').json()['total']==2
    assert client.get('/api/outputs?q=不匹配').json()['total']==0
    assert client.get('/api/outputs/'+vid+'/cover').status_code==200
    for out in (jid,vid):
        pub=client.post('/api/jobs/'+out+'/publish',json={'category':'音频培训'});assert pub.status_code==200,pub.text
        again=client.post('/api/jobs/'+out+'/publish',json={'category':'音频培训'}).json()
        assert again['video_id']==pub.json()['video_id']
        media=client.get('/api/platform/assets/'+again['video_id']+'/media')
        assert media.headers['content-type'].startswith('audio/mpeg' if out==jid else 'video/mp4')
    assert client.get('/api/outputs?status=published').json()['total']==2
    assert client.get('/api/outputs?status=unpublished').json()['total']==0
    with db() as c:c.execute('UPDATE jobs SET expires=? WHERE id=?',(time.time()-1,jid))
    assert client.get('/api/outputs').json()['total']==1
    assert client.get('/api/outputs/'+jid+'/cover').status_code==410
    assert client.get('/api/jobs/'+jid+'/media').status_code==410


def test_audio_cover_mixed_with_picture(client,tmp_path):
    a,_=sample(client,tmp_path,video=False,duration=1)
    v,_=sample(client,tmp_path,video=True,audio=False,duration=1)
    p=Project(watermark='',resolution=480,clips=[Clip(asset=a['id'],end=1),Clip(asset=v['id'],end=1)])
    jid,result=complete(client,'audio_export',p)
    assert abs(result['duration']-2)<.25
    silent=Project(watermark='',clips=[Clip(asset=v['id'],end=1)])
    import pytest
    with pytest.raises(ValueError,match='没有可导出的音频'):complete(client,'audio_export',silent)


@pytest.mark.parametrize('kind', ['export', 'audio_export'])
def test_unpublish_preserves_output_and_republish_identity(client,tmp_path,kind):
    from app import core,ai,main
    from editor.domain import Subtitle
    a,_=sample(client,tmp_path,duration=1)
    p=Project(name='撤销发布验收',watermark='',resolution=480,clips=[Clip(asset=a['id'],end=1)],subtitles=[Subtitle(start=0,end=.9,text='撤销发布测试字幕')])
    jid,_=complete(client,kind,p)
    before=client.get('/api/jobs/'+jid+'/media').content
    assert client.post('/api/jobs/'+jid+'/unpublish').json()['status']=='unpublished'
    pub=client.post('/api/jobs/'+jid+'/publish',json={'category':'培训'}).json();vid=pub['video_id']
    assert core.video_row(vid) is not None
    assert client.post('/api/jobs/'+jid+'/unpublish',headers={'X-Editor-Token':'bad'}).status_code==403
    assert client.get('/api/outputs?status=published').json()['total']==1
    for _ in range(2):
        r=client.post('/api/jobs/'+jid+'/unpublish');assert r.status_code==200,r.text
    assert core.video_row(vid) is None
    assert not any(r['id']==vid for r in main.videos())
    assert ai.retrieve('撤销发布',vid)[0]==[]
    assert client.get('/api/platform/assets').json()==[]
    assert client.get('/api/platform/assets/'+vid+'/media').status_code==404
    assert client.get('/api/outputs?status=published&page=99').json()['page']==1
    assert client.get('/api/outputs?status=unpublished').json()['total']==1
    assert client.get('/api/jobs/'+jid+'/media').content==before
    # A previously started analysis must not accidentally restore visibility.
    core.save_segments(vid,[{'start_ms':0,'end_ms':900,'text':'后台任务更新'}])
    assert core.video_row(vid) is None and ai.retrieve('后台任务',vid)[0]==[]
    with core.db() as c:
        assert c.execute("SELECT count(*) FROM audit WHERE action='editor.unpublish' AND resource=?",(vid,)).fetchone()[0]==1
    again=client.post('/api/jobs/'+jid+'/publish',json={'category':'重新发布'}).json()
    assert again['video_id']==vid
    assert core.video_row(vid)['category']=='重新发布'
    assert len(client.get('/api/platform/assets').json())==1
    assert client.get('/api/platform/assets/'+vid+'/media').status_code==200
    assert client.get('/api/outputs?status=published').json()['total']==1
    assert client.get('/api/outputs?status=unpublished').json()['total']==0


def test_unpublish_retry_after_partial_database_failure(client,tmp_path,monkeypatch):
    import pytest
    from contextlib import contextmanager
    from editor import publishing
    from app import core
    a,_=sample(client,tmp_path,duration=1)
    jid,_=complete(client,'export',Project(watermark='',resolution=480,clips=[Clip(asset=a['id'],end=1)]))
    pub=publishing.publish(jid);original=publishing.db;calls=0
    @contextmanager
    def fail_second_write():
        nonlocal calls
        calls+=1
        if calls==2:raise RuntimeError('simulated editor database failure')
        with original() as c:yield c
    with monkeypatch.context() as m:
        m.setattr(publishing,'db',fail_second_write)
        with pytest.raises(RuntimeError):publishing.unpublish(jid)
    assert core.video_row(pub['video_id']) is None
    assert client.get('/api/platform/assets/'+pub['video_id']+'/media').status_code==404
    assert publishing.unpublish(jid)['status']=='unpublished'
    assert publishing.publish(jid)['video_id']==pub['video_id']


@pytest.mark.parametrize('kind',['export','audio_export'])
def test_collections_edit_delete_and_tasks(client,tmp_path,kind):
    from editor.store import asset
    a,_=sample(client,tmp_path,duration=1)
    p=Project(name='管理页面验收',watermark='',resolution=480,clips=[Clip(asset=a['id'],end=1)])
    original=client.post('/api/projects',json=p.model_dump()).json()
    assert client.get('/api/projects/'+original['id']).status_code==200
    assert client.get('/api/projects/'+original['id']+'/cover').status_code==200
    for path in ('/drafts','/tasks','/library'):assert client.get(path).status_code==200
    jid,_=complete(client,kind,p)
    rows=client.get('/api/tasks?status=done&q=管理页面&page=99').json()
    assert rows['page']==1 and rows['total']==1 and rows['items'][0]['label']=='管理页面验收'
    assert 'body' not in rows['items'][0]
    assert client.get('/api/tasks?status=active').json()['total']==0
    assert client.delete('/api/projects/'+original['id']+'?revision=99').status_code==409
    assert client.post('/api/outputs/'+jid+'/edit',headers={'X-Editor-Token':'bad'}).status_code==403
    copy=client.post('/api/outputs/'+jid+'/edit').json()
    assert copy['id']!=original['id']
    assert copy['project']['clips']==p.model_dump()['clips']
    assert copy['project']['name'].endswith('再编辑')
    assert client.delete('/api/projects/'+original['id']+'?revision=1').status_code==200
    assert client.get('/api/projects/'+original['id']).status_code==404
    assert client.put('/api/projects/'+original['id'],json={'revision':1,'project':p.model_dump()}).status_code==409
    assert client.get('/api/projects/'+copy['id']).status_code==200
    assert Path(asset(a['id'])['path']).exists()
    assert client.get('/api/jobs/'+jid+'/media').status_code==200
    client.post('/api/jobs/'+jid+'/publish',json={'category':'管理测试'})
    assert client.delete('/api/outputs/'+jid).status_code==409
    assert client.post('/api/outputs/'+jid+'/edit').status_code==409
    client.post('/api/jobs/'+jid+'/unpublish')
    assert client.delete('/api/outputs/'+jid,headers={'X-Editor-Token':'bad'}).status_code==403
    assert client.delete('/api/outputs/'+jid).status_code==200
    assert client.delete('/api/outputs/'+jid).status_code==200
    assert client.get('/api/outputs').json()['total']==0
    assert client.get('/api/tasks').json()['total']==0
    assert client.get('/api/jobs/'+jid+'/media').status_code==410
    assert client.get('/api/outputs/'+jid+'/cover').status_code==410
    assert client.post('/api/outputs/'+jid+'/edit').status_code==410
    assert client.post('/api/jobs/'+jid+'/publish',json={}).status_code==400
    assert client.post('/api/jobs/'+jid+'/asset').status_code==410
    assert client.get('/api/projects/'+copy['id']).status_code==200
    assert Path(asset(a['id'])['path']).exists()


def test_secondary_edit_reports_missing_source(client,tmp_path):
    a,_=sample(client,tmp_path,duration=1)
    jid,_=complete(client,'export',Project(watermark='',resolution=480,clips=[Clip(asset=a['id'],end=1)]))
    assert client.delete('/api/assets/'+a['id']).status_code==200
    response=client.post('/api/outputs/'+jid+'/edit')
    assert response.status_code==409 and '原始素材' in response.text
