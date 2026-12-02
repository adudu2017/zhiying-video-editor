# 网页与本地计算组件（当前入口）

默认启动入口已切换为轻量门户：`start-packaged.ps1`、`editor/start.ps1`、`editor/restart.ps1` 启动 `editor.portal:app`，监听 `0.0.0.0:5177`。FFmpeg 和 SenseVoice 不再在门户进程中运行。网页提供本地助手的下载安装、连接码配对、版本和依赖校验、真实模型加载检测。

安装包：`output/local-companion/downloads/zhiying-companion-setup.exe`。本地助手只监听 `127.0.0.1:17877`，工作区位于当前用户目录；发布时才上传成片。操作、HTTPS、企业分发、数据兼容与测试说明见 [本地组件说明](../companion/README.md)。下文旧架构启动说明保留为历史记录，以本节为准。

---

# 知映轻剪：React 前端

## 本地 CPU SenseVoice 与预览修复（2026-11-26）

- 字幕识别完成、尚未应用时，“应用识别结果”为主按钮；重新识别需要确认。识别结果支持时间戳预览、搜索、分页、逐句试听及单独导出 SRT，不会自动覆盖人工字幕。
- “试听本句”的图标、文字与留白均可点击，操作区至少 112 × 44 px；试听中变为暂停图标与“停止试听”，再次点击或到句末停止。试听使用当前剪辑的音量、静音和画面设置。
- 主素材与字幕共用时间轴滚动容器。播放、定位、缩放和窗口尺寸变化时跟随播放头；手动滚动暂停跟随，点击“回到播放头”恢复。
- 默认普通话，新识别中文结果经过 OpenCC `t2s` 转换为简体。已有字幕可以通过“生成 / 导入字幕 → 转为简体”转换，包含裁剪范围外保存的字幕锚点；不修改时间，可撤销。该功能转换字形，不承诺纠正 ASR 错别字或统一地区词汇。
- 默认 SenseVoice Small INT8，来自 FunASR 生态，采用 sherpa-onnx 2.0.3 / ONNX CPU 推理，不安装完整 FunASR 训练工具链或 PyTorch。模型文件 239,233,841 字节；含词表和 Silero VAD 为 240,193,589 字节，约 240.2 MB / 229.1 MiB。SenseVoice Small 约 234M 参数，因此文件体积和参数量都低于 500M。500 MB 是文件总量限制，不是整个应用的内存承诺。模型路径 `data/editor-models/sensevoice-small-int8`，来源、固定提交和 SHA-256 见该目录 SOURCE.json。
- 推理使用 2 个 CPU 线程、VAD 使用 1 个线程，任务队列保持串行。16 kHz 单声道 WAV 以 512 采样点流式读取，VAD 每段最长约 20 秒，不把整段长音频全部加载到内存。CTC token 时间戳用于切句；若 ITN 文字与 token 无法严格对应，则保留真实 VAD 段时间，不按字数虚构时间。中文统一简体。静音不生成字幕，取消或到期不会写入半份结果。
- Whisper 为可选兼容组：`poetry install --with whisper`。新模型包不再捆绑 Tiny / Small 权重；本机原有模型文件保留。如旧环境设置了 `EDITOR_ASR_MODEL`，它仍优先生效，可移除该覆盖或在页面明确选择 SenseVoice。缺失默认模型时明确提示，不自动联网下载。
- 预览高度改为实测窗口 CSS 像素并提供 `vh` 回退，不依赖 `dvh`；画布 CSS 尺寸独立于内部渲染分辨率，按 16:9 / 9:16 / 1:1 完整居中适配，长字幕列表不能撑大预览。比例不匹配时正常留边，填满裁切由片段的画面适配选项控制。

升级时先合并新版源码包和模型包，再执行 `poetry install --only main`，然后 `.\editor\restart.ps1 -SkipFrontendBuild`。若用已导出的 pip 兼容清单，则安装新版 `export/requirements-runtime.txt`。本次新增 `sherpa-onnx==2.0.3` 和同版本 core；OpenCC 保留。默认包不包含 Torch / CUDA / CTranslate2。现有人工字幕不会在升级时自动转换。刷新浏览器以加载新的带哈希名称的 JS / CSS。

本次验证：TypeScript / Vite 构建、53 项相关后端测试、React 全流程真实媒体导出及 SenseVoice 识别。`node editor/check-preview-layout.mjs` 覆盖 8 个窗口尺寸、3 种比例、160 条字幕、四角像素检测和旧高度单位兼容；`node editor/check-subtitle-ux.mjs` 验证字幕编辑。`poetry run python -m editor.check-sensevoice` 在 React 全流程后用隔离配音样本验证真实推理、静音、长音频和取消。

这台电脑的清晰中文合成语音测试：SenseVoice 处理 18.56 秒音频、含首次加载约 2.99 秒；缓存模型后处理 74.23 秒约 4.71 秒。独立 Python 测试进程峰值工作集约 369 MB。该指标包含本次 ASR 探针，不是整个编辑器，也不保证任意输入都低于该值。测试文字正确，输出 7 条简体字幕；不同样本、术语与口音仍需评估。此前同样短样本 Whisper Small 含加载约 8.08 秒、Tiny 约 2.19 秒，仅作为本机冒烟参考，不是通用业务准确率或速度承诺。

实现依据：[SenseVoice](https://github.com/QwenAudio/SenseVoice)、[sherpa-onnx INT8 部署](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html)、[字幕生成](https://k2-fsa.github.io/sherpa/onnx/sense-voice/python-api.html)、[OpenCC Python](https://github.com/yichen0831/opencc-python)。模型许可证与代码许可证分别保留在模型目录及交付声明中。

当前生效入口：`http://127.0.0.1:5177/`。`/`、`/drafts`、`/library`、`/tasks` 均由 Vite 构建的 React 应用提供。以下内容覆盖本次迁移；后文旧静态页面说明保留为历史记录。

## 开发与启动

Python 后端现由 Poetry 管理。首次运行先按 [Poetry 安装与内网源配置](../POETRY.md) 创建 Python 3.12 环境并执行 `poetry install --with dev`；脚本不再固定使用 `.venv312`。现有环境及数据不会自动迁移或删除。

```powershell
# 初次安装依赖；后续使用锁文件可复现安装
npm ci

# 类型检查并构建，再启动 Python 后端及生产前端（5177）
.\editor\start.ps1

# 已有编辑器进程时，安全重启；有活跃任务时拒绝中断
.\editor\restart.ps1

# 开发热更新：保持上述后端运行，在另一终端启动 Vite（5178）
npm run dev:editor

npm run typecheck:editor
npm run build:editor
npm run check:editor
```

本机全局 npm 的安装命令曾因内部模块缺失报错，迁移时使用 Node 安装目录自带的 `npm-cli.js` 安装依赖，没有修改系统 npm。`npm run` 已验证可用；PowerShell 启动 / 重启脚本直接调用项目内的 TypeScript 和 Vite CLI。

启动脚本默认监听 `0.0.0.0:5177`，Vite 开发服务监听 `0.0.0.0:5178`；浏览器使用 `localhost` 或服务器局域网 IP 访问。自定义域名需通过 `EDITOR_ALLOWED_HOSTS` 明确配置。

Vite 开发代理将 `/api`、`/static` 和 `/healthz` 转发至 `http://127.0.0.1:5177`，可用 `EDITOR_API_TARGET` 覆盖后端目标。代理请求仍在服务器本机转发，并设置后端 Origin；Python 的来源检查和编辑令牌保护继续生效。生产构建输出为 `editor/web-dist/`，由 FastAPI 同源托管，生产不依赖 Vite 开发服务器。构建缺失时返回明确的 503 提示。

## 前端结构

- `frontend/src/main.tsx`：React 根节点、错误边界、页面选择和通用弹窗。四个地址支持直接访问与刷新；页面之间正常导航，工作台跳转前先保存。
- `frontend/src/editor/`：React 工作台、素材面板、字幕 / AI 面板、片段属性、时间轴；`store.ts` 使用 `useSyncExternalStore` 管理项目快照、撤销重做、串行保存、任务和导入状态。
- `frontend/src/pages/Collections.tsx`：草稿、成品、任务页面；React 渲染列表、筛选、分页与确认操作。
- `frontend/src/components/common.tsx`：弹窗、提示、表单与分页组件。
- `frontend/src/types.ts` / `api.ts`：项目、片段、字幕、资产、任务与成品类型；统一错误处理及编辑令牌注入。TypeScript 开启 strict，构建前执行独立类型检查。
- `frontend/src/styles/theme.less`：共享 Less 样式与品牌变量，主色 `#c8152d`；保留原有桌面 / 窄屏适配，并为两条时间轴轨道保留足够高度。

React 负责页面渲染、表单事件和应用状态，没有嵌入旧 HTML 工作台，也没有加载旧的 `mvp.js`、`library.js`、`drafts.js`、`tasks.js` 控制器。`static/core.js`（字幕锚点 / 裁剪算法）、`preview.js`（Canvas / 媒体合成）、`playhead.js`（指针拖动）及输入限制助手继续作为共享 JavaScript 底层模块复用；前三者提供 TypeScript 类型声明，预览引擎通过回调连接 React，并在卸载时停止帧循环、释放媒体与监听器。这是保留经过验证算法的明确边界，底层共享模块的内部代码未全部重写为 TypeScript。

原草稿、字幕源记录、素材、导出文件和数据库格式保持兼容。历史高级效果草稿继续只读，防止简化工作台覆盖原效果；ASR 的失败建议、部分重试、成功应用确认保持可用。旧静态 UI 源码作为回归基线保留，正常产品入口不会使用。

## 验证

`npm run check:editor` 先构建，再使用独立数据目录启动真实后端，以本机 Chrome 和 Playwright 验证实际生产 React 页面；也启动临时 Vite 服务验证开发代理 POST。不会操作用户现有浏览器配置或修改用户项目。默认 Chrome 路径为 `C:/Program Files/Google/Chrome/Application/chrome.exe`，其他开发机可调整 `check-react.mjs` 中的路径。

已覆盖：1366×768 / 1920×1080 空白布局；字幕连续输入焦点、搜索替换与撤销；裁剪 / 保存 / 重载 / 恢复字幕；拖动裁剪和播放头定位；分割复制删除；保存冲突保护；真实 FFmpeg MP4 / MP3 导出；发布与撤销、二次编辑、草稿 / 成品删除、任务页；图片和 SRT 导入；AI 提交失败提示与真实本地 Whisper 识别；历史草稿只读。截图及报告位于 `output/react-migration/`。

补充检查：`node editor/check-caption-retime.mjs`、`node editor/check-preview.mjs`、`node editor/check-playhead.mjs`；后端相关 37 项 pytest 通过。`check:editor:legacy` 仅检查保留的旧静态 UI，不代表新版验收。未对 5000 条字幕上限项目或大量并发用户做性能压测。

参考：[React 外部系统与 Effect 生命周期](https://react.dev/reference/react/useEffect)、[Vite 的 TypeScript 与样式处理](https://vite.dev/guide/features.html)。

---

## AI 字幕操作反馈

字幕面板新增折叠使用步骤：导入含清晰人声的素材并加入时间轴 → 生成 → 应用结果 → 逐句试听校对 → 导出。解释原声识别、整份源文件识别后再映射裁剪范围、静音 / 音量不改变识别输入，以及示例提示音不适合作为人声识别样本。

持续显示排队 / 运行阶段、批次素材完成数、识别成功和应用成功。成功不会自动覆盖当前字幕；应用时保护人工校对，部分成功时再次确认仅应用可用结果，并保持字幕源记录随裁剪恢复。当前裁剪区间无文字时提示调整范围，而非伪报识别失败。

失败按素材展示原因、处理建议和任务编号。后端对无音轨、无有效语音、模型缺失 / 损坏、依赖不可用、内存不足、磁盘已满、权限不足、素材失效、解码失败、超时与重启中断等情况提供明确分类。未知故障不猜测根因，完整异常保留在服务日志，页面提供任务编号供排查。任务中心显示相同建议及成功后的下一步。

部分提交失败保留已接受的任务；可只重试未成功素材。同一源素材的排队 / 运行中 ASR 在服务端去重，防止断网重试重复入队。轮询失联显示自动重连，不将其误报为识别失败。刷新后通过服务端任务的素材关联恢复反馈；活跃批次不受最近 50 条任务列表截断影响。

验证：`node editor/check-asr-feedback.mjs`（模拟网络与任务状态的 DOM 交互），`node editor/check-asr-layout.mjs`（上述状态快照在隔离 Chrome 中的 1366×768 / 1920×1080 布局），`tests/test_editor_asr_feedback.py`（分类、接口、工作线程故障、去重与重试），以及 `node editor/check-mvp.mjs` 的真实本地 Whisper / FFmpeg 集成。布局截图位于 `output/asr-feedback/`；快照中的媒体为模拟素材，不用于证明识别准确率。

## 表单输入限制

当前工作台、草稿箱、成品库、任务中心与动态弹窗统一使用 `form-limits.js`。名称最多 100 个字符，所有搜索框 100，分类 40，单条字幕和查找 / 替换内容各 1000，导入文件名 200。字数采用浏览器 maxlength 的 UTF-16 长度规则，服务端模型保持一致，超长截断不保留半个代理字符。

聚焦时显示字数 / 允许范围，超长输入或粘贴有提示；中文输入法仅在组词结束后应用限制。提示浮层不占布局高度，弹窗内提示留在同一顶层。数字输入最多 20 个原始输入字符，片段与字幕时间受素材 / 成片时长约束，片段最短 0.1 秒、成片最长 5 小时。滑块、画面比例、清晰度和导出格式使用既有范围或枚举限制。

文件大小继续遵循上传配置（默认单文件 1024 MB），字幕文件最大 5 MB，最多 5000 条且每条不超过 1000 字符；超长文件名会明确拒绝，不再静默截断。HTTP 查询及写入模型提供独立长度 / 数值校验，失败时返回可读提示，不写入无效数据。

验证：`node editor/check-form-limits.mjs` 覆盖四个页面、中文输入法、动态弹窗、Unicode 和数值输入；`tests/test_editor_form_limits.py` 覆盖上限 / 上限加一、直接 API 绕过、失败不更新草稿、超长文件名与分类、Unicode 二次编辑；`node editor/check-mvp.mjs` 同时加载真实限制脚本验证完整编辑流程。

## 预览区高度回归修复

移除空白状态的 `max-content` 网格行高和随内容增长的预览面板规则。跨行素材库的长列表原先会把首行撑到数千像素高；现在桌面使用受窗口高度约束的轨道，素材列表在自身面板内滚动。画布、视频、图片和空白提示均定位在有限尺寸的预览容器内，不参与页面固有高度计算。小窗口允许有限的页面滚动。

`node editor/check-layout.mjs` 使用独立临时 Chrome 配置运行本机无头浏览器，加载当前 HTML/CSS 与隔离的素材卡片，不读写用户浏览器配置或项目。覆盖三组窗口尺寸、0/16/40 份素材、空白/横屏/竖屏/图片预览；断言预览高度、提示全部可见、列表内部滚动、时间轴位置和横向溢出，并生成截图及 `output/preview-layout/verification.json`。此前远程浏览器无法连接本机的视觉验证限制，已通过这项本机渲染验证补足。

## 草稿箱、成品库、任务中心

- `/drafts`：与成品库共享封面卡片、搜索、分页和导航；通过 `/?project=ID` 继续编辑，删除时检查草稿版本，保留原素材和导出成品。
- `/library`：待发布成品支持二次编辑和删除。二次编辑从导出快照创建独立草稿，保留片段、字幕及字幕源记录；源素材已到期或删除时明确报错。已发布成品需要先撤销发布。
- 删除待发布成品会移除本地导出文件与封面、标记记录删除，阻止继续下载、发布及二次编辑。不会删除原素材、其他草稿或其他导出。撤销发布后中台保留的归档副本继续遵循其原留存规则。
- `/tasks`：独立页面，支持状态筛选、搜索分页、自动更新、取消任务、失败字幕识别重试及成品入口；导出提交后仅显示入口提示，不再弹出任务列表。
- 统一主题色 `#c8152d`；导航、按钮、图标、选择态、时间轴及生成 Logo 的 CSS 蒙版使用同一品牌色，favicon 使用原 Logo 的 SVG 着色包装。
- 空白预览改为内容驱动的布局，文字与按钮不再绝对定位在固定高度内；小窗口允许页面滚动，不以裁切隐藏内容。桌面、窄屏及低高度窗口有对应样式。

验收：后端媒体 / 编辑器 / 中台 35 项测试；`node editor/check-mvp.mjs` 覆盖草稿封面和编辑入口、草稿与待发布成品删除、导出快照二次编辑、任务独立页面与筛选。采用隔离数据与真实 API / FFmpeg，DOM 交互不是实机视觉测试。浏览器自动化环境不能访问本机 5177，未完成多尺寸截图验收；本机 HTTP 健康检查和三个页面均返回 200。

## 裁剪与字幕联动

入点、出点及拖动片段边缘按源媒体时间映射字幕。`caption_memory` 保存各片段的完整字幕记录，`subtitles` 仅包含当前成片中可见的字幕：裁剪不改写校对文字，拉回裁剪范围可恢复被隐藏的句子，保存和重新打开后同样有效。后续片段字幕随成片时间移动；片段分割处的连续同一句不重复显示，复制片段的字幕可独立校对。

手动删除字幕会删除相应记录；显式重新导入 SRT 或应用识别结果会替换原记录，操作均可撤销。隐藏记录不参与预览、导出及中台索引，到期清理时与字幕一起清除。历史草稿以现存的校对文字初始化；升级前已被裁剪永久移除的文字无法凭空恢复。

测试：`node editor/check-caption-retime.mjs` 验证映射与编辑规则；`node editor/check-mvp.mjs` 验证真实保存、重新打开及入出点恢复；后端测试验证源时间边界、导出排除隐藏文字和留存清理。

## 撤销成品发布

成品库的已发布卡片提供“撤销发布”，确认后恢复为待发布。导出文件、草稿及发布标识保留，支持播放、下载和重新发布，重新发布不会产生重复中台资产。原留存期限不变。

接口：`POST /api/jobs/{jid}/unpublish`，使用现有编辑器写入令牌保护。重复撤销幂等；撤销后中台列表、详情、媒体及字幕检索不再暴露该资产。已下载内容和已发起的播放响应无法追回。新增 `videos.withdrawn` 字段由启动时自动迁移，与分析状态独立，防止后台分析把下架资产重新上架。发布 / 撤销在当前单进程编辑器内串行执行。

验证：`python -m pytest tests/test_editor_media_mvp.py -q` 覆盖 MP4 / MP3 撤销、权限、重复提交、后台状态更新、跨库写入失败重试及再次发布；`node editor/check-mvp.mjs` 覆盖列表确认 / 取消、筛选切换、保留下载和重新发布。

## 字幕校对操作

- 点击时间轴字幕，直接打开加宽的字幕面板并定位编辑框；已有字幕时收起生成工具。
- 文字输入即时更新预览和自动保存，同一输入会话可一步撤销；中文输入法组词结束后提交。
- 上一条 / 下一条支持 Alt+↑ / Alt+↓；试听本句会在该条结束时暂停，播放时可跟随字幕。
- 搜索筛选字幕；查找替换按字面文本、区分大小写处理所有字幕，提交前显示影响条数，整体支持撤销。
- 放置文字光标和播放头后可拆分字幕，也可合并下一条；通过“设为开始 / 结束”将当前播放时间填入字幕时间。
- 时间或空文本不合法时不写入草稿，批量操作不得产生空字幕或超长字幕。编辑作用于当前草稿，不改动原始媒体。
- 画面里已经烧录的字幕不能直接修改，新增字幕可能叠加；请优先使用无字幕原片。

验证：`node editor/check-mvp.mjs` 覆盖时间轴定位、连续输入焦点和光标保持、输入自动保存及一步撤销、逐句试听终止、查找替换、拆分合并、时间定位、非法输入与原有导出发布。使用隔离数据目录和真实后端，界面交互由 JSDOM 验证，不等同于浏览器视觉验收。

# 知映轻剪 MVP

普通无字幕视频验收：`node editor/check-plain-video.mjs` 使用自制 H.264/AAC 动态测试画面和中文系统配音，不含内嵌文字或字幕流，另测无音轨视频。覆盖导入、一键加入时间轴、非整数源时长的裁剪、无字幕导出、实际本地 ASR、页面刷新后复用结果、人工校对保护、字幕时间映射及导出字幕像素。样本、两种成品和 JSON 验证结果保存在 `output/plain-video-check/`。这不是实际讲师视频的识别准确率评测；UI 检查为 DOM 集成测试，媒体由 FFmpeg/PyAV 实际处理。

未生成可编辑字幕的成片会提示可直接导出或生成字幕；无音轨时解释无法 ASR，并提供 SRT/手动字幕入口。导入后提供“加入时间轴”，已完成的识别可在刷新或重新打开草稿后复用，重新应用前保护已校对字幕。修改单侧裁剪边界时保留另一侧真实精度，避免界面四舍五入导致源时长越界。

红色播放头支持直接拖动和刻度点击定位；拖动时显示百分之一秒时间码，并按 25 fps 预览对应帧，松开后保持暂停。拖动到视口边缘可自动滚动，支持横向滚动与缩放后的正确坐标映射；Esc/失焦取消并返回原位置。播放头获得焦点后，左右键逐帧，Shift+左右键每次一秒，Home/End 定位首尾。此操作不改变项目内容或产生草稿版本。验证：`node editor/check-playhead.mjs`。

工作台样式统一由 `static/theme.css` 管理：主色 `#5654df`，正文 `#253047`，辅助文字 `#65728a`，背景 `#f5f6fa`；字号按 12/14/16/20/28px 分层。素材封面完整等比显示，文字与操作放在封面下方；历史封面缓存已升级，避免继续使用旧裁切结果。

时间轴选中片段后，可拖动两端手柄缩短或延长源区间，按 25 fps 对齐，最短 0.1 秒；视频/音频不能超出原素材时长，图片可延长展示。拖动中显示入/出点与时长并预览边界画面，松开后同步字幕并自动保存；Esc 或窗口失焦取消，单次拖动对应一次撤销。手柄可用方向键逐帧调整（Shift 为十帧）；“裁掉前段/后段”按播放位置裁剪选中片段。操作不修改源文件，也不通过变速延长素材。

2026-11-25 更新：工作台仅展示素材导入、主时间轴基础剪辑、AI 字幕、预览、导出与发布。

- 入口 `http://127.0.0.1:5177/`；成品库 `http://127.0.0.1:5177/library` 展示所有已完成 MP4 / MP3 导出，支持状态筛选、搜索、分页、回看、下载与发布。待处理任务仍在工作台的“任务”中。
- 视频与示例素材使用真实画面封面；音频统一使用 `static/audio-cover.png`。音频可导入 MP3/WAV/M4A/AAC/OGG/FLAC，在主轨裁剪、分割、排序、复制、调整音量、静音及生成字幕。暂不提供独立背景音乐轨和多轨混音。
- 导出选 MP4 时音频片段显示统一封面；选 MP3 时仅输出主轨声音。图片和无声音的视频片段保留对应长度的静音，字幕可单独导出 SRT。两种成品均可发布。
- 素材删除移至可恢复回收站，不立即释放磁盘空间。服务端阻止删除被草稿或进行中任务引用的素材；恢复不延长原到期时间。完成的成品是独立文件，不受素材回收影响。
- 用户界面不再提供考试材料留存设置；既有考试素材、派生成品与缓存封面仍继承并执行原到期时间。
- 历史高级草稿只读保留，不会在 MVP 中静默清除脱敏或关键帧等设置。
- Logo 由内置 image_gen 生成，项目文件为 `static/zhiying-logo.png`，提示词见 `static/zhiying-logo.prompt.txt`；已替换工作台、成品库和 favicon。
- 回归命令：`node editor/check-preview.mjs`、`npm run check:editor`、`.venv312/Scripts/python.exe -m pytest tests/test_editor.py tests/test_editor_v2.py tests/test_editor_media_mvp.py -q`。

以下保留历史完整版的实现说明；高级能力的后端与源码用于兼容旧数据，当前 MVP 不展示这些入口。

本机新版入口：http://127.0.0.1:5177/ 。已发布资产：http://127.0.0.1:5177/library 。中台 Mock 导航中的“视频剪辑”已指向新版。

## 启动与数据

```powershell
cd D:\video_platform
.\editor\start.ps1
```

启动脚本使用 `data/editor-v2/`，一个 Uvicorn 进程、一个重任务工作线程。旧版 `data/editor/` 与原监考服务未删除或停止。新版初次启动复制了原素材、导出和草稿，之后两个版本独立保存。直接运行 uvicorn 时必须显式设置 `EDITOR_DATA` 才会使用新版目录；模块默认目录仍兼容旧版。

平台发布复用 `app.core` 的 `platform.db`、`videos`、`segments` 和 `audit` 表；平台数据根目录由 `APP_DATA` 决定，默认项目 `data/`。本地成片写入 `objects/video-platform/edited/`，不是浏览器中的模拟数据。既有平台服务连接相同 APP_DATA 后可访问这些资产。发布版本与导出任务绑定，重复发布幂等。

## 本次新增

- 图片：PNG、JPEG、WebP，透明区域统一为深色背景，每张默认 5 秒，可调整时长、主轨或画中画。
- PPTX：LibreOffice 独立无界面配置转换 PDF，Poppler 逐页转图片；1–100 页、最高 1600 像素页面。保留静态版式，不保留动画、嵌入视频和讲者备注。不支持含宏、嵌入对象或外链媒体的课件。旧 `.ppt` 请先另存为 PPTX。
- 时间轴：25 fps 逐帧定位、数字时间输入、缩放、边缘裁剪、播放头/字幕边界吸附、分割、排序、复制、删除、锁定、撤销重做及版本化自动保存。
- 实时预览：Canvas 合成主轨、图片、字幕、标题水印、画中画、局部遮盖及关键帧；主轨声音和配乐随时间轴播放。不同浏览器的解码、调色和字体可与最终成片略有差异；降噪、响度统一、超过 100% 的原声增益以 FFmpeg 合成预览/导出为准。
- 关键帧：源素材时间坐标，1–4 倍缩放、焦点 X/Y、线性插值，提供渐进放大再还原预设。变速和裁剪保留源时间锚点。暂不提供贝塞尔速度曲线、自动运动跟踪。
- 本地 AI 语义拆课：量化多语言 MiniLM（ONNX CPU 2 线程）计算字幕语义变化；结合最短时长和目标最长时长建议边界，标题摘自原文，创建独立草稿。语义分析最多 2000 条字幕；长句、缺少字幕边界时不能保证严格满足目标最长时长。此能力不需要云端模型。
- 自动脱敏：RapidOCR 本地识别手机号、邮箱、身份证号/银行卡号模式和自定义词，生成时间区间内的不透明遮盖；可选 YuNet 人脸遮盖；匹配成片字幕后替换文字，对相应主轨区间整句消音。结果先建立独立副本，预览后可以在“脱敏区间”移除误报。
- 发布：正式导出后在任务中点击“发布到中台”，保存成片、分类、字幕索引和审计记录；资产页支持实际播放和 Range 请求。

自动脱敏每秒抽取视频帧，单次最长 30 分钟；图片只扫描一次。它不是完整泄露防护或逐帧跟踪：短暂出现、低清、遮挡和 OCR 错字可能漏检，号码匹配也可能误报。主轨外的画中画应先导出回存后再扫描；配乐/旁白轨没有自动语音内容复核，需要单独检查。没有字幕时不能自动检测语音中的敏感内容，应先识别并校对字幕。

原有功能继续保留：视频/音频导入、0.25–4 倍速、旋转与适配、基础调色、淡入淡出、降噪、字幕识别/导入/编辑/烧录、配乐、画中画、本机中文配音、按文字剪辑、静音检测、关键词检索及 480/720/1080 短边导出。多语言翻译仍需配置 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`，会向配置的服务发送字幕；当前未配置，不显示为可用能力。

## 依赖与模型

当前电脑已安装 FFmpeg、LibreOffice、Poppler、RapidOCR、ONNX Runtime、tokenizers、faster-whisper tiny 和多语言 MiniLM。FFmpeg 可通过 `EDITOR_FFMPEG` 指定，否则使用 imageio-ffmpeg 随包程序。课件转换可用 `EDITOR_SOFFICE`、`EDITOR_PDFTOPPM` 配置路径。禁止同时安装两种提供 cv2 的 wheel 到正在使用的虚拟环境；当前保留 opencv-python-headless，RapidOCR 使用其接口。

语义模型目录默认 `data/editor-models/semantic-minilm`，可用 `EDITOR_SEMANTIC_MODEL` 指定。模型来自 `Xenova/paraphrase-multilingual-MiniLM-L12-v2`，需要 `onnx/model_quantized.onnx`、`tokenizer.json` 和配置文件。运行时只加载本机文件。OCR 模型随 rapidocr-onnxruntime 安装包提供。语音模型通过 `EDITOR_ASR_MODEL` 指定。其他电脑应安装根 requirements、editor requirements 及转换工具，并下载对应模型；正式商用前按各依赖和模型发布方的许可证履行要求。

## 本地发布与 COS

默认 `EDITOR_PUBLISH_BACKEND=local`，本次已真实验收。切换 `cos` 需要配置 `COS_BUCKET`、`COS_REGION`、`TENCENTCLOUD_SECRET_ID`、`TENCENTCLOUD_SECRET_KEY`，可选临时 Token。密钥只放服务器环境，不进入浏览器。COS 分支提供上传、服务端鉴权的 Range 播放代理与到期删除，但本次没有配置云凭据或执行云端验证；生产还需配置私有桶访问策略和生命周期作为留存兜底。

当前仍是本机应用，只有 Host/Origin 校验与页面写入令牌，没有企业账号与租户隔离。不要直接暴露公网端口。平台正式服务有独立的鉴权流程，本地 `/library` 仅作为本机发布验收入口。

## 留存与任务边界

考试素材要求填写考试结束时间，素材、分析结果、导出、回存与发布副本都继承结束后七天的到期时间。到期后接口拒绝访问，检索排除过期资产；工作线程清理本模块拥有的文件、字幕和发布记录。停机期间不执行物理清理，重启后补清；下载到外部目录的副本需要自行管理。原始监考目录不在此模块的清理范围内。普通培训材料默认不自动删除。

重任务串行执行，队列上限 20；运行中取消在处理边界生效，PPT 转换进程可能要等本次转换结束。任务快照固定，后续编辑不会更改已经导出的版本。其他限制：单文件默认 1 GB、主轨最多 200 段、画中画最多 8 段、项目最长 5 小时；未做多小时和高并发压测。

## 验证与演示交付

```powershell
.\.venv312\Scripts\python.exe -m pytest tests/test_editor.py tests/test_editor_v2.py tests/test_platform.py tests/test_proctor.py -q
node editor/check-ui.mjs
.\.venv312\Scripts\python.exe -m editor.verify_v2
.\.venv312\Scripts\python.exe -m editor.make_walkthrough
```

`verify_v2` 会向运行中的 5177 导入明确标记的合成样例，真实执行 PPT 转换、语义推理、OCR、关键帧/脱敏导出和平台发布。`make_walkthrough` 使用 Computer Use 采集的实际界面截图、实际导出的关键帧视频和系统中文语音制作讲解，不是全程屏幕录像。

产物位于 `output/editor-v2/`：验收结果 JSON、示例 PPTX/图片、两段功能验证 MP4、讲解视频、SRT 与章节/配音文稿。界面已在 Chrome 人工式自动操作检查，截图保存在 screens/；DOM 集成测试同时覆盖真实导出和编辑行为。

参考实现文档：[FFmpeg](https://ffmpeg.org/ffmpeg-filters.html)、[RapidOCR](https://rapidai.github.io/RapidOCRDocs/main/en/install_usage/rapidocr/usage/)、[MiniLM ONNX 模型](https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2)。

## 当前运行版本说明

七项新增功能已在 5177 运行。最后补充的发布崩溃重试、COS 播放代理、过期检索排除及取消 PPT 临时文件清理已通过源码测试，但自动审批拦截了服务重启（仅返回 blocked by policy），当前后台进程尚未加载这些最后修正。确认没有编辑任务后，可在本机 PowerShell 手动运行 `D:\video_platform\editor\restart.ps1`。此脚本只检查并重启 5177 的 editor.server 进程，不操作监考服务。

## 产品讲解文案优化版

`editor/walkthrough_copy.json` 保存可编辑的分章标题、画面要点和旁白。讲解改为从一份培训材料出发的实际工作流程，发布安排在重点强调、语义拆课与脱敏复核之后。减少实现术语，保留与用户操作有关的能力边界。

运行 `python -m editor.make_walkthrough` 会生成名称带“文案优化版”的视频、SRT、完整讲解稿和章节数据，工作文件位于 `output/editor-v2/walkthrough-build-natural/`；原讲解视频保留。配音仍使用本机中文系统语音，语速已放缓。

讲解视频单字幕版：`python -m editor.fix_walkthrough_subtitles` 复用优化版配音与主字幕，单独导出不烧录字幕的关键帧演示素材，并移除截图预览区里的源字幕。输出 `知映视频中台_功能讲解_文案优化版_单字幕.mp4`，保留底部主讲解字幕；不修改工作台用户草稿或课程字幕数据。
