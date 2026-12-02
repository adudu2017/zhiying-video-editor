# 知映剪辑：当前部署入口

视频剪辑工作台现采用“网页门户＋本地计算组件”：运行 `start-packaged.ps1` 启动门户，在网页下载安装本地助手并配对后使用。模型、FFmpeg 与任务队列运行在用户电脑，门户负责网页、安装包及成片发布接收。详情见 [本地计算组件部署说明](companion/README.md)。本节优先于下文历史启动说明。

---

## 源码仓库范围

本仓库保存当前工作区源码：`editor/frontend` 为 React + TypeScript + Vite + Less 页面，`editor` 为剪辑与门户服务，`companion` 为 Windows 本地计算组件，`tools` 为构建、交付和验证工具。历史平台与监考原型保留在 `app`、`mock`、`proctor`，不属于剪辑门户的必需服务。

模型权重、Python/Node 依赖目录、FFmpeg 二进制、安装包、用户素材、数据库、日志和本机凭据不进入 Git。克隆源码后需要按 [Poetry 说明](POETRY.md) 安装依赖、执行 `npm ci` 和 `npm run build:editor`；模型与安装包的准备方式见 [组件说明](companion/README.md)。源码仓库不是开箱即用的完整安装包。

门户使用 `0.0.0.0` 监听，指定现有部署端口可运行 `./start-web.ps1 -Port 5187`；客户端仍只监听本机 `127.0.0.1:17877`。连接恢复补丁的交付脚本归档在 `tools/connection_recovery`，其中 payload 和 manifest 保存该补丁发布时的版本，请勿仅更新其中一个文件后直接分发。

---

# 知映 · 企业视频知识平台（一期）

## 后端依赖管理

视频剪辑后端已迁移至 Poetry，详见 [安装与内网源配置](POETRY.md)。原中台 requirements.txt / Dockerfile 保留历史用途。

## 本地视频剪辑工作台

当前剪辑工作台入口为 http://127.0.0.1:5177/ ，前端已迁移到 **React + TypeScript + Vite + Less**。工作台、草稿箱、成品库和任务中心共用组件、主题与类型化接口，支持视频 / 音频 / 图片 / PPT 导入、时间轴裁剪、字幕校对、AI 字幕、导出与发布。运行 `.\editor\start.ps1` 会先完成类型检查和前端构建，再启动服务；开发热更新使用 `npm run dev:editor`（5178，需同时启动后端）。详细说明见 [剪辑工作台说明](editor/README.md)。旧监考、平台 Mock 与历史高级编辑器不在本次前端迁移范围内。

一期应用源码与腾讯云部署配置。当前是单管理员、共享知识空间的试运行版本，不代表完整企业培训系统已上线。

## 本地全界面 Mock 演示（当前体验入口）

在 `D:\video_platform` 目录运行：

```powershell
node mock/server.mjs
```

打开 http://127.0.0.1:5173 。需要本机已有 Node.js，不需要安装依赖、配置账号或连接腾讯云。默认仅监听本机；可设置 `MOCK_PORT` 修改端口。关闭启动终端或按 Ctrl+C 停止服务。

界面覆盖：概览、视频资产与详情、课程中心与详情、我的学习、知识探索、学习助手、AI 内容工坊、SOP、截图找教程、情景陪练、专家经验、知识治理、数据洞察、处理任务、系统设置。工坊包含摘要、讲义、题库、微课、多语言、岗位改编、录制质量、敏感内容、课程脚本、无障碍辅助、数字讲师、工作成果检查等 12 类工具。

- 右上角切换管理员、讲师和学员演示视图；不代表正式权限认证。
- 上传可不选择文件，创建示例资产；选择本地视频后可在当前会话真实播放，但不上传到服务器或 COS。刷新页面后需重新选择文件。
- AI、字幕、指标、视觉识别、陪练与推荐使用预设数据；搜索使用本地关键词匹配，无真实模型推理。
- 元数据、课程进度、笔记、收藏、草稿审核状态保存在浏览器 LocalStorage。系统设置可重置；与 Python 后端及云端数据隔离。
- 可体验生成 → 编辑 → 保存草稿 → 审核 → 模拟发布，所有发布仅修改本地演示状态。

源码位于 `mock/`。开发检查：安装开发依赖后执行 `node mock/check.mjs`，覆盖 41 个页面/子页面渲染和主要交互的 DOM 集成检查。此检查不替代浏览器视觉与真实媒体、云服务验收。

## 已实现

独立的本地 AI 监考原型已加入 `proctor/`：真实摄像头/语音活动检测、屏幕录像、异常事件、人工复核，以及不使用设备的场景模拟。启动与验证步骤见 [监考说明](proctor/README.md)，入口为 http://127.0.0.1:5174/ 。该原型不调用云 API，也不自动作出考试处置。

- 密码登录、服务端会话、登录频率限制、请求来源校验。
- MP4 上传、格式探测、COS 分块写入、视频目录与分类。
- 服务端鉴权的 Range 视频播放；浏览器不接收云账号密钥。
- 腾讯云 ASR 异步任务、字幕时间轴、WebVTT、SRT/VTT/JSON 字幕导入。
- 大模型摘要与章节，章节时间由服务端根据来源片段解析。
- 中文关键词检索，可选向量服务与 RRF 融合检索。
- 基于字幕的 AI 问答，引用 ID 校验、来源版本校验、点击跳转。
- SQLite 持久任务队列、重启恢复、基础审计和服务配置状态。

## 当前部署状态

- 本地后端测试 14 项通过；JavaScript 语法检查、Python 编译和 COS/ASR SDK 导入通过。
- 云端服务器：上海 `Docker CE-KG1D`，实例 `lhins-5hr27ep8`，公网 IP `43.142.141.96`，控制台显示 4 核 4GB。
- 现有 COS 桶：`aaa-1257871778`，广州 `ap-guangzhou`。桶权限、应用凭据和读写尚未核验。
- 尚未上传或启动云端应用，尚未完成浏览器视觉验收、实际媒体上传、COS 读写和 AI 真实调用。
- Chrome 原生控制连续截图超时，已停止不可靠的界面操作，等待可用连接。

## 部署

使用现有服务器 Docker，独立 Compose 项目名 `video-platform`。先执行只读检查，确认端口、磁盘、内存以及已有业务。

```bash
bash deploy/preflight.sh
```

推荐将发布包解压到新的专用目录，例如 `/home/ubuntu/apps/video-platform`。不覆盖已有项目，不重置服务器、不清理其他容器。

初始化仅在 `.env` 不存在时运行：

```bash
python3 deploy/bootstrap.py
```

它创建只对当前用户可读的 `.env` 和 `.admin-password.txt`；密码不会输出到日志。已有文件不会被覆盖。管理员从服务器本地读取初始密码，不要把密码或云密钥提交到仓库或聊天。

在服务器 `.env` 填写：

| 配置 | 用途 |
| --- | --- |
| `APP_ORIGIN` | 实际访问源，如 `https://video.example.com`，不含路径 |
| `COOKIE_SECURE` | HTTPS 部署保持 `true` |
| `COS_REGION` / `COS_BUCKET` | 已预填广州现有桶 |
| `TENCENTCLOUD_SECRET_ID` / `TENCENTCLOUD_SECRET_KEY` | 服务端最小权限访问凭据 |
| `TENCENTCLOUD_TOKEN` | 使用临时凭据时填写；当前版本需在到期前人工刷新配置并重启 |
| `ASR_ENABLED` | 确认语音识别服务与额度后设为 `true` |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | 已开通的 TokenHub 或兼容模型服务 |
| `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY` / `EMBEDDING_MODEL` | 可选向量服务；为空时明确使用关键词检索 |

必须保持 COS 私有读写。`deploy/cos-policy.example.json` 是当前桶指定前缀的权限模板，需结合账号中的实际 CAM 身份审核绑定。它不包含 ASR 权限，不应给应用主账号全量权限。不要把私钥或 SecretKey 写入浏览器源码。

首次启动：

```bash
bash deploy/deploy.sh
```

应用仅绑定服务器 `127.0.0.1:8088`，不会自动开放防火墙或覆盖已有网关。通过现有企业 HTTPS 反向代理接入，参考 `deploy/nginx.conf.example`，替换域名和证书路径，并将 `APP_ORIGIN` 同步到实际源。模板不能直接覆盖服务器原配置。

无域名时可使用已授权 SSH 连接进行临时验证：

```bash
ssh -L 8088:127.0.0.1:8088 ubuntu@43.142.141.96
```

仅在此回环隧道测试情形，将服务器配置设为 `APP_ORIGIN=http://127.0.0.1:8088`、`COOKIE_SECURE=false`，重建容器后访问 `http://127.0.0.1:8088`。正式 HTTPS 上线需恢复安全 Cookie。公网 HTTP 不适合承载管理员登录和内部视频。

修改环境后用 `docker compose up -d --force-recreate` 使配置生效。

## 云端验收步骤

1. `/healthz` 返回正常，未登录时 `/api/videos` 返回 401。
2. 登录后服务状态显示 COS 已配置；该标记只表示变量齐全，不代表真实连通。
3. 上传一段非敏感测试 MP4，在 COS 控制台确认 `video-platform/originals/` 对象存在。
4. 验证播放、拖动及字幕；退出登录后不可读取视频接口。
5. 启用 ASR，发起任务，确认状态和字幕时间位置；检查云端实际计费。
6. 配置并验证模型服务，生成摘要与章节，提问并核对引用；没有依据的问题不得编造来源。
7. 如启用向量检索，为每个视频建立索引，再测试相关问题。
8. 重启应用后复核视频、字幕和任务状态仍然存在。

## 运行限制

- 仅支持单应用进程 / 单 Worker，部署命令固定 `--workers 1`。当前 SQLite 与内嵌任务 Worker 不可直接横向扩容。
- 一期是管理员共用空间，暂未实现员工账号、SSO、部门权限、课程考试、OCR、SOP、陪练、多租户或完整版本历史。
- 只接收 H.264 MP4，音轨为 AAC/MP3，最长 5 小时、默认最大 1GB。当前不自动转码，也未实现浏览器断点续传。
- 上传会暂存服务器磁盘后写入 COS；播放通过应用代理读取 COS。4GB 服务器适合试运行，不能视作高并发媒体分发方案。
- 上海服务器与广州桶跨地域，需在上线前核算流量与延迟。后续可同地域部署并接入带鉴权的自定义媒体域名/CDN。
- ASR 与大模型按用户明确发起的任务调用，未配置时返回明确错误，不生成演示性假结果。
- 临时凭据没有自动轮换；接入实例角色或独立凭据代理属于后续加固工作。
- 服务中断可能导致尚未持久化远端任务 ID 的 ASR 提交被重复执行；恢复时应核查远端任务，避免重复计费。摘要重试也可能再次产生调用费用。
- 问答校验保证引用存在及版本一致，不等于已自动证明每句回答都被证据支持，使用者应核对原文。
- 检索在内存中扫描字幕，适用于小规模验证；大量视频需迁移到专业检索引擎。
- COS 保存视频，SQLite Docker 卷保存字幕、摘要与元数据，两者都需要备份。更新应用不要执行 `docker compose down -v`。

## 本地测试与打包

```powershell
.\.venv312\Scripts\python.exe -m pytest -q
node --check app/static/app.js
.\.venv312\Scripts\python.exe deploy/build_release.py
```

测试使用隔离临时目录与模拟模型，不会访问云端或产生 AI 费用。媒体探测在单元测试中模拟，因此真实视频兼容性必须另行验收。

发布包使用显式白名单，排除 `.env`、管理员密码、数据和虚拟环境；输出 SHA-256 及源码清单到 `dist/`。

## 官方参考

- 腾讯云 COS Python 预签名：https://cloud.tencent.com.cn/document/product/436/35153
- 腾讯云 ASR 创建任务：https://cloud.tencent.com/document/product/1093/37823
- 腾讯云 ASR 查询任务：https://cloud.tencent.com/document/product/1093/37822
- TokenHub 迁移说明：https://cloud.tencent.com/document/product/1729/131925
