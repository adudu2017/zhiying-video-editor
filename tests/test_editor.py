import json
import math
import os
import time
from pathlib import Path
import av
import numpy as np
import pytest
from fastapi.testclient import TestClient
from editor import server
from editor.domain import Project,Clip,Subtitle,CaptionAnchor,Music,Overlay,Rect,map_transcript,cut_subtitles
from editor.media import run,probe,render
from editor.store import asset,data_dir,db,job,update_job


@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('EDITOR_DATA',str(tmp_path/'data'))
    monkeypatch.setenv('APP_DATA',str(tmp_path/'platform'))
    monkeypatch.setenv('EDITOR_WORKER','false')
    with TestClient(server.app) as c:
        c.headers['X-Editor-Token']=c.get('/api/config').json()['token']
        yield c


def sample(client,tmp_path,video=True,audio=True,color='red',duration=2):
    folder=tmp_path/('source'+str(time.time_ns()));folder.mkdir()
    args=[]
    if video:args+=['-f','lavfi','-i',f'color=c={color}:s=320x240:r=25:d={duration}']
    if audio:args+=['-f','lavfi','-i',f'sine=frequency=440:sample_rate=48000:duration={duration}']
    target=folder/('source.mp4' if video else 'source.wav')
    if video:args+=['-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p']
    if audio:args+=['-c:a','aac' if video else 'pcm_s16le']
    run([*args,'-t',duration,str(target)],folder,timeout=30)
    r=client.post('/api/assets',params={'name':target.name},content=target.read_bytes())
    assert r.status_code==200,r.text
    return r.json(),target


def test_host_origin_and_write_guard(client):
    assert client.get('/healthz').json()['status']=='ok'
    assert client.get('/api/config',headers={'host':'evil.example'}).status_code==403
    assert client.get('/api/assets',headers={'origin':'http://evil.example'}).status_code==403
    assert client.post('/api/projects',headers={'X-Editor-Token':'wrong'},json={}).status_code==403
    assert client.post('/api/assets?name=bad.exe',content=b'bad').status_code==400
    assert client.post('/api/assets?name=bad.mp4',content=b'bad').status_code==400


def test_upload_range_and_revision_conflict(client,tmp_path):
    a,path=sample(client,tmp_path)
    r=client.get('/api/assets/'+a['id']+'/media',headers={'Range':'bytes=0-31'})
    assert r.status_code==206 and r.content==path.read_bytes()[:32]
    assert 'path' not in a and a['duration']==pytest.approx(2,abs=.1)
    p=Project(clips=[Clip(asset=a['id'],start=0,end=2)])
    record=client.post('/api/projects',json=p.model_dump()).json()
    p.name='更新后的草稿'
    body={'revision':record['revision'],'project':p.model_dump()}
    assert client.put('/api/projects/'+record['id'],json=body).status_code==200
    assert client.put('/api/projects/'+record['id'],json=body).status_code==409
    assert client.get('/api/projects').json()[0]['project']['name']==p.name
    assert client.put('/api/assets/'+a['id']+'/transcript',json=[{'start':0,'end':3,'text':'越界'}]).status_code==400
    assert client.put('/api/assets/'+a['id']+'/transcript',json=[{'start':0,'end':1,'text':'有效'}]).status_code==200


def test_invalid_timeline_and_unknown_assets(client,tmp_path):
    a,_=sample(client,tmp_path)
    p=Project(clips=[Clip(asset=a['id'],start=0,end=3)])
    assert client.post('/api/jobs',json={'kind':'export','project':p.model_dump()}).status_code==400
    assert client.post('/api/jobs',json={'kind':'export'}).status_code==400
    p=Project(clips=[Clip(asset=a['id'],start=0,end=2)],subtitles=[Subtitle(start=0,end=3,text='越界')])
    assert client.post('/api/projects',json=p.model_dump()).status_code==400
    p.subtitles=[];bad=p.model_dump();bad['clips'][0]['speed']=0
    assert client.post('/api/projects',json=bad).status_code==422
    bad=p.model_dump();bad['clips'].append(bad['clips'][0].copy())
    assert client.post('/api/projects',json=bad).status_code==422
    p.clips[0].asset='f'*24
    assert client.post('/api/projects',json=p.model_dump()).status_code==400


def test_subtitle_mapping_speed_repeat_and_cut():
    aid='a'*24
    rows=map_transcript([Clip(asset=aid,start=2,end=6,speed=2),Clip(asset=aid,start=0,end=4)],{aid:[{'start':1,'end':5,'text':'原文'}]})
    assert rows==[{'start':0,'end':1.5,'text':'原文'},{'start':3,'end':6,'text':'原文'}]
    rows=cut_subtitles([Subtitle(start=0,end=10,text='跨区间')],3,6)
    assert [(r.start,r.end) for r in rows]==[(0,3),(3,7)]


def test_queue_snapshot_limit_and_cancel(client,tmp_path):
    a,_=sample(client,tmp_path)
    p=Project(clips=[Clip(asset=a['id'],start=0,end=2)],title='提交时标题')
    jid=client.post('/api/jobs',json={'kind':'export','project':p.model_dump()}).json()['id']
    p.title='后续修改'
    assert job(jid)['body']['project']['title']=='提交时标题'
    assert client.post('/api/jobs/'+jid+'/cancel').status_code==200
    assert job(jid)['status']=='cancelled'
    assert client.get('/api/jobs/'+jid+'/media').status_code==404
    for _ in range(20):assert client.post('/api/jobs',json={'kind':'demo'}).status_code==200
    assert client.post('/api/jobs',json={'kind':'demo'}).status_code==429


def test_exam_expiry_inherited_by_outputs_and_cleanup(client,tmp_path):
    a,path=sample(client,tmp_path)
    now=time.time();ended=now-86400
    r=client.post('/api/assets',params={'name':'exam.mp4','kind':'exam','ended_at':ended},content=path.read_bytes())
    e=r.json();assert e['expires']==pytest.approx(ended+7*86400)
    assert client.post('/api/assets',params={'name':'exam.mp4','kind':'exam','ended_at':now-8*86400},content=path.read_bytes()).status_code==400
    p=Project(clips=[Clip(asset=e['id'],start=0,end=2)],subtitles=[Subtitle(start=0,end=1,text='到期文字')])
    p.caption_memory=[CaptionAnchor(id='anchor',group_id='group',clip_id=p.clips[0].id,start=0,end=1,text='隐藏的到期文字')]
    pid=client.post('/api/projects',json=p.model_dump()).json()['id']
    jid=client.post('/api/jobs',json={'kind':'export','project':p.model_dump()}).json()['id']
    assert job(jid)['expires']==e['expires']
    epath=Path(asset(e['id'])['path']);ordinary=Path(asset(a['id'])['path'])
    work=data_dir()/'work'/jid;work.mkdir();(work/'captions.ass').write_text('derived')
    target=data_dir()/'renders'/f'{jid}.mp4';target.write_bytes(b'derived')
    with db() as c:
        c.execute('UPDATE assets SET expires=? WHERE id=?',(now-1,e['id']))
        c.execute("UPDATE jobs SET expires=?,status='done' WHERE id=?",(now-1,jid))
    assert client.get('/api/jobs/'+jid+'/media').status_code==410
    server.cleanup_expired()
    assert not epath.exists() and not target.exists() and not work.exists() and ordinary.exists()
    body=next(r for r in client.get('/api/projects').json() if r['id']==pid)
    assert not body['project']['subtitles']
    assert not body['project']['caption_memory']
    rev=body['revision'];server.cleanup_expired()
    assert next(r for r in client.get('/api/projects').json() if r['id']==pid)['revision']==rev


def test_real_render_audio_video_timing_and_effects(client,tmp_path):
    a,_=sample(client,tmp_path,color='red',duration=3)
    b,_=sample(client,tmp_path,audio=False,color='blue',duration=2)
    music,_=sample(client,tmp_path,video=False,duration=1)
    p=Project(clips=[Clip(asset=a['id'],start=.5,end=2.5,speed=2,mute=True,blur=Rect()),Clip(asset=b['id'],start=0,end=1.5,fit='cover',rotation=90,fade=.2)],
              subtitles=[Subtitle(start=0,end=.8,text='中文 {不能注入} \\N 测试')],title='真实导出',music=Music(asset=music['id'],start=.2,volume=.1),
              overlays=[Overlay(asset=a['id'],start=.2,duration=.6)],resolution=480,aspect='9:16',normalize_audio=True)
    jid=client.post('/api/jobs',json={'kind':'export','project':p.model_dump()}).json()['id'];update_job(jid,status='running')
    result=server.run_job(job(jid));target=data_dir()/'renders'/f'{jid}.mp4'
    assert result['duration']==pytest.approx(2.5,abs=.12)
    assert result['width']==480 and result['height']==852
    with av.open(str(target)) as container:
        assert len(container.streams.video)==1 and len(container.streams.audio)==1
        frames=list(container.decode(video=0));assert len(frames)>=60
        first=frames[5].to_ndarray(format='rgb24');last=frames[-10].to_ndarray(format='rgb24')
        assert first[:,:,0].mean()>first[:,:,2].mean()+30
        assert last[:,:,2].mean()>last[:,:,0].mean()+30
    update_job(jid,status='done',result=json.dumps(result))
    assert client.get('/api/jobs/'+jid+'/media',headers={'Range':'bytes=0-15'}).status_code==206
    saved=client.post('/api/jobs/'+jid+'/asset').json()
    assert saved['duration']==pytest.approx(2.5,abs=.12)
    assert saved['transcript'][0]['text']==p.subtitles[0].text
    assert client.post('/api/jobs/'+jid+'/asset').json()['id']==saved['id']
    assert not list((data_dir()/'work'/jid).glob('part-*.mp4'))


def test_silence_detects_real_gap(client,tmp_path):
    work=tmp_path/'silence-source';work.mkdir()
    run(['-f','lavfi','-i','sine=frequency=400:sample_rate=16000:duration=3','-af',"volume=0:enable='between(t,1,2)'",'sample.wav'],work)
    r=client.post('/api/assets?name=sample.wav',content=(work/'sample.wav').read_bytes())
    jid=client.post('/api/jobs',json={'kind':'silence','asset':r.json()['id']}).json()['id']
    result=server.run_job(job(jid));assert result['silences']
    assert result['silences'][0]['start']==pytest.approx(1,abs=.15)
    assert result['silences'][0]['end']==pytest.approx(2,abs=.15)


def test_many_short_clips_keep_transition_timing(client,tmp_path):
    red,_=sample(client,tmp_path,color='red',duration=1)
    blue,_=sample(client,tmp_path,color='blue',duration=1)
    p=Project(clips=[Clip(asset=(red if i%2==0 else blue)['id'],start=0,end=.33) for i in range(20)],watermark='',resolution=480)
    jid=client.post('/api/jobs',json={'kind':'export','project':p.model_dump()}).json()['id']
    result=server.run_job(job(jid));assert result['duration']==pytest.approx(6.6,abs=.12)
    with av.open(str(data_dir()/'renders'/f'{jid}.mp4')) as container:
        changes=[];previous=None
        for frame in container.decode(video=0):
            rgb=frame.to_ndarray(format='rgb24').mean(axis=(0,1))
            label='r' if rgb[0]>rgb[2] else 'b'
            if label!=previous:changes.append(float(frame.time));previous=label
    assert len(changes)==20
    assert max(abs(actual-i*.33) for i,actual in enumerate(changes))<.09


def test_provider_translation_validates_structure(client,tmp_path,monkeypatch):
    a,_=sample(client,tmp_path);p=Project(clips=[Clip(asset=a['id'],start=0,end=2)])
    import app.ai
    monkeypatch.setattr(app.ai,'chat',lambda *args:'["Hello"]')
    jid=client.post('/api/jobs',json={'kind':'translate','project':p.model_dump(),'subtitles':[{'start':0,'end':1,'text':'你好'}]}).json()['id']
    assert server.run_job(job(jid))['subtitles'][0]['text']=='Hello'
    monkeypatch.setattr(app.ai,'chat',lambda *args:'[]')
    with pytest.raises(ValueError):server.run_job(job(jid))


def test_caption_memory_round_trip_and_export_projection(client,tmp_path):
    from editor.media import write_ass
    a,_=sample(client,tmp_path)
    clip=Clip(asset=a['id'],start=1,end=2)
    p=Project(watermark='',clips=[clip],subtitles=[Subtitle(id='visible',start=0,end=1,text='保留的校对内容')],caption_memory=[
        CaptionAnchor(id='hidden',group_id='g1',clip_id=clip.id,start=0,end=1,text='裁掉但可恢复的内容'),
        CaptionAnchor(id='visible',group_id='g2',clip_id=clip.id,start=1,end=2,text='保留的校对内容')])
    response=client.post('/api/projects',json=p.model_dump());assert response.status_code==200,response.text
    saved=next(r for r in client.get('/api/projects').json() if r['id']==response.json()['id'])
    assert saved['project']['caption_memory']==p.model_dump()['caption_memory']
    ass=tmp_path/'captions.ass';write_ass(p,ass,960,540)
    assert '保留的校对内容' in ass.read_text(encoding='utf-8')
    assert '裁掉但可恢复的内容' not in ass.read_text(encoding='utf-8')
    invalid=p.model_dump();invalid['caption_memory'][0]['end']=3
    assert client.post('/api/projects',json=invalid).status_code==400
    invalid=p.model_dump();invalid['caption_memory'][0]['clip_id']='missing'
    assert client.post('/api/projects',json=invalid).status_code==400
    invalid=p.model_dump();invalid['caption_memory'][0]['id']='visible'
    assert client.post('/api/projects',json=invalid).status_code==400
