import json
import pytest
from fastapi.testclient import TestClient
from app.main import app, byte_range
from app.core import password_hash, db
from app import ai


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('APP_DATA', str(tmp_path))
    monkeypatch.setenv('ADMIN_PASSWORD_HASH', password_hash('correct-long-test-password'))
    monkeypatch.setenv('STORAGE_BACKEND','local')
    monkeypatch.setenv('COOKIE_SECURE','false')
    monkeypatch.setenv('WORKER_ENABLED','false')
    monkeypatch.setenv('APP_ORIGIN','http://testserver')
    monkeypatch.setenv('ASR_ENABLED','false')
    for key in ('LLM_API_KEY','LLM_MODEL','EMBEDDING_MODEL','EMBEDDING_BASE_URL'):
        monkeypatch.delenv(key,raising=False)
    monkeypatch.setattr('app.main.probe',lambda _:60.0)
    with TestClient(app) as c:
        c.headers['X-Requested-With']='video-platform'
        yield c


def login(client):
    assert client.post('/api/login',json={'password':'correct-long-test-password'}).status_code==200


def asset(client):
    login(client)
    response=client.post('/api/videos',params={'title':'验收操作培训','filename':'test.mp4'},content=b'0123456789')
    assert response.status_code==200, response.text
    vid=response.json()['id']
    r=client.put('/api/videos/'+vid+'/transcript',json={'segments':[
        {'start_ms':1000,'end_ms':8000,'text':'项目验收前需要检查测试报告和回退方案。'},
        {'start_ms':10000,'end_ms':20000,'text':'回退方案必须明确触发条件与执行负责人。'}]})
    assert r.status_code==200
    return vid


def test_private_auth_and_csrf(client):
    assert client.get('/api/videos').status_code==401
    assert client.post('/api/login',headers={'Origin':'https://evil.example'},json={'password':'correct-long-test-password'}).status_code==403
    assert client.post('/api/login',json={'password':'wrong'}).status_code==401
    login(client)
    assert client.get('/api/videos').status_code==200
    assert client.post('/api/logout').status_code==200
    assert client.get('/api/status').status_code==401


def test_login_throttle(client):
    for _ in range(10):
        assert client.post('/api/login',json={'password':'wrong'}).status_code==401
    assert client.post('/api/login',json={'password':'correct-long-test-password'}).status_code==429


def test_upload_playback_and_range(client):
    vid=asset(client)
    r=client.get('/api/videos/'+vid+'/media',headers={'Range':'bytes=2-5'})
    assert r.status_code==206 and r.content==b'2345'
    assert r.headers['content-range']=='bytes 2-5/10'
    assert client.get('/api/videos/'+vid+'/media',headers={'Range':'bytes=-3'}).content==b'789'
    assert client.get('/api/videos/'+vid+'/media',headers={'Range':'bytes=12-20'}).status_code==416
    assert client.get('/api/videos/'+vid+'/subtitles').text.startswith('WEBVTT')
    assert 'object_key' not in client.get('/api/videos/'+vid).json()


@pytest.mark.parametrize('header', ['bytes=-0','bytes=4-2','bytes=1-2,4-5','bytes=-','unknown'])
def test_bad_ranges(header):
    with pytest.raises(ValueError):
        byte_range(header,10)


def test_transcript_bounds_and_invalidation(client):
    vid=asset(client)
    assert client.put('/api/videos/'+vid+'/transcript',json={'segments':[{'start_ms':9000,'end_ms':3000,'text':'bad'}]}).status_code==422
    assert client.put('/api/videos/'+vid+'/transcript',json={'segments':[{'start_ms':0,'end_ms':90000,'text':'bad'}]}).status_code==422
    with db() as c:
        c.execute("UPDATE videos SET summary='old',chapters='[]' WHERE id=?",(vid,))
    client.put('/api/videos/'+vid+'/transcript',json={'segments':[{'start_ms':0,'end_ms':9000,'text':'新的制度'}]})
    result=client.get('/api/videos/'+vid).json()
    assert result['summary']=='' and result['transcript_version']==2
    assert client.get('/api/search',params={'q':'回退'}).json()['results']==[]


def test_search_and_missing_ai(client):
    vid=asset(client)
    rows=client.get('/api/search',params={'q':'回退方案'}).json()['results']
    assert rows and rows[0]['video_id']==vid
    assert client.get('/api/search',params={'q':'回退','video_id':'other'}).json()['results']==[]
    assert client.post('/api/ask',json={'question':'回退方案'}).status_code==503
    assert client.post('/api/ask',json={'question':'外星科技'}).json()['citations']==[]
    assert client.post('/api/videos/'+vid+'/jobs',json={'kind':'transcribe'}).status_code==503


def test_answer_rejects_fabricated_citation(client,monkeypatch):
    asset(client)
    monkeypatch.setattr(ai,'chat',lambda *args:json.dumps({'answer':'假的答案','citation_ids':['made-up']}))
    assert client.post('/api/ask',json={'question':'回退方案'}).status_code==503


def test_answer_server_resolves_evidence(client,monkeypatch):
    vid=asset(client)
    def fake_chat(system,prompt):
        evidence=json.loads(prompt)['evidence'][0]
        return json.dumps({'answer':'需要明确触发条件。','citation_ids':[evidence['id']]})
    monkeypatch.setattr(ai,'chat',fake_chat)
    r=client.post('/api/ask',json={'question':'回退方案'}).json()
    assert r['citations'][0]['video_id']==vid
    assert isinstance(r['citations'][0]['start_ms'],int)


def test_failed_cos_never_silently_stores_locally(client,monkeypatch):
    login(client)
    monkeypatch.setenv('STORAGE_BACKEND','cos')
    monkeypatch.delenv('COS_BUCKET',raising=False)
    r=client.post('/api/videos',params={'title':'x','filename':'test.mp4'},content=b'data')
    assert r.status_code==503


def test_job_serialization(client,monkeypatch):
    vid=asset(client)
    monkeypatch.setenv('LLM_BASE_URL','https://example.invalid/v1')
    monkeypatch.setenv('LLM_API_KEY','test-key')
    monkeypatch.setenv('LLM_MODEL','test-model')
    assert client.post('/api/videos/'+vid+'/jobs',json={'kind':'summarize'}).status_code==200
    assert client.post('/api/videos/'+vid+'/jobs',json={'kind':'summarize'}).status_code==409
    assert client.put('/api/videos/'+vid+'/transcript',json={'segments':[{'start_ms':0,'end_ms':1000,'text':'changed'}]}).status_code==409
