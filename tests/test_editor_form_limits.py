import pytest
from test_editor import client,sample
from test_editor_media_mvp import complete
from editor.domain import Project,Clip,Subtitle


def test_text_and_search_boundaries(client,tmp_path):
    a,_=sample(client,tmp_path,duration=1)
    p=Project(name='名'*100,watermark='',clips=[Clip(asset=a['id'],end=1)],subtitles=[Subtitle(start=0,end=1,text='字'*1000)])
    saved=client.post('/api/projects',json=p.model_dump());assert saved.status_code==200,saved.text
    for field,length in [('name',101),('caption',1001)]:
        body=p.model_dump()
        if field=='name':body['name']='名'*length
        else:body['subtitles'][0]['text']='字'*length
        response=client.put('/api/projects/'+saved.json()['id'],json={'revision':1,'project':body})
        assert response.status_code==422 and '最多' in response.json()['detail']
    assert client.get('/api/projects/'+saved.json()['id']).json()['revision']==1
    for endpoint in ('/api/outputs','/api/tasks'):
        assert client.get(endpoint,params={'q':'搜'*100}).status_code==200
        assert client.get(endpoint,params={'q':'搜'*101}).status_code==422
        assert client.get(endpoint,params={'q':'😀'*50}).status_code==200
        assert client.get(endpoint,params={'q':'😀'*51}).status_code==400
        assert client.get(endpoint,params={'page':1000001}).status_code==422
    assert client.post('/api/jobs',json={'kind':'tts','text':'字'*3001}).status_code==422


def test_file_names_numeric_bounds_and_publication_category(client,tmp_path):
    a,path=sample(client,tmp_path,duration=1)
    assert client.post('/api/assets',params={'name':'文'*196+'.mp4'},content=path.read_bytes()).status_code==200
    bad=client.post('/api/assets',params={'name':'文'*197+'.mp4'},content=b'not read as media')
    assert bad.status_code==422 and '200' in bad.json()['detail']
    p=Project(name='发布限制',resolution=480,watermark='',clips=[Clip(asset=a['id'],end=1)])
    body=p.model_dump();body['clips'][0]['end']=1e100
    assert client.post('/api/projects',json=body).status_code==400
    body=p.model_dump();body['clips'][0]['volume']=1000
    assert client.post('/api/projects',json=body).status_code==422
    jid,_=complete(client,'export',p)
    response=client.post('/api/jobs/'+jid+'/publish',json={'category':'类'*41})
    assert response.status_code==422 and '40' in response.json()['detail']
    assert client.get('/api/platform/assets').json()==[]
    assert client.post('/api/jobs/'+jid+'/publish',json={'category':'类'*40}).status_code==200


def test_unicode_lengths_match_browser_and_secondary_edit(client,tmp_path):
    from pydantic import ValidationError
    assert Project(name='😀'*50).name=='😀'*50
    with pytest.raises(ValidationError):Project(name='😀'*51)
    with pytest.raises(ValidationError):Subtitle(start=0,end=1,text='😀'*501)
    a,_=sample(client,tmp_path,duration=1)
    p=Project(name='😀'*50,watermark='',resolution=480,clips=[Clip(asset=a['id'],end=1)])
    jid,_=complete(client,'export',p)
    response=client.post('/api/outputs/'+jid+'/edit');assert response.status_code==200,response.text
    name=response.json()['project']['name']
    assert len(name.encode('utf-16-le'))//2<=100 and name.endswith('再编辑')
