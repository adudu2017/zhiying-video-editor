# 后端依赖管理（视频剪辑平台）

视频剪辑后端使用 Python 3.12、Poetry 2.2–2.x。`pyproject.toml` 声明依赖，`poetry.lock` 锁定直接及传递依赖。前端继续由 npm / package-lock.json 管理；模型权重仍单独解压，不由 Poetry 下载。

## Windows 安装

若已有可运行的 Poetry，可跳过工具环境安装。以下方式将 Poetry 与业务依赖隔离，也不会修改 Anaconda 或原来的 `.venv312`：

```powershell
py -3.12 -m venv .tools/poetry
.\.tools\poetry\Scripts\python.exe -m pip install "poetry>=2.2,<3"
Set-Alias poetry (Resolve-Path .\.tools\poetry\Scripts\poetry.exe).Path
poetry --version
poetry env use (py -3.12 -c "import sys; print(sys.executable)")
```

默认使用 Poetry 独立缓存环境。`poetry.toml` 设置 `in-project = false`，避免复用已有 `.venv`。可用 `poetry env info --executable` 查看实际 Python；不要将 Poetry 本身安装到它管理的业务环境。

## 内网软件源

Poetry 不读取 pip.ini 的 index-url。**内网电脑应先配置源，再执行 lock / install**：

```powershell
poetry source add --priority=primary internal "http://central.jaf.cmbchina.cn/artifactory/api/pypi/group-pypi/simple/"
poetry lock --regenerate
poetry install --only main
```

显式 primary 源会替代默认 PyPI。交付锁文件在外部软件源解析，切换内网源必须重新生成锁文件，并保存变更后的 pyproject.toml / poetry.lock。Poetry 不能补齐软件源缺失的包或版本；若依赖缺失，应由内部制品库同步，或调整版本约束后重新验证，不能仅靠换工具解决。

可选组在锁定时也参与解析，即使本次不安装 cloud / dev。COS SDK 约束允许日志中已有的 1.9.38，不再强制 1.9.45，但其依赖及其他包在内网的可用性仍须实际解析确认。不要在项目文件中写入账户密码；如果软件源需要认证，通过 Poetry 的本机凭据配置或环境变量提供。

外网环境无需配置内网源，直接使用交付锁文件：

```powershell
poetry check --lock
poetry install --only main
```

## 启动与分组

| 安装方式 | 内容 |
|---|---|
| `poetry install --only main` | 本地剪辑、导出、SenseVoice INT8 字幕、语义/OCR、人脸脱敏运行库；不安装 PyTorch / CTranslate2 |
| `poetry install --with whisper` | 可选 Whisper 兼容运行库；需自行准备对应本地权重，默认交付不包含 Whisper 权重 |
| `poetry install --with dev` | 主依赖 + pytest、PPTX 测试素材生成工具 |
| `poetry install --with cloud` | 主依赖 + COS、腾讯云语音识别 SDK |
| `poetry install --with dev,cloud` | 全部依赖 |

普通 `poetry install` 也仅安装主依赖。依赖安装默认不会移除额外包；只有明确需要完全同步时才使用 `poetry sync`，不要对旧的混合环境执行清理。

```powershell
# 解压源码与模型到同一目录后，按需要恢复包内 VAD / OCR 权重
poetry run python export/restore-bundled-models.py

# 使用交付的已构建页面，不要求安装 Node.js
.\start-packaged.ps1

# 前端开发：安装 npm 依赖后，构建并启动
npm ci
.\editor\start.ps1
# 已启动时可安全重启，活跃任务会阻止重启
.\editor\restart.ps1

# 开发测试
poetry install --with dev
poetry run python -m pytest tests/test_editor.py tests/test_editor_media_mvp.py tests/test_editor_asr_feedback.py tests/test_editor_form_limits.py -q
npm run check:editor
```

访问 http://127.0.0.1:5177/ 。启动脚本与浏览器验收脚本自动读取 Poetry 环境；如需临时使用原来的 Python，可设置 `EDITOR_PYTHON` 为其完整路径。模型恢复脚本由交付包提供，日常开发不需要执行它。

已有旧版本 `.venv312` / `.venv` 时，启动脚本会优先检查 Poetry 环境，再尝试这两个项目内环境。只有 Python 3.12 且运行依赖可导入时才使用；不会自动重装、清理或修改依赖。缺失依赖会在停止旧服务前报告。全新机器仍需按上文安装。

Windows PowerShell 5.1 下，运行检测通过独立进程捕获 stdout / stderr，并以退出码判断成功；`pkg_resources is deprecated` 等弃用警告不会被误判为环境不可用。遇到真正的导入错误仍会列出失败依赖。无需仅为这类警告降级 setuptools。

原版启动脚本报 Poetry environment missing 时，也可以直接指定已经安装好的环境：

```powershell
$env:EDITOR_PYTHON=(Resolve-Path .\.venv312\Scripts\python.exe).Path
$env:EDITOR_ALLOWED_HOSTS='99.14.229.113'
.\editor\restart.ps1 -SkipFrontendBuild
```

启动脚本默认监听 `0.0.0.0:5177`（所有 IPv4 网卡），浏览器使用 `http://localhost:5177/` 或 `http://服务器局域网IP:5177/`；`0.0.0.0` 是监听地址，不是访问地址。Vite 开发服务同样监听 `0.0.0.0:5178`，其后端代理仍使用服务器本机的 127.0.0.1。

自定义域名可在启动前设置 `$env:EDITOR_ALLOWED_HOSTS='editor.company.example'`，多个名称以逗号分隔，不含协议和端口。实际网卡 IP 自动允许，来源检查与写入令牌继续生效。局域网访问者共享同一工作空间，目前没有用户级权限隔离；其他电脑连接仍取决于所在网络和主机防火墙是否允许相应端口。

## 日常维护和范围

```powershell
poetry add 包名
poetry add --group dev 包名
poetry add --group cloud 包名
poetry update 包名
poetry check --lock
```

提交 pyproject.toml 与 poetry.lock，不提交虚拟环境、令牌或业务数据。添加 / 更新依赖后先做相关回归，再重新交付。

根目录 requirements.txt、Dockerfile、compose.yaml 仍供历史中台服务使用；proctor/requirements.txt 仍供独立监考服务使用。本次 Poetry 清单针对视频剪辑及其必要发布适配，不应直接用于启动整个监考服务。交付包的 export/requirements-runtime.txt 是从 Poetry 锁文件导出的 pip 兼容清单，不是第二份手工维护的依赖来源。

导出维护工具使用 `poetry-plugin-export`（安装在 Poetry 工具环境，不是业务依赖）；接收方正常 install / run 不需要该插件。PPTX 转换所需 LibreOffice / Poppler、FFmpeg 系统替代路径及本地模型等外部文件继续按原部署说明配置。

参考：[Poetry 软件源配置](https://python-poetry.org/docs/repositories/)、[依赖组](https://python-poetry.org/docs/managing-dependencies/)、[锁文件与安装](https://python-poetry.org/docs/basic-usage/)。
