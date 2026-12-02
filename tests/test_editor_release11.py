import io
import json
from types import SimpleNamespace
import av
import numpy as np
import pytest
import zipfile
from fastapi.testclient import TestClient
from test_editor import client, sample
from test_companion import local, pair
from editor import server, companion
from editor.domain import AudioTrack, Project, Clip
from editor.media import run
from editor.store import job, update_job, data_dir
from editor.asr_sensevoice import subtitle_rows, sentence_rows


def test_sentence_boundaries_and_simplified_auto():
    text='我們先將素材導入到編輯器，然後調整畫面和聲音並添加字幕，最後完成課程的編輯。'
    result=SimpleNamespace(text=text,tokens=list(text),timestamps=[i*.18 for i in range(len(text))],durations=[.18]*len(text),lang='zh')
    rows=subtitle_rows(result,0,len(text)*.18,'auto')
    assert ''.join(r['text'] for r in rows)=='我们先将素材导入到编辑器，然后调整画面和声音并添加字幕，最后完成课程的编辑。'
    assert len(rows)<=2
    assert all(r['text'][-1] in '，。' for r in rows)
    merged=sentence_rows([{'start':0,'end':.6,'text':'我們先'}, {'start':.8,'end':2,'text':'導入素材。'}, {'start':2.1,'end':3,'text':'開始編輯。'}])
    assert [r['text'] for r in merged]==['我们先导入素材。','开始编辑。']
    assert merged[0]['start']==0 and merged[0]['end']==2
    assert len(sentence_rows([{'start':0,'end':1,'text':'一句'}, {'start':5,'end':6,'text':'另一句'}]))==2


def test_multitrack_real_mix_mp4_mp3_and_download(client,tmp_path):
    visual,_=sample(client,tmp_path,duration=4)
    voice,_=sample(client,tmp_path,video=False,duration=2)
    effect=tmp_path/'effect.wav'
    run(['-f','lavfi','-i','sine=frequency=880:sample_rate=48000:duration=1','-c:a','pcm_s16le',str(effect)],tmp_path)
    fx=client.post('/api/assets?name=effect.wav',content=effect.read_bytes()).json()
    tracks=[AudioTrack(asset=voice['id'],source_start=.2,source_end=.6,start=.5,duration=3,loop=True,volume=.4), AudioTrack(asset=fx['id'],role='effect',source_end=.4,start=2,duration=.4,volume=.6)]
    project=Project(name='多音轨测试',clips=[Clip(asset=visual['id'],end=4,mute=True)],audio_tracks=tracks,watermark='')
    saved=client.post('/api/projects',json=project.model_dump());assert saved.status_code==200,saved.text
    assert len(saved.json()['project']['audio_tracks'])==2
    assert client.delete('/api/assets/'+voice['id']).status_code==409
    for kind,ext in [('export','mp4'),('audio_export','mp3')]:
        response=client.post('/api/jobs',json={'kind':kind,'project':project.model_dump()});assert response.status_code==200,response.text
        jid=response.json()['id'];result=server.run_job(job(jid));update_job(jid,status='done',result=json.dumps(result))
        output=data_dir()/'renders'/f'{jid}.{ext}'
        with av.open(str(output)) as container:
            stream=container.streams.audio[0];rate=stream.rate
            audio=np.concatenate([f.to_ndarray() for f in container.decode(audio=0)],axis=1).mean(axis=0)
        def power(t):return float(np.sqrt(np.mean(audio[int(t*rate):int((t+.08)*rate)]**2)))
        assert power(.1)<.002 and power(1)>.01 and power(3)>.01
        def frequency(t,f):
            a=audio[int(t*rate):int((t+.1)*rate)]
            return abs(np.fft.rfft(a)[round(f*len(a)/rate)])
        assert frequency(2.1,880)>10*max(.0001,frequency(1.1,880))
        download=client.get(f'/api/jobs/{jid}/media?download=1')
        assert download.status_code==200 and download.headers['content-disposition'].startswith('attachment;')
        assert len(download.content)==output.stat().st_size
        assert client.get(f'/api/jobs/{jid}/media',headers={'Range':'bytes=0-31'}).status_code==206
    with pytest.raises(ValueError):AudioTrack(asset=voice['id'],source_end=1,duration=2)


def test_companion_browser_media_policy(local):
    session=pair(local)
    response=local.get('/api/assets/'+'a'*24+'/cover?local_media='+session['media_token'],headers={'Origin':'https://editor.example.test'})
    assert "media-src 'self'" in response.headers['content-security-policy']
    assert response.headers['access-control-allow-origin']=='https://editor.example.test'
    assert local.get('/api/config?local_media='+session['media_token']).status_code==401


def test_offline_installer_is_static_complete_zip(tmp_path,monkeypatch):
    from editor.portal import app
    import hashlib
    monkeypatch.setenv('EDITOR_DOWNLOADS',str(tmp_path));monkeypatch.setenv('APP_DATA',str(tmp_path/'portal'))
    archive=tmp_path/'zhiying-install.zip'
    with zipfile.ZipFile(archive,'w') as z:
        z.writestr('zhiying-install/install.bat','@echo off')
        z.writestr('zhiying-install/zhiying-companion-setup.exe',b'fixture')
    data=archive.read_bytes()
    manifest={'filename':archive.name,'version':'1.1.2','size':len(data),'sha256':hashlib.sha256(data).hexdigest()}
    (tmp_path/'offline-manifest.json').write_text(json.dumps(manifest))
    with TestClient(app,base_url='https://video.example.test') as c:
        info=c.get('/api/installer').json()
        assert info['available'] and info['installation']=='offline' and info['size']==len(data)
        response=c.get(info['url']);assert response.content==data
        assert response.headers['cache-control']=='no-cache'
        assert c.head(info['url']).status_code in (200,405)
        response=c.get(info['url'],headers={'Range':'bytes=0-31'})
        assert response.status_code==206 and response.content==data[:32]
        assert 'direct_url' not in info
        archive.unlink()
        assert not c.get('/api/installer').json()['available']
        assert c.get(info['url']).status_code==503
        (tmp_path/'offline-manifest.json').write_text('{bad json')
        assert not c.get('/api/installer').json()['available']
