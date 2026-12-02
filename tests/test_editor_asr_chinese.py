from types import SimpleNamespace
import sys
import pytest
from test_editor import client, sample
from editor import server
from editor.store import job, asset


def test_simplified_conversion_and_limits(client):
    response = client.post('/api/subtitles/simplify', json={'texts': ['臺灣企業培訓與軟體，學習計劃。', 'API version 2.0', '已经是简体']})
    assert response.status_code == 200
    assert response.json()['texts'] == ['台湾企业培训与软体，学习计划。', 'API version 2.0', '已经是简体']
    assert client.post('/api/subtitles/simplify', json={'texts': ['长'*1001]}).status_code == 422
    assert client.post('/api/subtitles/simplify', headers={'X-Editor-Token':'bad'}, json={'texts':['繁體']}).status_code == 403


@pytest.mark.parametrize('language,detected,expected', [('zh','zh','培训课程'),('auto','zh','培训课程'),('en','en','training course')])
def test_asr_cpu_settings_and_result_conversion(client, tmp_path, monkeypatch, language, detected, expected):
    a, _ = sample(client, tmp_path, duration=1)
    model_dir=tmp_path/'model';model_dir.mkdir();(model_dir/'model.bin').touch()
    monkeypatch.setattr(server, 'model_path', lambda profile='default':model_dir)
    monkeypatch.setattr(server, 'MODEL', None)
    monkeypatch.setattr(server, 'MODEL_KEY', None)
    options={}
    class Model:
        def __init__(self,path,**kwargs):
            options.update(kwargs)
        def transcribe(self,path,**kwargs):
            options.update(kwargs)
            return iter([SimpleNamespace(start=-.1,end=1.2,text='培訓課程' if detected=='zh' else expected)]),SimpleNamespace(language=detected)
    monkeypatch.setitem(sys.modules,'faster_whisper',SimpleNamespace(WhisperModel=Model))
    queued=client.post('/api/jobs',json={'kind':'asr','asset':a['id'],'asr_language':language,'asr_model':'small'}).json()
    result=server.run_job(job(queued['id']))
    assert options['device']=='cpu' and options['compute_type']=='int8' and options['local_files_only']
    assert options['language']==(None if language=='auto' else language)
    assert result['subtitles']==[{'start':0,'end':a['duration'],'text':expected}]
    assert asset(a['id'])['transcript'][0]['text']==expected
    assert result['script']==('simplified' if detected=='zh' else 'original')


def test_asr_options_validation(client):
    for field,value in [('asr_model','remote'),('asr_language','fr')]:
        assert client.post('/api/jobs',json={'kind':'asr',field:value}).status_code==422
