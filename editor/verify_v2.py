"""End-to-end acceptance with real PPT conversion, inference, render and publication."""
import io,json,time,sys
from pathlib import Path
import httpx
import av
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from pptx import Presentation
from pptx.util import Inches,Pt
from pptx.dml.color import RGBColor

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'output/editor-v2';OUT.mkdir(parents=True,exist_ok=True)
BASE=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:5177'
c=httpx.Client(base_url=BASE,trust_env=False,timeout=120)
c.headers['X-Editor-Token']=c.get('/api/config').json()['token']
def api(path,body=None):
    r=c.post('/api'+path,json=body) if body is not None else c.get('/api'+path)
    r.raise_for_status();return r.json()
def wait(jid):
    start=time.monotonic()
    while time.monotonic()-start<300:
        j=next(j for j in api('/jobs') if j['id']==jid)
        if j['status']=='failed':raise AssertionError(j['error'])
        if j['status']=='done':return j,round(time.monotonic()-start,2)
        time.sleep(.5)
    raise TimeoutError(jid)
def upload(path):
    r=c.post('/api/assets',params={'name':path.name},content=path.read_bytes());r.raise_for_status();return r.json()
def clip(a,end=6):return {'asset':a['id'],'start':0,'end':end}

deck=Presentation();deck.slide_width=Inches(13.333);deck.slide_height=Inches(7.5)
lessons=[('交付前的准备','明确项目目标与验收标准','准备测试报告和回退方案'),('交付验收','逐项核对验收清单','把实践经验保存为团队知识'),('账号安全','使用不同的强密码','开启多因素认证保护账号'),('数据保护','不要公开客户联系方式','发布培训材料前先完成脱敏')]
for n,(title,*lines) in enumerate(lessons):
    slide=deck.slides.add_slide(deck.slide_layouts[6]);slide.background.fill.solid();slide.background.fill.fore_color.rgb=RGBColor.from_string('172D43')
    for y,text,size,color in [(0.65,'知映课堂 / TRAINING STUDIO',18,'96E6BA'),(1.8,title,42,'FFFFFF'),(3.4,lines[0],27,'D5E2EB'),(4.3,lines[1],27,'D5E2EB'),(6.4,f'本地产品验收样例 · {n+1:02}',14,'96AABC')]:
        frame=slide.shapes.add_textbox(Inches(.8),Inches(y),Inches(11.5),Inches(.75)).text_frame;p=frame.paragraphs[0];p.text=text;p.font.name='Microsoft YaHei';p.font.size=Pt(size);p.font.color.rgb=RGBColor.from_string(color)
deck.save(OUT/'培训示例课件.pptx')
image=Image.new('RGB',(1280,720),'#f5f7fb');draw=ImageDraw.Draw(image)
for y,text,size in [(90,'自动脱敏 / 合成测试材料',48),(260,'联系电话：13800138000',48),(360,'Email: demo@example.com',46),(570,'演示数据，不对应实际客户',30)]:draw.text((90,y),text,font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',size),fill='#163249')
image.save(OUT/'脱敏测试图片.png')
img=upload(OUT/'脱敏测试图片.png');assert img['media_kind']=='image'
slides,t_ppt=wait(upload(OUT/'培训示例课件.pptx')['job_id']);pages=slides['result']['assets'];assert len(pages)==4
project={'name':'新版验收 · 课件与关键帧','clips':[dict(clip(a),id=f'slide{i}',keyframes=[{'time':0,'zoom':1,'x':.5,'y':.5},{'time':3,'zoom':1.5,'x':.55,'y':.45},{'time':6,'zoom':1,'x':.5,'y':.5}]) for i,a in enumerate(pages)],'subtitles':[{'start':i*6,'end':i*6+5.8,'text':'。'.join(lessons[i])} for i in range(4)],'watermark':'知映 · 产品实测','title':'图片与课件，成为可剪辑素材'}
semantic,t_sem=wait(api('/jobs',{'kind':'semantic','project':project,'subtitles':project['subtitles'],'min_seconds':5,'max_seconds':10})['id'])
chap=semantic['result']['chapters'];assert chap[0]['start']==0 and chap[-1]['end']==24
assert all(a['end']==b['start'] for a,b in zip(chap,chap[1:]));assert len(chap)>=2
record=api('/projects',project)
red_project={'name':'新版验收 · 自动脱敏','clips':[dict(clip(img,6),id='redact-demo')],'subtitles':[{'start':0,'end':5,'text':'联系方式 13800138000，邮箱 demo@example.com'}],'watermark':'知映 · 脱敏复核样例'}
red,t_red=wait(api('/jobs',{'kind':'redact','project':red_project,'words':[],'faces':False,'ocr':True})['id'])
assert any(x['kind']=='遮盖' for x in red['result']['candidates']),red
assert any(x['kind']=='消音' for x in red['result']['candidates'])
redacted=red['result']['project'];assert '13800138000' not in redacted['subtitles'][0]['text']
api('/projects',redacted)
red_job,t_rr=wait(api('/jobs',{'kind':'export','project':redacted})['id']);data=c.get(red_job['result']['url']);data.raise_for_status();(OUT/'自动脱敏验证.mp4').write_bytes(data.content)
with av.open(str(OUT/'自动脱敏验证.mp4')) as container:
    frame=next(container.decode(video=0)).to_ndarray(format='rgb24')
    r=next(r['rect'] for r in redacted['clips'][0]['redactions'] if r['rect'])
    x=int((r['x']+r['w']/2)*frame.shape[1]);y=int((r['y']+r['h']/2)*frame.shape[0]);assert frame[y,x].mean()<20
    Image.fromarray(frame).save(OUT/'脱敏导出实测.png')
export,t_export=wait(api('/jobs',{'kind':'export','project':project})['id']);download=c.get(export['result']['url']);download.raise_for_status();(OUT/'课件关键帧示例.mp4').write_bytes(download.content)
pub=api('/jobs/'+export['id']+'/publish',{'category':'产品功能演示'});again=api('/jobs/'+export['id']+'/publish',{'category':'产品功能演示'});assert pub['video_id']==again['video_id']
assert any(a['id']==pub['video_id'] for a in api('/platform/assets'))
r=c.get('/api/platform/assets/'+pub['video_id']+'/media',headers={'Range':'bytes=0-31'});assert r.status_code==206 and r.content==download.content[:32]
report={'status':'passed','base':BASE,'checks':['PNG 真实导入','PPTX 四页原版式转换','本地 MiniLM 语义拆课且时间覆盖连续','本地 OCR 检测手机号/邮箱','字幕敏感内容替换和消音区间','脱敏导出黑色遮盖像素校验','图片关键帧真实 MP4 导出','中台真实发布、幂等重试和 Range 播放'],'seconds':{'pptx':t_ppt,'semantic':t_sem,'redaction':t_red,'redacted_render':t_rr,'keyframe_render':t_export},'chapters':chap,'redaction_candidates':red['result']['candidates'],'export_job':export['id'],'redaction_job':red_job['id'],'publication':pub,'project':record['id']}
(OUT/'验收结果.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8');print(json.dumps(report,ensure_ascii=False,indent=2))
