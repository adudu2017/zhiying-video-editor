import errno
import threading
import pytest
from test_editor import client, sample
from editor import server
from editor.asr_feedback import describe_error
from editor.store import job, update_job


@pytest.mark.parametrize('error,code', [
    (ValueError('素材没有音轨'), 'no_audio'),
    (ValueError('没有识别到有效语音，请检查音轨或手动导入字幕'), 'no_speech'),
    (ModuleNotFoundError('faster_whisper'), 'runtime_missing'),
    (MemoryError(), 'memory'),
    (RuntimeError('std::bad_alloc'), 'memory'),
    (OSError(errno.ENOSPC, 'disk full'), 'disk_full'),
    (PermissionError('private path'), 'permission'),
    (ValueError('考试素材已超过七天留存期'), 'expired'),
    (ValueError('媒体处理失败；本地日志已保留'), 'decode'),
    (ValueError('媒体处理超过时限'), 'timeout'),
    (RuntimeError('sensitive internal exception'), 'unknown'),
])
def test_actionable_errors(error, code):
    result = describe_error(error)
    assert result['code'] == code
    assert result['action']
    assert 'sensitive' not in str(result)
    assert 'private path' not in str(result)


def test_model_availability_explained(client, monkeypatch, tmp_path):
    monkeypatch.setenv('EDITOR_ASR_MODEL', str(tmp_path/'missing-model'))
    response = client.get('/api/config').json()
    assert not response['asr']
    assert response['asr_unavailable']['code'] == 'model_missing'


def test_worker_feedback_and_duplicate_submission(client, tmp_path, monkeypatch):
    a, _ = sample(client, tmp_path, duration=.5)
    first = client.post('/api/jobs', json={'kind': 'asr', 'asset': a['id']}).json()['id']
    duplicate = client.post('/api/jobs', json={'kind': 'asr', 'asset': a['id']}).json()['id']
    assert duplicate == first
    stop = threading.Event()

    def fail(_):
        stop.set()
        raise MemoryError('private model path must not reach the browser')

    monkeypatch.setattr(server, 'run_job', fail)
    server.worker(stop)
    assert job(first)['status'] == 'failed'
    for row in (client.get('/api/jobs').json()[0], client.get('/api/tasks').json()['items'][0], client.get('/api/jobs/'+first).json()):
        assert row['failure']['code'] == 'memory'
        assert row['failure']['action']
        assert row['asset'] == a['id']
        assert 'body' not in row
        assert 'private model path' not in str(row)
    retry = client.post('/api/jobs', json={'kind': 'asr', 'asset': a['id']}).json()['id']
    assert retry != first
    client.post('/api/jobs/'+retry+'/cancel')
    assert client.get('/api/jobs/'+retry).json()['failure']['code'] == 'cancelled'
    update_job(retry, expires=1, stage='留存已到期')
    expired = client.get('/api/jobs/'+retry).json()
    assert expired['failure']['code'] == 'expired'
    assert expired['result'] == {} and expired['asset'] is None
