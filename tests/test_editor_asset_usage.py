from test_editor import client,sample
from editor.domain import Project,Clip,AudioTrack
from editor.store import update_job

def test_remove_last_reference_then_delete_and_restore(client,tmp_path):
    a,_=sample(client,tmp_path)
    p=Project(name='原草稿',clips=[Clip(asset=a['id'],end=1)])
    row=client.post('/api/projects',json=p.model_dump()).json()
    usage=client.get('/api/assets/'+a['id']+'/usage').json()
    assert not usage['can_delete'] and usage['drafts'][0]['id']==row['id']
    assert usage['drafts'][0]['locations']==['主素材']
    p.clips=[]
    assert client.put('/api/projects/'+row['id'],json={'project':p.model_dump(),'revision':1}).status_code==200
    assert client.get('/api/assets/'+a['id']+'/usage').json()['can_delete']
    assert client.delete('/api/assets/'+a['id']).status_code==200
    assert client.post('/api/assets/'+a['id']+'/restore').status_code==200

def test_empty_current_project_does_not_hide_other_draft_or_audio_reference(client,tmp_path):
    a,_=sample(client,tmp_path)
    p=Project(name='同名草稿',audio_tracks=[AudioTrack(asset=a['id'],source_end=1,duration=1)])
    other=client.post('/api/projects',json=p.model_dump());assert other.status_code==200,other.text
    client.post('/api/projects',json=Project(name='同名草稿').model_dump())
    usage=client.get('/api/assets/'+a['id']+'/usage').json()
    assert len(usage['drafts'])==1 and usage['drafts'][0]['id']==other.json()['id']
    assert usage['drafts'][0]['locations']==['音轨']
    assert client.delete('/api/assets/'+a['id']).status_code==409

def test_only_active_task_snapshots_protect_asset(client,tmp_path):
    a,_=sample(client,tmp_path)
    p=Project(clips=[Clip(asset=a['id'],end=1)])
    j=client.post('/api/jobs',json={'kind':'export','project':p.model_dump()});assert j.status_code==200,j.text
    jid=j.json()['id'];url='/api/assets/'+a['id']+'/usage'
    for status in ('queued','running'):
        update_job(jid,status=status)
        usage=client.get(url).json();assert usage['tasks'][0]['id']==jid and not usage['can_delete']
        assert client.delete('/api/assets/'+a['id']).status_code==409
    for status in ('done','failed','cancelled'):
        update_job(jid,status=status)
        assert client.get(url).json()['can_delete']
    assert client.delete('/api/assets/'+a['id']).status_code==200
