"""Offline multilingual sentence embeddings; no transcript leaves this machine."""
import os
from pathlib import Path
import numpy as np
from .store import ROOT,update_job,job

_session=None
_tokenizer=None

def model_dir(): return Path(os.getenv('EDITOR_SEMANTIC_MODEL',str(ROOT.parent/'data/editor-models/semantic-minilm')))
def ready(): return (model_dir()/'onnx/model_quantized.onnx').is_file() and (model_dir()/'tokenizer.json').is_file()

def embed(texts):
    global _session,_tokenizer
    if not ready(): raise ValueError('本地语义模型未安装')
    if _session is None:
        import onnxruntime as ort
        from tokenizers import Tokenizer
        options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
        _session=ort.InferenceSession(str(model_dir()/'onnx/model_quantized.onnx'),options,providers=['CPUExecutionProvider'])
        _tokenizer=Tokenizer.from_file(str(model_dir()/'tokenizer.json'))
        _tokenizer.enable_truncation(max_length=256);_tokenizer.enable_padding()
    enc=_tokenizer.encode_batch(texts)
    feed={'input_ids':np.array([x.ids for x in enc],dtype=np.int64),'attention_mask':np.array([x.attention_mask for x in enc],dtype=np.int64),'token_type_ids':np.array([x.type_ids for x in enc],dtype=np.int64)}
    out=_session.run(None,{x.name:feed[x.name] for x in _session.get_inputs()})[0]
    if out.ndim==3:
        mask=feed['attention_mask'][...,None];out=(out*mask).sum(1)/np.maximum(mask.sum(1),1)
    return out/np.maximum(np.linalg.norm(out,axis=1,keepdims=True),1e-8)

def chapters(project,rows,jid,min_seconds=20,max_seconds=180):
    if not rows: raise ValueError('请先准备成片字幕')
    rows=sorted(rows,key=lambda r:r['start'])
    if len(rows)>2000: raise ValueError('单次语义分析最多 2000 条字幕，请先分段')
    vectors=[]
    for i in range(0,len(rows),8):
        if job(jid)['status']=='cancelled': raise ValueError('任务已取消')
        vectors.extend(embed([r['text'] for r in rows[i:i+8]]))
        update_job(jid,stage='本地计算字幕语义向量',progress=int(90*(i+8)/len(rows)))
    v=np.asarray(vectors);scores=[]
    for i in range(1,len(rows)):
        left=v[max(0,i-2):i].mean(0);right=v[i:min(len(v),i+2)].mean(0)
        sim=float(left@right/max(np.linalg.norm(left)*np.linalg.norm(right),1e-8))
        scores.append((i,sim))
    threshold=min(.6,float(np.percentile([s for _,s in scores],35))) if scores else 0
    boundaries=[0.];last=0
    for i,score in scores:
        t=rows[i]['start']
        if t-last<min_seconds or project.duration-t<min_seconds: continue
        if score<=threshold or t-last>=max_seconds:
            boundaries.append(t);last=t
    boundaries.append(project.duration)
    result=[]
    for start,end in zip(boundaries,boundaries[1:]):
        ix=[i for i,r in enumerate(rows) if start<=r['start']<end]
        if ix:
            center=v[ix].mean(0);best=max(ix,key=lambda i:float(v[i]@center));title=rows[best]['text'].strip()[:32]
        else:title='内容片段'
        result.append({'title':title,'start':start,'end':end})
    return {'chapters':result,'project':project.model_dump(),'method':'本地 MiniLM 多语言语义向量＋主题变化边界；标题摘自原文，需复核','boundaries':[{'at':rows[i]['start'],'similarity':round(s,3)} for i,s in scores]}
