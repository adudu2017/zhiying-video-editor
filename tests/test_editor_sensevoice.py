from types import SimpleNamespace
import pytest
from test_editor import client, sample
from editor import server, asr_sensevoice
from editor.store import asset, job, update_job


def test_timestamp_alignment_and_itn_fallback():
    result=SimpleNamespace(text='學習。中文。',tokens=['學','習','。','中','文','。'],timestamps=[.2,.4,.5,.8,1.,1.1],durations=[],lang='<|zh|>')
    rows=asr_sensevoice.subtitle_rows(result,10,2,'auto')
    assert rows==[{'start':10.2,'end':10.8,'text':'学习。'},{'start':10.8,'end':12.,'text':'中文。'}]
    result.text='学习 2026 年。'
    rows=asr_sensevoice.subtitle_rows(result,10,2,'zh')
    assert rows==[{'start':10.,'end':12.,'text':'学习 2026 年。'}]
    result.text='<|nospeech|>'
    assert asr_sensevoice.subtitle_rows(result,10,2,'zh')==[]


def test_weight_limit_and_complete_files(tmp_path,monkeypatch):
    for file in asr_sensevoice.FILES:(tmp_path/file).write_bytes(b'12')
    assert asr_sensevoice.ready(tmp_path)
    monkeypatch.setattr(asr_sensevoice,'MAX_MODEL_BYTES',5)
    assert not asr_sensevoice.ready(tmp_path)
    (tmp_path/'tokens.txt').unlink()
    assert not asr_sensevoice.ready(tmp_path)


def test_sensevoice_worker_success_and_cancel_preserve_original(client,tmp_path,monkeypatch):
    a,_=sample(client,tmp_path,duration=1)
    folder=tmp_path/'sensevoice-small-int8';folder.mkdir()
    for file in asr_sensevoice.FILES:(folder/file).write_bytes(b'12')
    monkeypatch.setattr(server,'model_path',lambda profile='default':folder)
    def run(path,directory,language,check,progress):
        check();progress(.5)
        return {'subtitles':[{'start':.1,'end':.8,'text':'中文培训'}],'language':'zh','model':'sensevoice-small-int8'}
    monkeypatch.setattr(asr_sensevoice,'transcribe',run)
    j=client.post('/api/jobs',json={'kind':'asr','asset':a['id'],'asr_model':'sensevoice'}).json()
    result=server.run_job(job(j['id']))
    assert result['model']=='sensevoice-small-int8'
    assert asset(a['id'])['transcript'][0]['text']=='中文培训'
    update_job(j['id'],status='done')
    second=client.post('/api/jobs',json={'kind':'asr','asset':a['id'],'asr_model':'sensevoice'}).json()
    update_job(second['id'],status='cancelled')
    with pytest.raises(ValueError,match='取消'):server.run_job(job(second['id']))
    assert asset(a['id'])['transcript'][0]['text']=='中文培训'


def test_default_engine_and_optional_whisper(client,monkeypatch):
    monkeypatch.delenv('EDITOR_ASR_MODEL',raising=False)
    assert server.model_path().name=='sensevoice-small-int8'
    original=server.importlib.util.find_spec
    monkeypatch.setattr(server.importlib.util,'find_spec',lambda name:None if name=='faster_whisper' else original(name))
    monkeypatch.setattr(asr_sensevoice,'ready',lambda path:True)
    config=client.get('/api/config').json()
    assert config['asr'] and config['asr_model']=='sensevoice-small-int8'
    assert all(not row['available'] for row in config['asr_models'] if row['id']!='sensevoice')
