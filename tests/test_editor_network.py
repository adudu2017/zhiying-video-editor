import pytest
from fastapi.testclient import TestClient
from editor import server


@pytest.fixture
def network_client(tmp_path, monkeypatch):
    monkeypatch.setenv('EDITOR_DATA', str(tmp_path / 'editor'))
    monkeypatch.setenv('APP_DATA', str(tmp_path / 'platform'))
    monkeypatch.setenv('EDITOR_WORKER', 'false')
    monkeypatch.delenv('EDITOR_ALLOWED_HOSTS', raising=False)
    # This fixture supplies a real server-side socket address, independently of Host.
    async def lan_app(scope, receive, send):
        if scope['type'] == 'http':
            scope = {**scope, 'server': ('192.168.1.50', 5177)}
        await server.app(scope, receive, send)
    with TestClient(lan_app, base_url='http://192.168.1.50:5177') as client:
        yield client


def test_lan_read_and_same_origin_write(network_client):
    client = network_client
    assert client.get('/').status_code == 200
    token = client.get('/api/config').json()['token']
    response = client.post('/api/projects', json={}, headers={
        'Origin': 'http://192.168.1.50:5177', 'X-Editor-Token': token,
    })
    assert response.status_code == 200
    assert client.post('/api/projects', json={}, headers={'X-Editor-Token': 'wrong'}).status_code == 403
    assert client.post('/api/projects', json={}, headers={
        'Origin': 'http://evil.example', 'X-Editor-Token': token,
    }).status_code == 403


@pytest.mark.parametrize('host', ['evil.example', '192.168.1.51', '0.0.0.0'])
def test_unrelated_hosts_and_forwarded_spoof_rejected(network_client, host):
    response = network_client.get('/api/config', headers={
        'Host': host, 'X-Forwarded-Host': '192.168.1.50',
    })
    assert response.status_code == 403


def test_explicit_domain_allowlist(network_client, monkeypatch):
    monkeypatch.setenv('EDITOR_ALLOWED_HOSTS', 'editor.company.example, *')
    assert network_client.get('/api/config', headers={'Host': 'editor.company.example'}).status_code == 200
    assert network_client.get('/api/config', headers={'Host': 'other.example'}).status_code == 403


def test_enterprise_address_and_current_policy(network_client, monkeypatch):
    monkeypatch.setenv('EDITOR_ALLOWED_HOSTS', '99.14.229.113')
    headers = {'Host': '99.14.229.113:5177'}
    response = network_client.get('/healthz', headers=headers)
    assert response.status_code == 200
    assert response.json()['network_policy'] == 'lan-v2'
    token = network_client.get('/api/config', headers=headers).json()['token']
    assert network_client.post('/api/projects', json={}, headers={
        **headers, 'Origin': 'http://99.14.229.113:5177', 'X-Editor-Token': token,
    }).status_code == 200


def test_repair_legacy_policy_is_idempotent_and_keeps_write_guards():
    from pathlib import Path
    from editor.repair_lan import repair
    source = Path(server.__file__).read_text(encoding='utf-8')
    start = source.index('    host=request.url.hostname', source.index('async def protect'))
    end = source.index("    origin=request.headers.get('origin')", start)
    old = source[:start] + """    host=request.url.hostname
    if host not in ('127.0.0.1','localhost','::1','testserver'):
        return JSONResponse({'detail':'本地剪辑服务仅接受本机访问'},403)
""" + source[end:]
    old = old.replace('import ipaddress\n', '')
    fixed = repair(old)
    assert '本地剪辑服务仅接受本机访问' not in fixed
    assert 'import ipaddress' in fixed
    assert "'network_policy':'lan-v2'" in fixed
    assert "origin!=str(request.base_url).rstrip('/')" in fixed
    assert "secrets.compare_digest(request.headers.get('x-editor-token',''),TOKEN)" in fixed
    assert repair(fixed) == fixed
