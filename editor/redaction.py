"""Reviewable local OCR/face candidates and transcript based audio muting."""
import re
import numpy as np
import av
from PIL import Image
from .domain import Project,Redaction,Rect
from .store import asset,ROOT,update_job,job

_ocr=None
_face=None
PATTERNS=[('手机号',r'(?<!\d)1[3-9]\d{9}(?!\d)'),('身份证号',r'(?<!\d)\d{17}[\dXx](?!\d)'),('邮箱',r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}'),('银行卡号',r'(?<!\d)\d{16,19}(?!\d)')]

def rules(words):
    return [(name,re.compile(pattern)) for name,pattern in PATTERNS]+[('自定义词',re.compile(re.escape(w),re.I)) for w in words if w.strip()]

def sanitize(text,patterns):
    for label,pattern in patterns: text=pattern.sub('【'+label+'已隐藏】',text)
    return text

def boxes(frame,patterns,faces=False,ocr=True):
    global _ocr,_face
    import cv2
    h,w=frame.shape[:2];found=[]
    if ocr:
        if _ocr is None:
            from rapidocr_onnxruntime import RapidOCR
            _ocr=RapidOCR(intra_op_num_threads=2,inter_op_num_threads=1)
        result,_=_ocr(frame)
        for poly,text,confidence in result or []:
            labels=[label for label,p in patterns if p.search(text.replace(' ',''))]
            if not labels: continue
            pts=np.asarray(poly);x,y=pts.min(0);right,bottom=pts.max(0)
            found.append((x,y,right,bottom,'/'.join(labels),float(confidence)))
    if faces:
        if _face is None: _face=cv2.FaceDetectorYN.create(str(ROOT.parent/'proctor/models/yunet.onnx'),'',(320,320),.75,.3,5000)
        scale=min(1,640/max(w,h));small=cv2.resize(frame,(round(w*scale),round(h*scale)));_face.setInputSize((small.shape[1],small.shape[0]))
        _,det=_face.detect(small)
        for row in det if det is not None else []:
            x,y,bw,bh=row[:4]/scale;found.append((x,y,x+bw,y+bh,'人脸',float(row[-1])))
    out=[]
    for x,y,r,b,label,confidence in found:
        x=max(0,min(.98,x/w-.012));y=max(0,min(.98,y/h-.012));r=min(1,r/w+.012);b=min(1,b/h+.012)
        out.append((Rect(x=x,y=y,w=max(.02,r-x),h=max(.02,b-y)),label,confidence))
    return out

def analyze(project,jid,words,faces=False,ocr=True):
    p=project.model_copy(deep=True);patterns=rules(words);candidates=[];offset=0
    # Overlays need separate source tracking; never imply they have been scanned.
    if p.overlays: raise ValueError('自动脱敏暂只扫描主轨；请先将含画中画的项目导出并回存，再对合成素材检测')
    if p.duration>1800: raise ValueError('单次自动脱敏支持 30 分钟以内，请拆分后分析')
    for index,c in enumerate(p.clips):
        a=asset(c.asset);images=[]
        if a.get('media_kind')=='image':
            images=[(c.start,np.array(Image.open(a['path']).convert('RGB'))[:,:,::-1])]
        else:
            def decoded():
                with av.open(a['path']) as container:
                    stream=container.streams.video[0];container.seek(int(c.start/stream.time_base),stream=stream)
                    next_time=c.start
                    for f in container.decode(stream):
                        t=float(f.time or 0)
                        if t>=c.end: break
                        if t+.001<next_time: continue
                        yield t,f.to_ndarray(format='bgr24');next_time=t+1
            images=decoded()
        for t,frame in images:
            if job(jid)['status']=='cancelled': raise ValueError('任务已取消')
            update_job(jid,stage=f'本地 OCR / 人脸扫描 {index+1}/{len(p.clips)}',progress=min(94,int(95*(offset+(t-c.start)/c.speed)/p.duration)))
            for rect,label,confidence in boxes(frame,patterns,faces,ocr):
                start=c.start if a.get('media_kind')=='image' else max(c.start,t-.6)
                end=c.end if a.get('media_kind')=='image' else min(c.end,t+1.1)
                c.redactions.append(Redaction(start=start,end=end,rect=rect,label=label))
                candidates.append({'clip':index,'start':offset+(start-c.start)/c.speed,'end':offset+(end-c.start)/c.speed,'label':label,'confidence':round(confidence,3),'kind':'遮盖'})
                if len(c.redactions)>1000: raise ValueError('候选区域过多，请缩短片段后检测')
        for row in p.subtitles:
            if not any(pattern.search(row.text) for _,pattern in patterns):continue
            s=max(offset,row.start);e=min(offset+c.duration,row.end)
            if e>s:
                c.redactions.append(Redaction(start=c.start+(s-offset)*c.speed,end=c.start+(e-offset)*c.speed,mute=True,label='敏感字幕对应音频'))
                candidates.append({'clip':index,'start':s,'end':e,'label':'敏感字幕对应音频','confidence':1,'kind':'消音'})
        offset+=c.duration
    for row in p.subtitles:row.text=sanitize(row.text,patterns)
    p.title=sanitize(p.title,patterns);p.watermark=sanitize(p.watermark,patterns)
    return {'project':p.model_dump(),'candidates':candidates,'method':'本地 OCR 每秒抽帧；可选人脸遮盖；字幕匹配整句消音。短暂/遮挡/低清内容可能漏检；配乐音轨未做语音审查，发布前须复核。'}
