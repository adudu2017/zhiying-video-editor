import time
from test_companion import local,pair
from editor import companion


def test_session_refresh_slides_expiry_and_reuses_media_ticket(local):
    origin='https://editor.example.test';paired=pair(local,origin)
    headers={'Origin':origin,'Authorization':'Bearer '+paired['token']}
    values=companion.sessions();values[origin]['expires']=time.time()+100
    companion.save_sessions(values)
    for _ in range(60):
        r=local.post('/agent/session',headers=headers,json={'media_token':paired['media_token']})
        assert r.status_code==200 and r.json()['media_token']==paired['media_token']
    values=companion.sessions()
    assert len(values[origin]['media'])==1
    assert values[origin]['expires']>time.time()+29*86400
    companion.reset_for_tests()
    assert local.get('/api/assets',headers=headers).status_code==200
    local.post('/agent/revoke',headers=headers)
    assert local.post('/agent/session',headers=headers,json={}).status_code==401


def test_expired_pairing_is_not_silently_resurrected(local):
    origin='https://editor.example.test';paired=pair(local,origin)
    values=companion.sessions();values[origin]['expires']=time.time()-1;companion.save_sessions(values)
    assert local.post('/agent/session',headers={'Origin':origin,'Authorization':'Bearer '+paired['token']},json={}).status_code==401


def test_portal_compatibility_floor_is_not_release_number(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from editor.portal import app
    monkeypatch.setenv('APP_DATA',str(tmp_path/'portal'))
    with TestClient(app) as client:
        runtime=client.get('/api/runtime').json()
        assert runtime['minimum_version']=='1.1.0' and runtime['latest_version']=='1.1.2'
