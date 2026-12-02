import importlib
from pathlib import Path
import subprocess
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from proctor.engine import advance, camera_observation, audio_observation

FIXTURES = Path(__file__).parent / 'proctor_fixtures'

@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setenv('PROCTOR_DATA',str(tmp_path))
    from proctor import server
    server=importlib.reload(server)
    with TestClient(server.app) as client:
        token=client.get('/api/bootstrap').json()['token']
        client.headers.update({'x-proctor-token':token})
        yield client,server

def real(client):
    r=client.post('/api/attempts',json={'name':'集成测试','mode':'real','consent':True})
    assert r.status_code==200,r.text
    return r.json()['id']

def test_real_detector_blank_one_multiple_dark():
    raw=(FIXTURES/'face.jpg').read_bytes()
    assert camera_observation(raw)['face_count']==1
    face=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
    double=np.concatenate([face,face],axis=1)
    assert camera_observation(cv2.imencode('.jpg',double)[1].tobytes())['face_count']==2
    blank=np.full((480,640,3),180,np.uint8)
    assert camera_observation(cv2.imencode('.jpg',blank)[1].tobytes())['face_count']==0
    dark=camera_observation(cv2.imencode('.jpg',np.zeros_like(blank))[1].tobytes())
    assert dark['dark'] and dark['face_count'] is None

def test_real_vad_speech_silence_and_invalid():
    assert not audio_observation(bytes(32000))['speech']
    raw=np.frombuffer((FIXTURES/'speech.raw').read_bytes(),dtype='<i2')
    pcm=np.resize(np.repeat(raw,2),16000).astype('<i2').tobytes()
    assert audio_observation(pcm)['speech']
    with pytest.raises(ValueError):audio_observation(b'bad')

def test_temporal_threshold_dedup_recovery_quality_and_gap():
    states={};opened=[]
    for t in range(0,15000,1000):
        opened+=advance(states,'camera',{'dark':False,'face_count':0},t)
    assert len(opened)==1 and opened[0][:3]==('open','face_missing',0)
    assert advance(states,'camera',{'dark':False,'face_count':1},15000)[0][:3]==('close','face_missing',15000)
    states={}
    for t in range(0,9000,1000):advance(states,'camera',{'dark':False,'face_count':0},t)
    assert not advance(states,'camera',{'dark':False,'face_count':0},14000)
    assert states['face_missing']['since']==14000
    states={};events=[]
    for t in range(0,16000,1000):events+=advance(states,'camera',{'dark':True,'face_count':None},t)
    assert [e[1] for e in events]==['camera_dark']

def test_simulation_full_rule_pipeline_and_review(service):
    client,server=service
    aid=client.post('/api/simulate').json()['id']
    d=client.get('/api/attempts/'+aid).json()
    assert d['mode']=='simulation' and d['status']=='finished' and not d['recordings']
    expected={'face_missing':(5000,18000,15000),'multiple_faces':(25000,32000,28000),'camera_dark':(38000,44000,41000),'speech':(48000,61000,56000),'page_hidden':(65000,73000,70000),'screen_lost':(77000,82000,77000)}
    assert len(d['events'])==6
    for e in d['events']:
        assert (e['start'],e['end'],e['created'])==expected[e['kind']]
        assert e['status']=='待复核'
    eid=d['events'][0]['id']
    for status in ['证据不足','正常行为']:
        assert client.post('/api/events/'+eid+'/review',json={'status':status,'note':'自动化测试：核对模拟场景'}).status_code==200
    d=client.get('/api/attempts/'+aid).json()
    assert len(d['reviews'])==2 and d['events'][0]['status']=='正常行为'

def test_api_real_inference_validation_and_finish(service):
    client,_=service;aid=real(client)
    r=client.post(f'/api/attempts/{aid}/camera',content=(FIXTURES/'face.jpg').read_bytes())
    assert r.status_code==200 and r.json()['observation']['face_count']==1
    assert client.post(f'/api/attempts/{aid}/camera',content=b'bad').status_code==400
    assert client.post(f'/api/attempts/{aid}/audio',content=bytes(32000)).json()['observation']['speech'] is False
    assert client.post(f'/api/attempts/{aid}/audio',content=bytes(32002)).status_code==413
    r=client.post(f'/api/attempts/{aid}/telemetry',json={'hidden':False,'camera':True,'mic':True,'screen':False})
    assert r.status_code==200
    assert client.get('/api/attempts/'+aid).json()['events'][0]['kind']=='screen_lost'
    client.post(f'/api/attempts/{aid}/finish')
    assert client.post(f'/api/attempts/{aid}/camera',content=b'bad').status_code==409

def test_real_pixels_trigger_absence_and_multiple_faces(service):
    """Use actual model outputs, not fabricated face counts, through temporal rules."""
    client,server=service;aid=real(client)
    face=cv2.imdecode(np.frombuffer((FIXTURES/'face.jpg').read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    images={'normal':face,'absent':np.full((480,640,3),180,np.uint8),'multiple':np.concatenate([face,face],axis=1)}
    encoded={k:cv2.imencode('.jpg',v)[1].tobytes() for k,v in images.items()}
    counts={k:camera_observation(v) for k,v in encoded.items()}
    assert [counts[k]['face_count'] for k in ['normal','absent','multiple']]==[1,0,2]
    for sec in range(25):
        key='absent' if 1<=sec<13 else 'multiple' if 15<=sec<20 else 'normal'
        r=server.observe(aid,'camera',counts[key],encoded[key],simulation_ms=sec*1000)
        if sec==11:assert r['rule_progress']['face_missing']['open']
    server.finish_attempt(aid)
    events=client.get('/api/attempts/'+aid).json()['events']
    assert [(e['kind'],e['start'],e['created'],e['end']) for e in events]==[('face_missing',1000,11000,13000),('multiple_faces',15000,18000,20000)]
    assert all(e['evidence'] for e in events)
    for e in events:assert client.get('/api/events/'+e['id']+'/image').status_code==200

def test_local_boundary_and_consent(service):
    client,_=service
    assert client.post('/api/attempts',json={'mode':'real'}).status_code==400
    assert client.post('/api/simulate',headers={'x-proctor-token':'bad'}).status_code==403
    assert client.post('/api/simulate',headers={'origin':'https://third-party.example'}).status_code==403
    assert client.get('/api/bootstrap',headers={'host':'evil.example'}).status_code==403

def test_health_gap_is_not_absence(service):
    client,server=service;aid=real(client)
    with server.connect() as c:c.execute('UPDATE attempts SET started=started-20 WHERE id=?',(aid,))
    d=client.get('/api/attempts/'+aid).json()
    assert {e['kind'] for e in d['events']}=={'connection_lost','camera_analysis_lost','audio_analysis_lost'}

def test_recording_order_retry_range_completeness_and_decode(service,tmp_path):
    import imageio_ffmpeg
    exe=imageio_ffmpeg.get_ffmpeg_exe();sample=tmp_path/'generated.webm'
    subprocess.run([exe,'-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc=size=320x240:rate=10','-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','3','-c:v','libvpx','-b:v','250k','-c:a','libopus',str(sample)],check=True)
    raw=sample.read_bytes();client,server=service;aid=real(client);base=f'/api/attempts/{aid}/recordings/camera'
    chunks=[raw[:len(raw)//2],raw[len(raw)//2:]];headers={'content-type':'video/webm'}
    assert client.post(base+'/chunks/1',content=chunks[1],headers=headers).status_code==409
    assert client.post(base+'/chunks/0',content=chunks[0],headers=headers).status_code==200
    assert client.post(base+'/chunks/0',content=chunks[0],headers=headers).json()['duplicate']
    assert client.post(base+'/chunks/0',content=b'changed',headers=headers).status_code==409
    assert client.post(base+'/complete?expected_chunks=2').status_code==409
    assert client.post(base+'/chunks/1',content=chunks[1],headers=headers).status_code==200
    assert client.post(base+'/complete?expected_chunks=2').status_code==200
    assert client.get(f'/api/attempts/{aid}/media/camera').content==raw
    r=client.get(f'/api/attempts/{aid}/media/camera',headers={'range':'bytes=0-99'})
    assert r.status_code==206 and r.content==raw[:100]
    subprocess.run([exe,'-hide_banner','-loglevel','error','-i',str(server.DATA/aid/'camera.media'),'-f','null','-'],check=True)
    assert client.get('/api/attempts/'+aid).json()['recordings'][0]['complete']==1

def test_interrupted_session_marked_on_restart(service):
    client,server=service;aid=real(client)
    importlib.reload(server)
    with server.connect() as c:assert c.execute('SELECT status FROM attempts WHERE id=?',(aid,)).fetchone()[0]=='interrupted'
