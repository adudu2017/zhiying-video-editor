# 浏览器导出独立调研验证

此目录是研究工具，不接入现有 React/TypeScript 编辑器，不改动生产依赖、项目数据或服务配置。

## 测试口径

- 来源：MIT SICP Lecture 1A，Hal Abelson / Gerald Jay Sussman，官方可下载课程。来源和授权说明保留在 `output/browser-export-bench/SOURCE.json`。
- 原始文件 4374.975 秒、524×360、约 29.97 fps、非方形像素，包含 H.264、AAC、字幕和封面轨道。不是原生高清培训录像。
- 使用同一文件，从 0.37 秒开始裁剪 20、1800、3600 秒；不循环、不推算长视频耗时。
- 输出 1280×720、25 fps、H.264 + AAC 48kHz/128kbps 双声道；三个时段叠加中文测试字幕。这些字幕用于测试，不是课程翻译。
- Native：调用真正的 `editor.media.render`，使用独立数据库；保持现有两轮 libx264 veryfast CRF20、2 线程和 ASS 字幕实现。
- Mediabunny / WebAV：单轮编码、目标视频码率 2 Mbps，Canvas 字幕、OPFS 流式输出。码率控制与原生 CRF 不等价，耗时不可解释为相同画质下编码器性能排名。
- 软件模式显式设置 prefer-software，并禁用 Chrome GPU/加速视频编解码；自动模式只是补充短样本，不能证明某个具体 GPU 被使用。
- 计时：浏览器依赖加载后开始，包含素材解析、处理、写入 OPFS；不包含联网下载、浏览器启动、测试成片复制回工作目录。原生包含实际 renderer 的两轮编码、合并、字幕和输出验证；不含导出后研究副本复制。
- 内存：每 250ms 采样独立 Chrome 进程树或 Python/FFmpeg 进程树的 RSS 和 private bytes；RSS 可能重复计算共享页，不包含 GPU 显存。不能用 JS 堆代替全部内存。
- 单机串行运行；单次实验是初步验证，不是多次统计性能结论。系统其他应用仍可能影响结果。
- 浏览器使用共同的独立测试页面，包含两套库但每次只运行一个引擎；未加载现有 React 工作台。因此这里的峰值不是未来集成后的整个产品峰值，也没有验证导出时的实际剪辑交互体验。

## 运行

在项目根目录使用 Python 3.12 和 Node。依赖只安装到本研究目录：

```powershell
Set-Location tools/browser-export-bench
npm ci
Set-Location ../..
.\.venv312\Scripts\python.exe -m pip install --target tools/browser-export-bench/pydeps psutil==7.2.2
.\.venv312\Scripts\python.exe tools/browser-export-bench/download.py
node tools/browser-export-bench/run.mjs mediabunny 1800 software
node tools/browser-export-bench/run.mjs webav 1800 software
node tools/browser-export-bench/run.mjs native 1800 software
# 同样用 3600 运行三项；不要并行，以免互相争抢 CPU。
.\.venv312\Scripts\python.exe tools/browser-export-bench/verify.py
```

浏览器测试使用独立无头 Chrome 配置，不操作用户正在使用的 Chrome。
导出文件和逐项 JSON、内存采样、诊断日志都位于 `output/browser-export-bench`。

## 实现边界

Mediabunny 1.66.4，WebAV av-cliper 1.2.8，psutil 7.2.2，测试依赖版本锁定。
验证脚本检查时长、音轨、抽样画面及音频相关偏移；它不能证明全部帧完全一致，也不覆盖多片段拼接、变速、PPT 导入、生产 UI 集成或 AI 字幕推理。
原始视频及派生成片保留作者与来源说明；不自动发布到视频中台。

首轮 Mediabunny 适配器错误地对已经映射为输出时间的 `sample.timestamp` 再扣减入点，导致测试字幕延迟 0.37 秒。这是研究适配器错误，不是 Mediabunny 缺陷。首轮证据保存在 `pilot-caption-offset`。按用户后续要求，60 分钟组及自动续跑已经停止，本次交付的是 30 分钟初测报告：保留首轮观测值并标注一致性未通过。修正为 `adapter_version=1.1-caption-output-time` 后的 20 秒样本已复核，30 分钟未复测，不能将短样本修复结果冒充长视频验证完成。

源文件像素宽高比为 1151/1268。短样本有效画面宽度检测（720p 成片、6.6 秒、扫描 y=200）：原生约 1048px，两浏览器约 951px。原生当前 `scale` 后 `setsar=1` 的流程改变了显示比例；不能把原生输出简单视为视觉正确性的唯一标准。本轮只记录，未修改生产代码。Canvas 30px 和 ASS 30 的文字实际大小也不完全一致，需要统一字体度量和绘制规范。
