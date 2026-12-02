"""Generate a standalone Chinese HTML research report from measured artifacts."""
import json, html, datetime
from pathlib import Path
OUT=Path(__file__).resolve().parents[2]/'output/browser-export-bench'
def read(name):
    p=OUT/name
    return json.loads(p.read_text(encoding='utf-8')) if p.exists() else None
def esc(x):return html.escape(str(x))
def time_text(seconds):return f'{int(seconds//60)} 分 {seconds%60:.1f} 秒'
def mb(n):return f'{n/1024**2:,.1f}'
rows=[];all_results=[]
for duration in [1800]:
    for engine,label in [('native','现有原生 FFmpeg'),('mediabunny','Mediabunny'),('webav','WebAV')]:
        name=f'{engine}-{duration}s-software';result=read(name+'.json');memory=read(name+'-memory.json')
        if not result or not (OUT/(name+'.mp4')).exists():
            rows.append(f'<tr><td>{duration//60} 分钟</td><td>{label}</td><td colspan="6">尚无完整成片，不能计为成功</td></tr>');continue
        all_results.append({**result,'memory':{k:v for k,v in (memory or {}).items() if k!='samples'}})
        if engine=='mediabunny':label+='（首轮）'
        rows.append(f'<tr><td>{duration//60} 分钟</td><td>{label}</td><td>{time_text(result["seconds"])}</td><td>{duration/result["seconds"]:.2f}×</td>'
                    f'<td>{mb(memory["peak_rss"]) if memory else "—"}</td><td>{mb(memory["peak_private"]) if memory else "—"}</td>'
                    f'<td>{mb(result["output_bytes"])}</td><td><a href="{name}.json">运行记录</a> / <a href="{name}-memory.json">内存</a></td></tr>')
charts=[]
colors={'native':'#4b5563','mediabunny':'#c8152d','webav':'#216e9c'}
for duration in [1800]:
    cases=[r for r in all_results if r['duration']==duration]
    if not cases:continue
    maximum=max(r['seconds'] for r in cases)
    bars=[]
    for i,r in enumerate(cases):
        key=r['name'].split('-')[0];width=680*r['seconds']/maximum
        bars.append(f'<text x="0" y="{i*48+24}">{esc(key)}</text><rect x="125" y="{i*48+6}" width="{width:.1f}" height="27" rx="4" fill="{colors[key]}"/><text x="{135+width:.1f}" y="{i*48+25}">{r["seconds"]:.1f}s</text>')
    charts.append(f'<h3>{duration//60} 分钟成片：完整导出耗时</h3><svg viewBox="0 0 960 {len(cases)*48}" role="img" aria-label="导出耗时对比">'+''.join(bars)+'</svg>')
verification=[]
memory_charts=[]
for duration in [1800]:
    series=[]
    for engine in ['native','mediabunny','webav']:
        name=f'{engine}-{duration}s-software'
        if not any(r['name']==name for r in all_results):continue
        raw=read(name+'-memory.json')
        if raw and raw['samples']:series.append((engine,raw['samples']))
    if not series:continue
    max_time=max(rows[-1]['seconds'] for _,rows in series)
    max_mem=max(r['rss']/1024**3 for _,rows in series for r in rows)*1.1
    svg=['<line x1="60" y1="230" x2="910" y2="230" stroke="#888"/>','<line x1="60" y1="25" x2="60" y2="230" stroke="#888"/>']
    for engine,samples in series:
        stride=max(1,len(samples)//300);selected=samples[::stride]+[samples[-1]]
        points=' '.join(f'{60+850*r["seconds"]/max_time:.1f},{230-200*(r["rss"]/1024**3)/max_mem:.1f}' for r in selected)
        svg.append(f'<polyline fill="none" stroke="{colors[engine]}" stroke-width="2" points="{points}"/>')
    svg.extend([f'<text x="5" y="28">{max_mem:.1f} GiB</text>','<text x="30" y="232">0</text>',f'<text x="740" y="257">运行时间 0–{max_time/60:.1f} 分钟</text>'])
    legend=' / '.join(f'<span style="color:{colors[engine]}">{engine}</span>' for engine,_ in series)
    memory_charts.append(f'<h3>{duration//60} 分钟成片：进程树 RSS 随运行时间变化</h3><p>{legend}</p><svg viewBox="0 0 960 270" role="img" aria-label="内存变化曲线">'+''.join(svg)+'</svg>')
for duration in [1800]:
    v=read(f'verification-{duration}s.json')
    if not v:continue
    lines=[]
    for n,meta in v['metadata'].items():
        video=next(s for s in meta['streams'] if s['type']=='video');audio=next((s for s in meta['streams'] if s['type']=='audio'),None)
        lines.append(f'<li>{esc(n)}：总时长 {meta["duration"]:.3f}s，{video["width"]}×{video["height"]}，{video["fps"]:.4f} fps；音频 '+(f'{audio["sample_rate"]} Hz / {audio["channels"]} 声道' if audio else '缺失')+'。</li>')
    for point in v['audio_alignment_samples']:
        bits=[]
        for n,a in point['vs_native'].items():
            bits.append(f'{n.split("-")[0]}：'+(f'偏移 {a["lag_ms"]:.2f}ms，相关系数 {a["correlation"]:.4f}' if a['lag_ms'] is not None else '静音无法判断'))
        lines.append(f'<li>音频抽样 {point["seconds"]:.2f}s：'+ '；'.join(bits)+'。</li>')
    for n,timing in v.get('packet_timing',{}).items():
        lines.append(f'<li>{n.split("-")[0]} 全主视频包扫描：{timing["video_packets"]} 个包；重复 PTS {timing["duplicate_pts"]}；最大 PTS 间隔 {timing["max_pts_gap_seconds"]:.6f}s；DTS 逆序 {timing["nonmonotonic_dts"]}。</li>')
    verification.append(f'<h3>{duration} 秒样本一致性</h3><ul>'+''.join(lines)+f'</ul><p><a href="verification-{duration}s.json">完整抽样数据</a>。正偏移表示候选音频相对原生输出延后；这不是基于口型识别的绝对音画同步检测。</p><a href="comparison-{duration}s.jpg"><img loading="lazy" src="comparison-{duration}s.jpg" alt="原生、Mediabunny、WebAV 同时间点画面对照"></a>')
source=read('SOURCE.json') or {}
source_meta=read('source-metadata.json') or {}
created=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S UTC+8')
measured_count=len(all_results)
findings=read('findings.json') or {'summary':'长测与抽样验收进行中，暂不下最终替换结论。','items':[]}
doc='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>知映 · 浏览器端长视频导出调研验证</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f6f8;color:#1f2937;font:15px/1.8 "Microsoft YaHei",sans-serif}main{max-width:1180px;margin:32px auto;background:white;padding:40px;border-radius:12px}h1{font-size:27px;line-height:1.4}h2{font-size:21px;margin-top:32px;border-left:4px solid #c8152d;padding-left:12px}h3{font-size:17px}a{color:#a91129}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:10px;border:1px solid #e1e5eb;text-align:left}th{background:#fff1f3}p{margin:12px 0}.note{background:#fff7ed;border-left:4px solid #d97706;padding:15px}.summary{background:#fff1f3;padding:18px;border-radius:8px}img,svg{max-width:100%;height:auto}svg text{font:14px sans-serif}.scroll{overflow:auto}code{background:#f3f4f6;padding:2px 4px}footer{color:#667085;border-top:1px solid #ddd;margin-top:32px;padding-top:16px}@media(max-width:700px){main{margin:0;padding:20px}h1{font-size:23px}}@media print{main{margin:0;padding:0}body{background:white}table{font-size:11px}h2{break-after:avoid}img{max-height:850px;object-fit:contain}}
</style><main>'''
doc+=f'<h1>知映 30 分钟视频导出调研报告</h1><p>生成于 {created} · 已取得 {measured_count}/3 项 30 分钟初测成片 · 60 分钟测试已按要求停止 · 现有产品界面与服务保持不变</p>'
doc+=f'<div class="summary"><b>结论：</b>{esc(findings["summary"])}</div><ul>'+''.join(f'<li>{esc(x)}</li>' for x in findings['items'])+'</ul>'
doc+='''<h2>测试环境与边界</h2><p>本机 Intel Core i5-8265U，4 核 8 线程，约 16 GB 内存。设备实际配有 Intel UHD 620 和 NVIDIA MX250，因此主要长测强制软件路径：Chrome 禁用 GPU 与加速视频编解码，同时设置 prefer-software。无头 Chrome 157；不是企业旧版 Chrome 的兼容性验收。</p>
<p>Mediabunny 1.66.4、WebAV av-cliper 1.2.8；独立依赖目录与锁文件。原生项直接调用现有 editor.media.render，在隔离数据目录中运行，未改产品代码。</p>
<div class="note"><b>不能把此表解释为“相同画质下的编码器速度排名”。</b>原生保留现有两轮编码、libx264 veryfast CRF20、2 线程；浏览器为单轮编码、目标视频码率 2 Mbps。画质控制、H.264 profile、字幕渲染与时间选择均有差异。此处比较的是当前完整流程与两条候选浏览器流程。</div>
<h2>同源课程与工作负载</h2>'''
doc+=f'<p>课程：{esc(source.get("title",""))}；作者 Hal Abelson、Gerald Jay Sussman；MIT OpenCourseWare。<a href="{esc(source.get("page",""))}">官方课程页</a> · <a href="{esc(source.get("license_page",""))}">MIT CSAIL 授权说明</a> · <a href="SOURCE.json">下载地址与 SHA-256</a>。</p>'
doc+='''<p>原始课程长 4374.975 秒（约 72 分 55 秒），171,817,126 字节，524×360、29.97 fps，非方形像素，含 H.264、AAC 及附加字幕/封面。本报告使用同一文件从 0.37 秒裁剪 30 分钟，不循环、不倍乘推算。60 分钟组已按用户要求停止，未取得完整结果，完全排除在本报告之外。输出统一为 1280×720、25 fps、H.264 + AAC 48 kHz/128 kbps 双声道；三段中文字幕用于检验叠加与时间边界，并非课程翻译。</p>
<p><b>这是标清课程上采样至 720p 的测试，不能代表原生 1080p/4K、高运动画面或大量多轨特效。</b>本轮不包含 ASR 推理、PPT 转换、跨机器网络传输及产品界面集成。</p>
<h2>实测结果</h2><div class="scroll"><table><thead><tr><th>成片时长</th><th>方案</th><th>导出耗时</th><th>处理倍率</th><th>峰值 RSS / MiB</th><th>峰值 Private / MiB</th><th>成片 / MiB</th><th>证据</th></tr></thead><tbody>'''+''.join(rows)+'</tbody></table></div>'
doc+='''<p>倍率＝成片时长÷导出耗时，越大越快。RSS 为整个专用浏览器进程树或 Python/FFmpeg 进程树工作集总和，每 250ms 采样；共享页可能重复计算，不含 GPU 显存。Private 为进程私有内存统计，不能等同于物理常驻内存。</p>
<p>浏览器计时包含本地素材解析、处理与写入 OPFS，不含组件下载、浏览器启动及为验收复制文件。原生包含两轮编码、合并、字幕、输出验证，不含研究副本复制。所有长测串行进行；每项仅一次完整运行，不能表达统计置信区间。其他桌面应用及温度/功耗会影响结果。</p>'''+''.join(charts)
doc+='<h2>内存变化</h2>'+''.join(memory_charts)+'<h2>成片一致性检查</h2>'+''.join(verification)
doc+='''<p>画面对照采用准确解码到目标时间后的帧，并采样字幕切换前后、片中和片尾。全帧 PSNR/MAE 同时受比例、字幕、缩放、色彩与选帧差异影响，不能单独用于评判编码器画质。抽样通过不等于所有帧完全一致；音频相关性检查也不等于口型同步验收。</p>
<h2>后续产品决策</h2><p>保留现有 React + TypeScript 界面，以独立导出适配层接入候选引擎。引入前必须解决本轮发现的显示比例、字幕与时间边界差异，再补原生高清素材、多片段拼接、不同音频布局、长任务取消/恢复以及企业浏览器兼容性验证。当前结果仅用于判断是否值得继续验证，不构成直接替换生产导出的验收。</p>
<p>官方资料：<a href="https://mediabunny.dev/guide/introduction">Mediabunny</a>、<a href="https://mediabunny.dev/guide/writing-media-files">流式输出</a>、<a href="https://github.com/WebAV-Tech/WebAV">WebAV</a>。</p>
<footer>研究脚本：D:/video_platform/tools/browser-export-bench。所有数据留在本机。课程与派生研究成片保留作者和授权说明，未发布到视频中台。</footer></main></html>'''
(OUT/'report.html').write_text(doc,encoding='utf-8')
(OUT/'summary.json').write_text(json.dumps({'generated':created,'results':all_results,'findings':findings},ensure_ascii=False,indent=2),encoding='utf-8')
print(OUT/'report.html')
