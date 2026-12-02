from pathlib import Path
from html import escape
import json
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'output/pdf'; OUT.mkdir(parents=True,exist_ok=True)
pdfmetrics.registerFont(TTFont('CJK','C:/Windows/Fonts/msyh.ttc',subfontIndex=0))
pdfmetrics.registerFont(TTFont('CJKB','C:/Windows/Fonts/msyhbd.ttc',subfontIndex=0))
pdfmetrics.registerFontFamily('CJK',normal='CJK',bold='CJKB',italic='CJK',boldItalic='CJKB')
styles={
 'title':ParagraphStyle('title',fontName='CJKB',fontSize=23,leading=34,spaceAfter=14,textColor=colors.black),
 'h1':ParagraphStyle('h1',fontName='CJKB',fontSize=17,leading=25,spaceAfter=13,textColor=colors.black),
 'h2':ParagraphStyle('h2',fontName='CJKB',fontSize=12,leading=19,spaceBefore=12,spaceAfter=7,textColor=colors.black),
 'body':ParagraphStyle('body',fontName='CJK',fontSize=10.3,leading=17.5,spaceAfter=9,wordWrap='CJK'),
 'small':ParagraphStyle('small',fontName='CJK',fontSize=8.7,leading=14,spaceAfter=6,wordWrap='CJK',textColor=colors.HexColor('#4A5565')),
 'cell':ParagraphStyle('cell',fontName='CJK',fontSize=9,leading=14,wordWrap='CJK'),
 'head':ParagraphStyle('head',fontName='CJKB',fontSize=9,leading=14,textColor=colors.white,wordWrap='CJK'),
 'center':ParagraphStyle('center',fontName='CJK',fontSize=9,leading=14,alignment=TA_CENTER,wordWrap='CJK'),
}
story=[]
def p(text,style='body'):
    story.append(Paragraph(text,styles[style]))
def h(text):p(text,'h2')
def page(title):
    if story:story.append(PageBreak())
    p(title,'h1')
def table(headers,rows,widths,center=()):
    data=[[Paragraph(escape(str(v)),styles['head']) for v in headers]]
    for row in rows:
        data.append([Paragraph(escape(str(v)).replace('\n','<br/>'),styles['center' if i in center else 'cell']) for i,v in enumerate(row)])
    t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([
      ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#284C72')),
      ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F1F5F9')]),
      ('GRID',(0,0),(-1,-1),.45,colors.HexColor('#D9D9D9')),
      ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),
      ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),
    ]))
    story.extend([t,Spacer(1,10)])

p('企业考试智能监考场景评估报告','title')
p('技术可行性  资源消耗  业务可靠性  实施顺序','h2')
p('评估日期  2026 年 11 月 24 日　　版本  1.3','small')
p('本报告面向产品、研发和考试管理人员，评估人脸、设备与穿戴、眼部状态、环境声音四类共 21 项监考需求，为本地原型建设和后续多人部署提供选型与验收依据。')
h('核心结论')
p('<b>建议分批实施，而不是将 21 项能力同时作为自动判分依据。</b> 声音持续、人脸数量与明显画面异常开销较低，适合优先建设。物品检测、身份比对和闭眼检测需要场景验证。精细视线、入耳式耳机、实际操作设备以及复杂语义判断的主要挑战是可靠性，单纯增加算力不能解决遮挡、画外目标或业务定义不清的问题。')
p('<b>业务口径已更新：</b>考试结束后回传音视频，通过队列离线分析；算力按每天录制总时长和完成时限估算。完整录像及相关回放材料自考试结束起留存 7 天，上传和分析不重置计时。')
h('当前工作区原型基础')
table(['模块','已具备能力','当前边界'],[
 ['本地检测 5174','摄像头抽帧、YuNet 人脸数量、亮度门控、WebRTC VAD、规则事件、录像与人工复核','仅允许一场真实会话；没有身份、穿戴、视线或语音转写模型'],
 ['远程查看 5175','一对一 WebRTC 摄像头与屏幕接收、麦克风监听、角色邀请与断开状态','与本地 AI 和录像尚未统一会话；跨电脑 HTTPS 及真实设备链路尚未验收'],
 ['验证情况','27 项 Python 回归与前端检查通过。另有音频和视觉函数短时基准','不代表 21 项需求全部已实现，也不代表已通过并发容量验收'],
], [86,195,218])
h('评估口径')
p('资源等级按轻量专用模型、适度抽帧和单路推理作相对比较；难度包含模型适配、规则、数据与联调。可靠性是满足指定条件后的工程预期，不是实测准确率。原始业务权重和分值仅作需求追溯，不能解释为模型性能，也未据此新增自动扣分逻辑。')
p('工作区原型仍以实时采集分析为主，尚未完成本版考后作业架构。P1 为优先实施；P2 为样本评估后实施；P3 为专项验证。相同等级不表示工作量或效果相同。','small')

page('一 场景清单与评估 人脸和穿戴')
p('保留原始编号及权重分值。设备项按“物品出现”和“实际使用”拆解评估；耳机项区分头戴式与入耳式。以下等级均为待验证估计。','small')
table(['编号','原始场景及权重分值','计算开销','难度','可靠性','批次'],[
 ['1','身份异常　高 20 分','低至中','中','有条件较高','P2'],
 ['2','中途换人　高 20 分','中','中高','中','P2'],
 ['3','多人入镜　高 20 分','低','低','有条件较高','P1'],
 ['4','离开座位　高 20 分','低至中','中高','中','P2'],
 ['5','电子设备使用 手机　中 10 分','出现中\n使用中高','出现中\n使用高','出现中高\n使用中低','P2/P3'],
 ['6','电子设备使用 平板　中 10 分','出现中\n使用中高','出现中\n使用高','出现中\n使用中低','P2/P3'],
 ['7','电子设备使用 计算器　中 10 分','出现中\n使用中高','出现中\n使用高','出现中\n使用中低','P2/P3'],
 ['8','穿戴异常 耳机　中 10 分','头戴中\n入耳中高','头戴中\n入耳高','头戴中\n入耳低','P2/P3'],
 ['9','穿戴异常 口罩　中 10 分','低至中','低中','中至较高','P1'],
 ['10','穿戴异常 帽子　中 10 分','低至中','低中','中至较高','P2'],
 ['11','考生手部长时间超出桌面\n中 10 分','中','高','低至中','P3'],
], [38,170,66,56,91,78],center=(0,2,3,4,5))
h('解释与约束')
p('<b>身份与换人：</b>登记参考照片必须可信，先筛选清晰正脸再进行一对一特征比对；照片或视频冒用需要额外防攻击方案。跟踪编号变化、人脸暂时丢失均不能直接当作换人。')
p('<b>设备与穿戴：</b>检测框证明目标疑似出现，不证明正在使用或已佩戴。需增加与头部、手部的空间关系以及连续帧确认。镜头外、被完全遮挡的设备不能可靠排除。')
p('<b>手部范围：</b>需明确“超出桌面”指离开指定区域、抬高手部还是伸入桌下，并标定桌面边界。正面仅拍脸的构图不满足该场景。')

page('二 场景清单与评估 眼部和声音')
table(['编号','原始场景及权重分值','计算开销','难度','可靠性','批次'],[
 ['12','无人脸　低 2 分','低','低','有条件较高','P1'],
 ['13','遮挡　低 2 分','低至中','镜头低\n局部中','定义后评估','P1/P2'],
 ['14','闭眼　低 2 分','低至中','中','中','P2'],
 ['15','眼神向左　低 2 分','中','高','低至中','P3'],
 ['16','眼神向右　低 2 分','中','高','低至中','P3'],
 ['17','眼神向上　低 2 分','中','高','低至中','P3'],
 ['18','眼神向下　低 2 分','中','高','低至中','P3'],
 ['19','长时间有声音 超过30分贝\n中 10 分','很低','规则低\n校准中','定义后较高','P1'],
 ['20','声音中包含敏感词\n中 10 分','中至高','中高','中','P2'],
 ['21','声音中的内容校验\n中 10 分','固定核对中\n语义中高','固定中\n语义高','固定中高\n语义待评估','P2/P3'],
], [38,170,66,56,91,78],center=(0,2,3,4,5))
h('持续时间与异常定义')
p('原始截图要求第 12 至 18 项持续 10 秒以上才计分。现有无人脸规则为 10 秒；闭眼、视线和独立遮挡规则尚未实现。现有低光规则为 3 秒，只说明画面暗，不能视作已完成“遮挡”需求。持续时长应由连续有效采样累计，数据断档时中止或标记未知，不能用每 10 秒一帧证明连续状态。')
p('第 19 项没有明确持续时长。当前规则是每秒人声帧占比至少 60%，连续约 8 秒触发；这与“任何声音超过 30 分贝”不是同一需求。未经声学校准的浏览器麦克风只能提供数字音频电平，不能直接保证真实环境声压级 30 dB SPL。')
p('视线估计应先校准个人基准，处理镜像左右与头部转动。闭眼、反光、遮挡或眼部像素不足时输出“无法可靠识别”。语义校验需明确是朗读文本核对、知识点覆盖还是疑似讨论答案，三者的技术难度与业务可靠性不同。')

page('三 技术难度与业务可靠性排序')
p('采用分档排序，档内不强行给出精确名次。不同模型、采集角度与验收标准可能改变顺序。可靠性指事件描述与可观察事实的一致性，不代表可直接作出考试处置。')
h('按技术实现难度由低到高')
table(['层级','场景','主要工作'],[
 ['A 基础规则','19 声音持续；12 无人脸；3 多人；13 明显镜头覆盖','采样质量门控、时间累计、事件去重、证据定位'],
 ['B 轻量模型','9 口罩；10 帽子；14 闭眼；5 手机出现；8 头戴耳机；6/7 平板和计算器出现；1 身份比对','类别模型、关键点或人脸特征；针对场景设阈值并评估'],
 ['C 联合判断','2 换人；4 离席；20 敏感词；13 局部遮挡；21 固定内容核对','跨时间关联、采集质量、转写与上下文，处理混淆情况'],
 ['D 专项研究','11 手部超出桌面；15至18 视线；8 入耳耳机；5至7 实际使用；21 复杂语义','区域标定、时序行为、小目标、个体校准或语义模型'],
], [73,235,191])
h('按业务可靠性优先')
table(['优先级','适合优先输出的事实','适用条件'],[
 ['第一档','持续人声、持续未检出人脸、清晰多人脸、明显画面异常','以客观状态命名；区分噪声、黑暗、断流与真实行为'],
 ['第二档','可见口罩、帽子、手机、头戴耳机；合格图像的一对一身份比对；闭眼','具备目标样本、清晰图像、可信参考及误报验证'],
 ['第三档','换人、离席、平板或计算器、敏感词、手部区域、固定内容核对','结合连续证据；允许未知状态，避免孤立帧下结论'],
 ['第四档','精细眼神、入耳耳机、正在使用设备、复杂语义推断','作为辅助线索；不能用“未检出”证明不存在'],
], [73,235,191])
h('排序对实施的影响')
p('业务权重高的身份异常不一定最耗算力，但对参考数据与误判控制要求高。眼神项目原始权重低，却可能比多人脸检测更难验收。因此应优先投资可观察事实、证据链和复核流程，再扩展推断性较强的能力。')

page('四 考后分析方案与模型复用')
h('考后回传与队列分析链路')
p('<b>授权采集并持久化暂存 → 考后分片回传 → 完整性校验 → 任务入队 → 有限工作进程解码与推理 → 时间规则与事件 → 人工复核。</b> 实时远程查看可作为独立选项，本业务不依赖它启动分析。现有 5175 服务不等于已完成考后分析接入。')
table(['能力组','候选技术','复用范围与边界'],[
 ['人脸与身份','现有 YuNet；另选人脸特征模型','一次人脸检测供人数、裁剪和质量检查复用；身份需独立特征与可信参考，YuNet 本身不提供身份结论'],
 ['眼部与姿态','MediaPipe Face Landmarker','关键点供闭眼、头部姿态与视线估计复用；虹膜或关键点输出不等同于可靠注视位置'],
 ['口罩与物品','AIZOO 口罩；定制类别的轻量目标检测器','AIZOO 有现成权重和 OpenCV 推理；一个正确训练的多类别检测器可覆盖多种物品'],
 ['快速样本验证','Grounding DINO Tiny','用文字提示试验设备和穿戴类别；不能替代实际准确率和时延评估，不建议默认用于所有高频帧'],
 ['音频分析','现有 WebRTC VAD；评估 FunASR 或 faster-whisper','先做人声分段，再共享一次转写结果给词库与内容校验；复杂语义另行评估本地模型'],
], [84,151,264])
h('任务调度与媒体时间轴')
p('任务记录考试、考生、媒体版本和模型规则版本，以幂等键防止重复产出；工作进程设置上限、心跳租约、断点和有限重试。状态区分待上传、校验中、排队、分析中、待复核、完成、失败与到期，缺失材料不能标为正常。')
p('按源媒体时间戳累计持续时长并关联多轨道，不能按服务器处理耗时计时。分块处理须保留边界状态或重叠片段并去重，防止跨块 10 秒异常被切断。共享解码和模型结果；语音先分段再转写。短暂动作需更密抽帧，离线处理不会自动补回采集时未拍到的内容。')
h('模型选型边界')
p('常见 COCO 模型有手机类别，不应默认具备平板、计算器、耳机、口罩、帽子等所需标签。公开项目、在线演示、可下载权重和可离线部署是不同条件。正式集成前检查模型格式、类别映射、运行兼容性及代码与权重许可。参考资料见第七节。')

exec(compile((ROOT/'reports/resource_report_section.py').read_text(encoding='utf8'), str(ROOT/'reports/resource_report_section.py'), 'exec'))

page('六 分期实施与验收建议')
table(['阶段','交付范围','进入下一阶段的条件'],[
 ['P1 基础能力','先完成录制回传、校验、队列和进度；完善无人脸、多人、声音与画面异常；接入口罩、复核及七天清理','上传恢复、幂等、分块边界、数据缺口和时间轴验证；基础样本通过；到期访问与删除验证'],
 ['P2 模型扩展','闭眼、帽子、手机出现、头戴耳机、平板/计算器样本验证；身份、换人、离席；转写与词库','在实际摄像头取景和音频条件下分别给出误报、漏报与延迟；身份和声源等限制可解释'],
 ['P3 专项验证','精细视线、入耳耳机、手部区域、实际使用设备、复杂语义','具备专门数据集和验收标准；证明相对现有人工复核有增益，再决定上线范围'],
], [61,221,217])
h('算法和规则验收')
p('每项同时准备正例、正常行为和混淆样本，覆盖不同光照、距离、角度、眼镜、遮挡、设备外观和背景声音。先确定允许的业务行为及采集范围，再确定误报与漏报指标。报告事件级精确率、召回率、每考生小时误报数、未知状态占比及事件时间定位误差；身份比对另报告错误接受与错误拒绝。')
p('按考生或录制会话分离开发与验收数据，避免同段视频的相邻帧同时用于调参与验收。持续状态需测试阈值前后、短暂恢复、数据断档、恢复重连和重复触发。声音转写需检查同音词、跨片段短语、否定句、复述及背景播放。')
h('系统和容量验收')
p('以代表性完整录像测量每小时处理人小时、排队等待和完成时长 P95/P99，以及 CPU、内存、GPU/显存、读写吞吐与失败率。测试每日批量回传、跨日积压、进程崩溃恢复、重复提交和临近到期任务。模拟文件可测容量，真实录制样本用于验收效果；本报告预算尚未完成整条流水线验证。')
h('事件与计分规则')
p('每条事件应包含考试与考生标识、开始/结束时间、采集质量、模型版本、阈值版本、证据位置和复核状态。持续异常默认按一个事件管理，明确恢复和重新触发条件。无人脸与离席、遮挡与低光、物品出现与使用等重叠事件需关联，避免同一原因重复计分。')
p('截图中的分值作为业务配置待确认。先记录客观事实与疑似事件，由复核形成结论；持续阈值、短暂恢复容忍、计分次数上限及允许设备清单均应形成版本化规则。')

page('七 待确认事项与资料来源')
h('实施前应确认的业务定义')
table(['事项','需形成的明确约定'],[
 ['声音阈值','第 19 项检测人声还是任何声音；持续多久；使用相对音量还是经校准的声压级'],
 ['手部与取景','“超出桌面”的具体空间含义；摄像头位置、桌面可见范围以及允许动作'],
 ['身份核验','参考照片来源、质量要求、比对频率、疑似不一致处置与是否要求防照片/视频冒用'],
 ['设备与穿戴','哪些设备允许；出现、持有、佩戴和使用分别怎样判定；遮挡不可见如何记录'],
 ['视线与文本','是否接受个人视线校准；敏感词表、上下文例外；内容校验的标准文本或规则'],
 ['计分与验收','第 12 至 18 项 10 秒规则的恢复条件；关联事件去重；误报/漏报及时间定位目标'],
 ['作业与规模','每日录制人小时、考后上传窗口、分析完成时限、人工复核时间及高峰批次；本版 3 小时/12 小时为示例'],
], [85,414])
h('依据和参考资料')
p('需求依据：用户提供的三张需求截图，保留其中 1 至 21 项编号、权重和分值；该材料未给出模型效果与并发指标。实现依据：proctor/engine.py、server.py、README.md、REMOTE.md。测试依据：data/proctor/vad-benchmark.json、vision-benchmark.json；整体规划参数见 full-resource-estimate.json。另参考此前本机回归记录。','small')
refs=[
 ('OpenCV YuNet 人脸模型','https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet'),
 ('WebRTC VAD Python 实现','https://github.com/daanzu/py-webrtcvad-wheels'),
 ('MediaPipe Face Landmarker','https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker'),
 ('AIZOO 口罩检测模型','https://github.com/AIZOOTech/FaceMaskDetection'),
 ('Grounding DINO Tiny 权重','https://huggingface.co/IDEA-Research/grounding-dino-tiny'),
 ('YOLO 目标检测与 COCO 类别','https://docs.ultralytics.com/datasets/detect/coco/'),
 ('FunASR 本地语音识别','https://github.com/modelscope/FunASR'),
 ('faster-whisper 本地语音识别','https://github.com/SYSTRAN/faster-whisper'),
]
for i,(label,url) in enumerate(refs,1):
    p(f'{i}. {escape(label)}　<link href="{url}" color="#284C72">官方资料</link>','small')
p('资料核对日期：2026 年 11 月 24 日。候选模型资料说明可用技术路线，不代表已经安装、完成性能测试或满足当前业务验收标准。','small')

def footer(c,doc):
    c.saveState();c.setFont('CJK',8);c.setFillColor(colors.HexColor('#607080'))
    c.drawString(48,26,'企业考试智能监考场景评估报告  |  2026 年 11 月 24 日')
    c.drawRightString(A4[0]-48,26,f'{doc.page}');c.restoreState()
path=OUT/'企业考试智能监考场景评估报告_v1.3.pdf'
doc=SimpleDocTemplate(str(path),pagesize=A4,rightMargin=48,leftMargin=48,topMargin=44,bottomMargin=46,title='企业考试智能监考场景评估报告',author='')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
print(path)
