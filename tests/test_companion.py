import json
import pytest
from fastapi.testclient import TestClient
from editor import server, companion


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setenv('EDITOR_COMPANION', '1')
    monkeypatch.setenv('EDITOR_DATA', str(tmp_path/'editor'))
    monkeypatch.setenv('APP_DATA', str(tmp_path/'platform'))
    monkeypatch.setenv('EDITOR_WORKER', 'false')
    companion.reset_for_tests()
    with TestClient(server.app, base_url='http://127.0.0.1:17877', client=('127.0.0.1', 12345)) as c:
        yield c


def pair(c, origin='https://editor.example.test'):
    code=companion.new_code()
    r=c.post('/agent/pair', headers={'Origin':origin}, json={'code':code})
    assert r.status_code==200, r.text
    return r.json()


def test_pairing_origin_binding_and_restart(local):
    assert local.get('/api/assets').status_code==401
    result=pair(local)
    headers={'Origin':'https://editor.example.test','Authorization':'Bearer '+result['token']}
    assert local.get('/api/assets',headers=headers).status_code==200
    assert local.get('/api/assets',headers={**headers,'Origin':'https://evil.test'}).status_code==401
    companion.reset_for_tests()
    assert local.get('/api/assets',headers=headers).status_code==200
    r=local.get('/api/config',headers=headers)
    assert r.json()['token']==''
    assert r.headers['access-control-allow-origin']=='https://editor.example.test'


def test_pair_code_single_use_rate_limit_and_host(local):
    code=companion.new_code()
    assert local.post('/agent/pair',headers={'Origin':'null'},json={'code':code}).status_code==403
    assert local.post('/agent/pair',headers={'Origin':'https://ok.test'},json={'code':code}).status_code==200
    assert local.post('/agent/pair',headers={'Origin':'https://other.test'},json={'code':code}).status_code==403
    for _ in range(10):local.post('/agent/pair',headers={'Origin':'https://evil.test'},json={'code':'000000'})
    assert local.post('/agent/pair',headers={'Origin':'https://evil.test'},json={'code':'000000'}).status_code==429
    assert local.get('/agent/health',headers={'Host':'evil.test'}).status_code==403
    assert local.get('/connect',headers={'Sec-Fetch-Site':'cross-site','Sec-Fetch-Mode':'cors'}).status_code==403
    assert local.get('/connect',headers={'Sec-Fetch-Site':'cross-site','Sec-Fetch-Mode':'navigate'}).status_code==200


def test_preflight_media_scope_and_revoke(local):
    origin='https://editor.example.test'; session=pair(local,origin)
    headers={'Origin':origin,'Authorization':'Bearer '+session['token']}
    r=local.options('/api/assets',headers={'Origin':origin,'Access-Control-Request-Method':'POST','Access-Control-Request-Private-Network':'true'})
    assert r.status_code==204
    assert r.headers['access-control-allow-private-network']=='true'
    # Media tickets must never grant read access to project/config APIs.
    assert local.get('/api/config?local_media='+session['media_token'],headers={'Origin':origin}).status_code==401
    assert local.get('/api/assets/'+'a'*24+'/cover?local_media='+session['media_token'],headers={'Origin':origin}).status_code!=401
    assert local.post('/agent/revoke',headers=headers).status_code==200
    assert local.get('/api/assets',headers=headers).status_code==401


def test_media_expiry_refresh_and_local_control_csrf(local):
    import time
    origin='https://editor.example.test';session=pair(local,origin)
    headers={'Origin':origin,'Authorization':'Bearer '+session['token']}
    media='/api/assets/'+'a'*24+'/cover?local_media='+session['media_token']
    assert local.get(media,headers={'Origin':'https://evil.test'}).status_code==401
    local.post('/agent/session',headers=headers,json={})
    assert local.get(media,headers={'Origin':origin}).status_code!=401, 'other tabs remain authorized'
    values=companion.sessions()
    for ticket in values[origin]['media']:ticket['expires']=time.time()-1
    companion.save_sessions(values)
    assert local.get(media,headers={'Origin':origin}).status_code==401
    assert local.post('/agent/local-reset',headers={'Origin':'https://evil.test'}).status_code==403
    assert local.post('/agent/local-stop',headers={'Origin':'https://evil.test'}).status_code==403
    assert local.post('/api/jobs/'+'a'*24+'/publish',headers=headers,json={}).status_code==409


def test_remote_client_cannot_use_loopback_api(tmp_path,monkeypatch):
    monkeypatch.setenv('EDITOR_COMPANION','1')
    monkeypatch.setenv('EDITOR_DATA',str(tmp_path/'local'))
    monkeypatch.setenv('APP_DATA',str(tmp_path/'platform'))
    monkeypatch.setenv('EDITOR_WORKER','false')
    with TestClient(server.app,base_url='http://127.0.0.1:17877',client=('192.168.1.12',3000)) as c:
        assert c.get('/agent/health').status_code==403


def test_legacy_server_does_not_expose_pairing(tmp_path,monkeypatch):
    monkeypatch.delenv('EDITOR_COMPANION',raising=False)
    monkeypatch.setenv('EDITOR_DATA',str(tmp_path/'local'))
    monkeypatch.setenv('APP_DATA',str(tmp_path/'platform'))
    monkeypatch.setenv('EDITOR_WORKER','false')
    with TestClient(server.app) as c:
        assert c.get('/agent/health').status_code==404
        assert c.get('/connect').status_code==404


def test_upgrade_stop_refuses_active_job_and_quiesces(local,monkeypatch):
    import time
    session=pair(local);auth={'Origin':'https://editor.example.test','Authorization':'Bearer '+session['token']}
    submitted=local.post('/api/jobs',headers=auth,json={'kind':'demo'}).json()
    assert local.post('/agent/local-stop',headers={'Origin':'http://127.0.0.1:17877'}).status_code==409
    local.post('/api/jobs/'+submitted['id']+'/cancel',headers=auth)
    called=[];monkeypatch.setattr(server.app.state,'companion_shutdown',lambda:called.append(True),raising=False)
    assert local.post('/agent/local-stop',headers={'Origin':'http://127.0.0.1:17877'}).status_code==200
    assert local.post('/api/jobs',headers=auth,json={'kind':'demo'}).status_code==503
    time.sleep(.55)
    assert called==[True]


def test_portal_has_no_compute_routes(tmp_path,monkeypatch):
    monkeypatch.setenv('APP_DATA',str(tmp_path/'portal'))
    from editor.portal import app
    with TestClient(app) as c:
        assert c.get('/api/runtime').json()['mode']=='companion'
        assert c.post('/api/jobs',json={'kind':'demo'}).status_code==404
        assert c.get('/api/assets').status_code==404
        assert c.get('/downloads/../../pyproject.toml').status_code==404


def test_portal_stream_publish_withdraw_and_wrong_secret(tmp_path,monkeypatch):
    monkeypatch.setenv('APP_DATA',str(tmp_path/'portal'))
    from editor.portal import app
    with TestClient(app) as c:
        csrf=c.get('/api/portal-config').json()['token']
        body={'title':'test','category':'training','format':'mp4','size':5,'duration':2}
        assert c.post('/api/transfers',json=body).status_code==403
        claim=c.post('/api/transfers',headers={'X-Portal-Token':csrf},json=body).json()
        url='/api/transfers/'+claim['id'];auth={'Authorization':'Bearer '+claim['secret']}
        assert c.put(url+'/media',content=b'12345').status_code==403
        assert c.put(url+'/media',headers=auth,content=b'12').status_code==400
        assert c.put(url+'/media',headers=auth,content=b'123456').status_code==413
        assert c.put(url+'/media',headers=auth,content=b'12345').status_code==200
        listing=c.get('/api/published-exports').json();assert len(listing)==1
        assert c.get(listing[0]['url']).content==b'12345'
        assert c.post(url+'/withdraw',headers=auth).status_code==200
        assert c.get(listing[0]['url']).status_code==404
        assert c.get('/api/published-exports').json()==[]
