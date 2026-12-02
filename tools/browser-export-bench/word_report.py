"""Run with the bundled document Python, not the project runtime."""
import json
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from PIL import Image

OUT=Path(__file__).resolve().parents[2]/'output/browser-export-bench'
doc=Document();sec=doc.sections[0]
sec.page_width=Inches(8.5);sec.page_height=Inches(11)
sec.top_margin=Inches(.7);sec.bottom_margin=Inches(.65);sec.left_margin=sec.right_margin=Inches(.75)
sec.header_distance=sec.footer_distance=Inches(.28)
for name in ['Normal','Title','Subtitle','Heading 1','Heading 2']:
    style=doc.styles[name];style.font.name='Microsoft YaHei';style.font.color.rgb=RGBColor(0,0,0)
    style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Microsoft YaHei')
normal=doc.styles['Normal'];normal.font.size=Pt(10.8)
normal.paragraph_format.line_spacing=1.25;normal.paragraph_format.space_after=Pt(7)
doc.styles['Title'].font.size=Pt(23);doc.styles['Title'].paragraph_format.space_after=Pt(9)
doc.styles['Heading 1'].font.size=Pt(15);doc.styles['Heading 1'].paragraph_format.space_before=Pt(12);doc.styles['Heading 1'].paragraph_format.space_after=Pt(7)
doc.styles['Heading 2'].font.size=Pt(12)
header=sec.header.paragraphs[0];header.text='知映视频编辑器   技术调研';header.style=doc.styles['Normal'];header.runs[0].font.size=Pt(9)
foot=sec.footer.paragraphs[0];foot.alignment=WD_ALIGN_PARAGRAPH.RIGHT
foot.add_run('2026年11月26日   第 ')
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');foot._p.append(field);foot.add_run(' 页')
for run in foot.runs:run.font.size=Pt(9)
def p(text,bold=False):
    paragraph=doc.add_paragraph();r=paragraph.add_run(text);r.bold=bold;return paragraph
def h(text):doc.add_heading(text,level=1)
def table(headers,rows,widths):
    t=doc.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    for i,width in enumerate(widths):t.columns[i].width=Inches(width)
    for i,x in enumerate(headers):t.rows[0].cells[i].text=x
    for values in rows:
        cells=t.add_row().cells
        for i,value in enumerate(values):cells[i].text=str(value)
    for ri,row in enumerate(t.rows):
        trPr=row._tr.get_or_add_trPr();cant=OxmlElement('w:cantSplit');trPr.append(cant)
        if ri==0:
            repeat=OxmlElement('w:tblHeader');trPr.append(repeat)
        for ci,cell in enumerate(row.cells):
            cell.width=Inches(widths[ci]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            pr=cell._tc.get_or_add_tcPr();borders=OxmlElement('w:tcBorders')
            for side in ['top','left','bottom','right']:
                edge=OxmlElement('w:'+side);edge.set(qn('w:val'),'single');edge.set(qn('w:sz'),'5');edge.set(qn('w:color'),'D9D9D9');borders.append(edge)
            pr.append(borders);margins=OxmlElement('w:tcMar')
            for side in ['top','bottom','left','right']:
                item=OxmlElement('w:'+side);item.set(qn('w:w'),'90');item.set(qn('w:type'),'dxa');margins.append(item)
            pr.append(margins)
            fill=OxmlElement('w:shd');fill.set(qn('w:fill'),'E8EEF4' if ri==0 else ('F8FAFC' if ri%2==0 else 'FFFFFF'));pr.append(fill)
            for para in cell.paragraphs:
                para.paragraph_format.space_after=Pt(2);para.paragraph_format.space_before=Pt(2);para.paragraph_format.line_spacing=1.15
                para.alignment=WD_ALIGN_PARAGRAPH.LEFT if ci==0 else WD_ALIGN_PARAGRAPH.CENTER
                for run in para.runs:run.font.size=Pt(9.5);run.bold=ri==0
    doc.add_paragraph().paragraph_format.space_after=Pt(0)
    return t
def link(label,url):
    paragraph=doc.add_paragraph();hyper=OxmlElement('w:hyperlink');hyper.set(qn('r:id'),paragraph.part.relate_to(url,RT.HYPERLINK,is_external=True))
    run=OxmlElement('w:r');pr=OxmlElement('w:rPr');color=OxmlElement('w:color');color.set(qn('w:val'),'245575');pr.append(color);run.append(pr)
    text=OxmlElement('w:t');text.text=label;run.append(text);hyper.append(run);paragraph._p.append(hyper)

data={}
for engine in ['native','mediabunny','webav']:
    stem=f'{engine}-1800s-software'
    data[engine]=(json.loads((OUT/(stem+'.json')).read_text()),json.loads((OUT/(stem+'-memory.json')).read_text()))
v=json.loads((OUT/'verification-1800s.json').read_text())

doc.add_paragraph('30 分钟视频导出调研报告','Title')
p('Mediabunny 主方案与 WebAV 对照方案初步验证')
p('本报告面向视频编辑器产品与技术团队，比较同一段 30 分钟公开课程在现有原生 FFmpeg 流程、Mediabunny 和 WebAV 中的导出耗时、内存及成片一致性。60 分钟测试已按要求停止，未完成结果不纳入报告。')
p('建议继续以 Mediabunny 作为优先验证对象，WebAV 作为对照；暂不直接替换当前导出引擎。浏览器方案已能完成本轮长视频导出，但内存和成片体积更大，画面与字幕也尚未完全对齐。',True)
h('主要实测结果')
rows=[]
for engine,label in [('native','现有原生流程'),('mediabunny','Mediabunny 首轮'),('webav','WebAV')]:
    r,m=data[engine];s=r['seconds']
    rows.append([label,f'{int(s//60)}分{s%60:.1f}秒',f'{m["peak_rss"]/1024**2:,.1f}',f'{m["peak_private"]/1024**2:,.1f}',f'{r["output_bytes"]/1024**2:,.1f}'])
table(['方案','导出耗时','峰值 RSS\nMiB','私有提交峰值\nMiB','成片体积\nMiB'],rows,[1.6,1.35,1.25,1.45,1.25])
p('RSS 是测试进程树工作集总和，每 250ms 采样，可能重复计算共享页；私有提交量不等同于物理常驻内存。浏览器统计包括独立 Chrome 运行时，但未加载现有 React 工作台。')
p('本次浏览器耗时相对现有流程约缩短 19%—23%，但原生是两轮 CRF20 编码，浏览器是单轮目标码率 2 Mbps 编码。编码轮数、画质控制和成片体积不同，不能解释为同等画质下的编码器性能排名。')
p('Mediabunny 首轮存在测试适配器导致的字幕切换延迟约 0.37 秒。修正后已通过 20 秒短样本检查，30 分钟未复测。表中保留真实初测观测值，不代表一致性验收通过。',True)

doc.add_page_break();h('测试环境与方法')
table(['项目','本轮条件'],[
 ['计算机','Intel Core i5-8265U  4 核 8 线程  约 16 GB 内存'],
 ['显卡处理','设备有 UHD 620 与 MX250  本轮禁用浏览器硬件加速'],
 ['浏览器','独立无头 Chrome 157  prefer-software'],
 ['候选版本','Mediabunny 1.66.4  WebAV av-cliper 1.2.8'],
 ['源课程','MIT SICP Lecture 1A  约 72 分 55 秒  171.8 MB'],
 ['源画面','524×360  约 29.97 fps  非方形像素'],
 ['剪辑范围','同一文件从 0.37 秒开始  输出 1800 秒'],
 ['输出规格','1280×720  25 fps  H.264 与 AAC 双声道'],
 ['声音与字幕','48 kHz  128 kbps  三段中文测试字幕']], [1.4,5.5])
p('课程来自 MIT OpenCourseWare 的官方下载链接，作者为 Hal Abelson 和 Gerald Jay Sussman。MIT CSAIL 页面提供 Attribution Share-Alike 授权说明。下载地址、来源页面与 SHA-256 已保留；测试字幕用于时间与样式校验，不是课程翻译。')
p('原生项直接调用当前 editor.media.render，使用独立数据库，保留 libx264 veryfast、CRF20、2 线程、两轮编码及 ASS 字幕。浏览器项通过独立适配器执行单轮编码，使用 Canvas 字幕和 OPFS 流式写盘。正式前后端代码与已有项目数据未修改。')
p('计时从依赖就绪后开始，包含素材解析、处理及本地输出；不含课程下载、浏览器启动和为检查复制文件。素材在本机使用，操作系统文件缓存未清空。长测串行运行，各方案一次完整实验。桌面其他应用、温度及功耗仍可能影响结果。')
p('本轮是标清课程放大至 720p，不代表原生 1080p、4K、高运动画面或复杂多轨。未覆盖 ASR 推理、PPT 转换、企业旧版浏览器和实际工作台的交互响应。')

doc.add_page_break();h('成片一致性检查')
table(['检查项','原生流程','Mediabunny 首轮','WebAV'],[
 ['容器时长 秒','1800.000','1800.000','1800.040'],
 ['主视频包数','44,999','45,000','45,001'],
 ['首个视频 PTS 秒','0.040','0.000','0.000'],
 ['重复 PTS 或逆序 DTS','未发现','未发现','未发现'],
 ['抽样音频相对原生','参考','提前约 21—23ms','延后约 7—9ms']], [1.9,1.55,1.75,1.7])
p('对整个主视频轨道进行了包时间戳扫描，三种输出的最大相邻 PTS 间隔均约 40ms。另在片头、字幕切换前后、片中和片尾解码抽样画面。包扫描不等于逐帧视觉验收。')
p('在第 5、900、1796 秒抽取音频，以原生输出为参考进行相关性对齐，未发现明显累积漂移；该结果不能代替口型同步或全音轨检查。')
p('显示比例存在明确差异。源像素比例为 1151/1268，短样本检测中两种浏览器的有效画面宽度约为 951px，原生约为 1048px。现有原生流程在缩放后设置方形像素，改变了源显示比例，因此不能把它当作唯一正确参考。')
p('字幕仍未完全一致。Canvas 30px 和 ASS 30 的实际字号、位置不同；Mediabunny 首轮适配器还把已映射为输出时间的时间戳再次减去入点，造成切换延迟。这个适配器错误已经修正，短样本切换点复核正常，30 分钟版尚未重新导出。')
# One representative row: frame content and aspect, not a tiny subtitle proof.
im=Image.open(OUT/'comparison-1800s.jpg');im.crop((0,1500,1440,1800)).save(OUT/'word-frame-comparison.png')
doc.add_picture(str(OUT/'word-frame-comparison.png'),width=Inches(6.9))
p('片尾抽样对照  从左至右为原生 Mediabunny WebAV  完整对照图见网页报告')

doc.add_page_break();h('建议与后续范围')
p('保留现有 React 与 TypeScript 界面，继续验证独立的浏览器导出适配层。Mediabunny 本轮观测内存较低，适合维持主方案位置；与 WebAV 约半分钟的耗时差不足以在单次实验中证明稳定速度优势。')
p('第一步应统一画面显示比例、字幕字体度量、时间戳和首尾帧规则，并重新验证修正后的 30 分钟成片。之后再选择相近画质和体积的编码参数做重复实验，区分流程减少一次编码的收益与组件本身的收益。')
p('原生路径仍值得保留。它本轮的进程树内存占用明显较低，且存在减少重复编码的优化空间。是否将导出计算全部放到客户端，需要结合办公电脑内存、浏览器版本、任务取消和失败恢复能力决定，不能仅按一次耗时结果判断。')
p('60 分钟测试和自动续跑均已停止。本报告没有据 30 分钟结果倍乘估算 60 分钟性能，也没有恢复该测试。后续仅在重新确定范围后继续。',True)
h('证据与资料')
p('研究文件保存在 output/browser-export-bench，包含每项运行 JSON、250ms 内存采样、完整包扫描与音频抽样结果、成片对照图、来源记录和可复跑脚本。网页报告提供相应文件链接。')
link('MIT OpenCourseWare 课程来源','https://ocw.mit.edu/courses/6-001-structure-and-interpretation-of-computer-programs-spring-2005/resources/1a-overview-and-introduction-to-lisp/index.html')
link('MIT CSAIL 视频与授权说明','https://groups.csail.mit.edu/mac/classes/6.001/abelson-sussman-lectures/')
link('Mediabunny 官方文档','https://mediabunny.dev/guide/introduction')
link('WebAV 官方仓库','https://github.com/WebAV-Tech/WebAV')
p('关键记录：native-1800s-software.json、mediabunny-1800s-software.json、webav-1800s-software.json，以及 verification-1800s.json。首轮问题与后续短样本的证据分开保留，未使用修正后的短样本结果替换首轮长视频耗时。')
doc.core_properties.title='30 分钟视频导出调研报告'
doc.core_properties.subject='Mediabunny 与 WebAV 对照验证'
doc.core_properties.author='知映项目技术调研'
dest=OUT/'知映30分钟视频导出调研报告.docx';doc.save(dest);print(dest)
