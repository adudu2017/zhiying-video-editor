import json, datetime, hashlib
from pathlib import Path
OUT=Path(__file__).resolve().parents[2]/'output/browser-export-bench'
findings={
 'summary':'30 分钟初测支持继续以 Mediabunny 作为优先验证对象、WebAV 作为对照。浏览器候选流程耗时较短，但内存和成片体积更大，且内容尚未完全一致，暂不直接替换现有导出。',
 'items':[
  '现有原生流程 720.6 秒，Mediabunny 首轮 552.4 秒，WebAV 584.1 秒。单次实验、不同码率控制和编码轮数，不能据此宣称组件在同等画质下稳定更快。',
  '进程树峰值 RSS 分别为 251.7 MiB、1546.5 MiB、2142.8 MiB。浏览器流程将计算压力移到客户端，同时增加了客户端内存需求。',
  'Mediabunny 首轮字幕切换延迟约 0.37 秒，原因是本研究适配器重复扣减入点，不是组件缺陷。已修正并通过 20 秒样本的切换点检查；30 分钟未复测。首轮数据仅作为观测记录，不代表一致性验收通过。',
  '源视频为非方形像素。两浏览器有效画面宽度约 951px，原生约 1048px；原生现有流程改变了显示比例，不能将其当作唯一的视觉正确性标准。Canvas 和 ASS 的字幕字号及位置仍需统一。',
  '全主视频包扫描未见重复 PTS 或逆序 DTS，最大 PTS 间隔约 40ms；包数分别为 44999、45000、45001，三者首尾帧边界未完全一致。',
  '在第 5、900、1796 秒的音频抽样中，Mediabunny 相对原生约提前 21–23ms，WebAV 约延后 7–9ms，未观察到明显累积漂移。这不是口型同步或全音轨验收。',
  '60 分钟组已按用户要求停止，未完成的结果不纳入报告，也未用于推算。标清课程放大至 720p 的结果不能推广到原生 1080p、4K 或复杂多轨项目。'
 ]}
(OUT/'findings.json').write_text(json.dumps(findings,ensure_ascii=False,indent=2),encoding='utf-8')
(OUT/'suite-state.json').write_text(json.dumps({'status':'stopped_by_user','completed_scope_seconds':1800,'cancelled_scope_seconds':3600,'automatic_continuation':False},indent=2),encoding='utf-8')
manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(__file__).parent.iterdir() if p.is_file() and p.suffix in ['.js','.mjs','.py','.json']}
(OUT/'harness-sha256.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')

