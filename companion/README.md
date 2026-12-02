# 知映：网页与本地计算组件

## 使用方式

1. 打开知映网页，下载 `zhiying-install.zip`，完整解压后双击 `install.bat`。脚本从当前门户下载安装程序、校验文件，然后打开安装向导；需要能访问门户。不要直接在压缩包内运行 BAT。
2. 安装包包含 Python 3.12、FFmpeg、SenseVoice Small INT8 与 VAD；无需安装 Poetry、Node、pip 或另外下载模型。ASR 权重、VAD 和词表约 240.2 MB，总安装包还包含运行环境。
3. 从开始菜单启动“Zhiying Local Compute”，或点击网页“启动已安装助手”。安装完成页也可启动。
4. 点击“打开本地连接面板”，把面板中的 6 位连接码输入知映网页。连接码有效期 5 分钟，仅可使用一次。
5. 网页检测 FFmpeg、模型文件/运行库、磁盘和目录写入权限。点击“验证模型加载”可实际加载 SenseVoice 与 VAD，并执行静音推理校验。
6. 导入、预览、草稿保存、字幕识别、视频和音频导出均由这台电脑处理。只有点击“发布”后，助手才流式上传最终成片至原门户；撤销发布后门户停止提供该成片。

安装不是网页静默执行 EXE：浏览器下载安装包，用户运行并确认；企业也可统一分发。当前安装包未使用企业证书签名。

## 架构与数据位置

- `editor.portal:app`：网页、安装包、版本清单及成品接收服务；**没有计算任务提交接口，不加载 FFmpeg、NumPy、ONNX 或 ASR 模型**。
- `editor.server:app` 的 companion 模式：运行在用户电脑，仅绑定 `127.0.0.1:17877`；复用现有单工作线程队列、原生 FFmpeg 和 SenseVoice。
- React 页面在加载时读取 `/api/runtime`。新模式通过配对后的 Bearer 请求本机接口；媒体 URL 使用独立、仅允许读取媒体的限时票据。
- 首次安装优先使用 `D:\Zhiying\<用户名>\application`；没有 D 盘时回退到 `%LOCALAPPDATA%\ZhiyingCompanion\application`。安装向导允许自定义程序目录。
- 安装向导另有 Workspace folder 工作区选择页。新工作区默认在所选程序目录的 `workspace`，素材、草稿、成片位于其 `data/editor`，日志在 `logs`，临时文件在 `temp`。模型和运行库随程序安装。
- **升级保留既有程序目录与工作区，不自动搬动旧素材。** 希望从 C 盘迁往 D 盘时，先完成任务并退出服务、备份整个旧工作区，将其复制到新目录，再在安装向导中选择新工作区；若其中 `settings.json` 有绝对的 `editor_data/platform_data` 路径，还需同步调整。确认草稿和素材完整可用后再处理旧目录。不要只移动数据库。
- 网页授权绑定完整 Origin（协议、主机、端口）；有效期 30 天。安装升级保留授权和数据；本地面板支持撤销全部授权。
- 成品发布至门户 `APP_DATA/objects/client-exports`，同时登记平台 videos 表。当前发布存储为门户本地磁盘；本轮未新增 COS 直传、组织登录、多人草稿同步或云端 ASR。
- 草稿与素材属于本机工作区，不自动在不同电脑之间同步。原项目的 `data/editor-v2`、原平台数据保留；安装包不含任何现有用户素材、数据库或凭据。
- 在同一台旧开发电脑复用原数据，可在 `%LOCALAPPDATA%\ZhiyingCompanion\settings.json` 配置绝对路径 `editor_data` 与 `platform_data`，然后停止旧计算服务、启动助手。此配置仅由本机管理员/用户维护，不由网页写入；禁止两个计算进程同时使用同一数据库。旧的本地发布记录仍可撤销，重新发布才上传到门户。
- PPT 导入仍需本机已有 LibreOffice 与 Poppler；检测面板明确展示可用性，不把它们缺失误报为视频导出失败。

## 开发和门户部署

```powershell
# 在源码环境启动网页（默认监听 0.0.0.0:5177）
.\start-web.ps1
# 已构建前端时
.\start-packaged.ps1
# 开发调试本地助手，不安装 EXE
.\start-companion.ps1
```

企业门户可以只安装 `companion/web-requirements.txt`，无需模型或 FFmpeg；把对应解释器路径设置为 `EDITOR_WEB_PYTHON`。已有 Poetry 工程的主依赖继续保留用于本地组件开发。门户需包含 `editor/web-dist`、`editor/static`、`editor/portal.py`、`editor/portal_transfers.py`、`editor/companion_version.py` 和 `app/core.py`，`EDITOR_DOWNLOADS` 指向安装包与 manifest.json 所在目录。

Windows 客户端固定使用本机回环地址，**不能改为 0.0.0.0**；0.0.0.0 仅用于门户监听。不为助手开放入站防火墙端口。

跨电脑企业部署必须使用浏览器信任的 HTTPS 门户，Chrome 可能要求用户允许“本地网络访问”。开发机的 localhost / 127.0.0.1 可直接测试。普通内网 HTTP 地址在新 Chrome 中可能被阻止，此时页面显示具体指引；不要关闭浏览器安全机制或自动忽略证书错误。当前方案不依赖 Chrome 扩展，尚未针对企业禁用本地网络权限的策略开发扩展桥接。

门户应接在企业 SSO/访问网关之后。该项目未新增组织身份系统；发布接口的会话令牌用于来源校验，不替代用户登录。`/api/transfers/{id}/media` 与 `/withdraw` 是助手使用专用随机密钥的服务调用，网关需支持该认证路径，不能返回交互登录页；不得把主账号 Cookie 或对象存储长期密钥分发给客户端。反向代理需要透传正确 Host 和 HTTPS 协议，并限制可信代理；上传大小/超时应与培训视频规格一致。

## 企业软件分发与更新

- 企业静默分发可直接使用 EXE：`zhiying-companion-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="D:\Zhiying\application" /WORKSPACE="D:\Zhiying\workspace"`，按当前用户安装；目录需具有写权限。网页 ZIP 引导包仍由用户确认安装，不能静默绕过企业权限。
- 登录自启可在安装时勾选；取消任务参数可用 `/TASKS="!autostart"`。安装注册 `zhiying-assistant://` 启动协议。
- 版本与 SHA-256 由 `manifest.json` 提供。网页检查协议版本和最低版本，并提供最新版安装包入口。
- 升级复用原安装位置。安装器会请求助手在空闲时退出；存在排队或执行中的任务时拒绝覆盖文件。重试升级前需完成或取消任务。
- 卸载通过 Windows 应用管理执行；卸载前检查活动任务。卸载删除应用、启动项与协议注册，保留独立的用户数据目录。
- 企业正式分发时用组织代码签名证书签名 EXE，重新计算 SHA-256 并更新清单；当前交付为可测试的未签名包。
- 暂未实现后台自动下载/静默更新、集中设备管理、升级失败自动回滚或企业策略安装浏览器扩展。已有软件中心可分发该安装包；网页入口支持用户主动升级。

## 1.1.1 封面修复

- 视频封面在限定时间与采样次数内寻找非黑帧；素材和成品的旧黑帧缓存自动更新，黑场素材显示可见占位封面。
- 初次打开成片展示封面，播放、拖动播放头或定位字幕后显示实际剪辑画面。封面不改变视频内容、时间戳或导出结果。
- 草稿封面取首片段裁剪范围内的画面；素材预览增加视频 poster。
- 本版需同步更新门户与 1.1.1 组件。无需重新上传历史素材或重新合成已有成片。

## 1.1.0 使用变化

- 门户和客户端一起更新，客户端最低版本为 1.1.0。仅更新网页不能修复导出响应和多音轨合成。
- 成片下载改为附件；直接打开媒体链接也允许浏览器播放。素材封面按授权跨来源加载，失败显示默认封面。
- “音轨”页可添加最多 16 条配音、背景音乐和音效，独立调整位置、裁剪、音量、静音、循环及淡入淡出；主素材决定总时长，超出部分截断。主轨与附加音轨一起预览、导出 MP4/MP3。
- 字幕生成固定使用 SenseVoice；自动识别和简体中文均将中文规范为简体。优先按句末标点、停顿分段，并合并短碎片，长句仍受阅读时长与长度约束；不保证每句都无需校对。既有字幕不被静默改写，重新识别、预览后应用即可采用新分段。
- 导入区接受从文件管理器拖入的真实文件；普通网页链接或图片地址请先下载再导入。

## 构建与测试

```powershell
npm run build:editor
poetry run python companion/build.py --compiler <InnoSetup安装目录>\ISCC.exe
# 可复用已构建的 Python/模型目录，刷新源码后重新打包
poetry run python companion/build.py --compiler <路径>\ISCC.exe --skip-stage
poetry run python -m pytest tests/test_companion.py
node editor/check-companion.mjs
```

构建从当前已安装、满足 pyproject 约束的依赖复制文件，并记录真实版本到 `RUNTIME-MANIFEST.json`。现有机器的 OpenCV 为同版本 headless wheel，打包时保留该无 GUI 变体。构建输出位于 `output/local-companion/downloads`；`installer-build.log` 保留编译记录。运行时不联网下载依赖。

回退旧架构仅用于既有部署维护：在独立端口手动运行 `python -m uvicorn editor.server:app --host 127.0.0.1 --port 5179`，设置 `EDITOR_DATA` 指向原目录且不启用 `EDITOR_COMPANION`。不要让新旧工作进程同时操作同一个数据库。

## 验证范围

本机开发验证覆盖配对、拒绝未授权/错误来源、失效与撤销、门户无计算路由、真实音频导入与 SenseVoice 推理、跨源视频预览、FFmpeg 导出、成片上传与撤销、助手离线提示。证据见 `output/local-companion`。企业 HTTPS/SSO、不同电脑和企业安全软件/浏览器策略需要目标环境联调，不能据本机验证声称已通过。

## 1.1.2 安装与连接恢复

- 门户协议为 1，最低兼容组件 1.1.0；发布补丁不会自动提高最低版本。只有协议或所需能力不兼容才阻止进入工作台。更新入口按实际可下载的安装包版本比较，避免推荐降级。
- 网页保存授权，设备/服务重启后恢复。可见页面每分钟检查轻量健康状态；依赖信息约每 5 分钟刷新；断线按 2～30 秒退避重试，重新激活页面会提前检查；隐藏页面暂停探测。暂时断线不会卸载编辑器或重复提交任务。
- 有效授权在会话续期时滚动延长 30 天；媒体凭据提前续期并复用，减少多标签页互相挤掉凭据。撤销或已过期授权不能自动恢复；换网站地址、清浏览器数据需重新连接，不需要重新安装。1.1.0/1.1.1 仍兼容，但需客户端增量补丁才能获得滚动续期。
- 中文安装向导保留自定义程序/工作区目录，首次默认优先 D 盘。推荐保留登录 Windows 后自动启动；已手动禁用自动启动时仍尊重选择，可在网页点击“立即启动”。升级不移动素材，不重置工作区与授权。
- 引导 BAT 优先使用系统 curl，支持断点续传；关闭 PowerShell 高频进度更新。安装包校验后缓存，重复执行复用完整文件；已有兼容组件只启动。主动升级/修复用 install.bat -ForceInstall 或网页直接下载 EXE。无 curl 的旧系统使用缓冲流下载。
- 企业发布：先更新门户增量包与中文安装程序分发文件；已安装用户只需客户端小补丁。无需每次重复分发 Python、FFmpeg、模型。前端更新与客户端升级允许错峰。
- 本机测试覆盖真实进程重启、浏览器重开、离线恢复、兼容版本矩阵、下载续传/缓存与安装注册；未执行整机重启，也未替代企业网络和安全策略验收。

## Windows 连接恢复补丁（2026-11-27）

本机单用户组件改用 Windows Selector 事件循环，绕开 Python 3.12 Proactor 在连接关闭/AcceptEx 重置时可能中断清理或关闭监听端口的问题。此设置只在 companion/launch.py 的 --serve 进程生效，不更改门户事件循环或 Python 标准库文件。FFmpeg 使用工作线程中的 subprocess.Popen；现有功能不依赖 asyncio 子进程/管道。Windows Selector 的 512 socket 上限决定本修复面向单用户回环组件，不能直接复用为多用户服务器扩容方案。

正常入口和 Windows 登录启动通过独立守护进程启动计算进程；非零退出时最多重启 5 次，间隔 1/2/4/8/16 秒。退出码写入工作区 logs/companion.log。正常退出不拉起；--stop-if-idle 等待守护进程退出，安装升级时不抢占端口。进行中的任务仍阻止正常退出。崩溃重启不会重新提交正在执行的识别/导出任务；原有任务按服务恢复规则标记失败，需要用户确认后重新执行。清理授权、损坏模型、端口被其他程序占用等不能通过无限重试解决。

源码参考：https://github.com/python/cpython/blob/main/Lib/asyncio/proactor_events.py
平台约束：https://docs.python.org/3.12/library/asyncio-platforms.html#windows
