import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  agent,
  checkAgent,
  disconnectAgent,
  initializeRuntime,
  pairAgent,
  versionAtLeast,
  setComputeConnected,
  canUseCompute,
  hasSavedAuthorization,
  knownInstallation,
  connectionRequirement,
  type Capability,
  type Installer,
} from "../localCompute";
import { connectionError, capabilityCopy } from "./connectionCopy";
import { Icon } from "./Icon";

export function LocalCompute({ children }: { children: ReactNode }) {
  const [mode, setMode] = useState("loading"),
    [message, setMessage] = useState("正在检查剪辑功能…");
  const [cap, setCap] = useState<Capability | null>(null),
    [installer, setInstaller] = useState<Installer | null>(null);
  const [code, setCode] = useState(""),
    [busy, setBusy] = useState(false),
    [mounted, setMounted] = useState(false),
    [open, setOpen] = useState(true);
  const working = useRef(false);
  const [operation, setOperation] = useState(""),
    [pairError, setPairError] = useState(""),
    [failed, setFailed] = useState(false),
    [checkCount, setCheckCount] = useState(0),
    [checkedAt, setCheckedAt] = useState("");
  const [installed, setInstalled] = useState(knownInstallation);
  const mountedRef = useRef(mounted);
  mountedRef.current = mounted;
  const recoveryFailures = useRef(0);
  async function refreshInstaller() {
    try {
      const response = await fetch("/api/installer", {
        cache: "no-store",
        signal: AbortSignal.timeout(6000),
      });
      if (!response.ok) throw Error("安装包信息获取失败");
      setInstaller(await response.json());
    } catch {
      setInstaller({
        available: false,
        version: "",
        reason: "暂时无法获取下载信息，请检查网络后重试",
      });
    }
  }
  async function check(pairCode?: string, automatic = false) {
    if (working.current) return;
    working.current = true;
    const wasConnected = canUseCompute();
    if (!automatic) setBusy(true);
    setOperation(pairCode ? "pair" : "check");
    setFailed(false);
    setPairError("");
    if (!automatic)
      setMessage(
        pairCode ? "正在连接，请稍候…" : "正在检查连接、视频处理与字幕功能…",
      );
    const installerRefresh = automatic ? Promise.resolve() : refreshInstaller();
    try {
      if (mode === "error") {
        const value = await initializeRuntime();
        setMode(value.mode);
        if (value.mode === "legacy") return;
      }
      if (pairCode) await pairAgent(pairCode);
      const result = await checkAgent(!automatic);
      recoveryFailures.current = 0;
      setCap(result);
      setMessage(
        result.ready
          ? "已连接，可以开始创作"
          : "还有功能需要处理，请按下方提示完成准备",
      );
      if (result.ready) {
        setMounted(true);
        if (!mountedRef.current || pairCode || (automatic && !wasConnected))
          setOpen(false);
        setCode("");
      }
    } catch (e) {
      const detail = connectionError(e);
      const needsPairing = !pairCode && detail.includes("尚未授权");
      setFailed(!needsPairing);
      setMessage(
        needsPairing
          ? "剪辑服务已启动。获取连接码，完成连接即可开始创作。"
          : (pairCode ? "连接失败：" : "检测未通过：") + detail,
      );
      if (pairCode) setPairError(detail);
      setComputeConnected(false);
      setCap(null);
      if (automatic) recoveryFailures.current++;
      if (automatic && mountedRef.current) {
        setMessage(
          detail + " 连接已中断，正在自动恢复。请确认剪辑服务已启动；无需重复下载安装兼容版本。" +
            (!hasSavedAuthorization() ? " 授权失效时只需重新连接。" : ""),
        );
        if (recoveryFailures.current >= 2 || !hasSavedAuthorization())
          setOpen(true);
      }
    } finally {
      await installerRefresh;
      setCheckedAt(new Date().toLocaleTimeString("zh-CN", { hour12: false }));
      setCheckCount((n) => n + 1);
      setBusy(false);
      setOperation("");
      setInstalled(knownInstallation());
      working.current = false;
    }
  }
  const checkRef = useRef(check);
  checkRef.current = check;
  useEffect(() => {
    let active = true;
    initializeRuntime()
      .then(async (value) => {
        if (!active) return;
        setMode(value.mode);
        if (value.mode === "companion") {
          await check();
        }
      })
      .catch((e) => {
        if (active) {
          setMode("error");
          setFailed(true);
          setMessage(connectionError(e));
        }
      });
    const listener = () => {
      setComputeConnected(false);
      setFailed(true);
      setCap(null);
      setMessage(
        "连接已中断或授权失效，正在自动恢复。当前编辑内容已保留，无需重新下载。",
      );
      if (!hasSavedAuthorization()) setOpen(true);
    };
    window.addEventListener("zhiying-compute-error", listener);
    return () => {
      active = false;
      window.removeEventListener("zhiying-compute-error", listener);
    };
  }, []);
  useEffect(() => {
    if (mode !== "companion" || connectionRequirement()) return;
    let disposed = false,
      timer: ReturnType<typeof setTimeout>;
    let last = 0;
    const run = async () => {
      if (disposed) return;
      if (
        !document.hidden &&
        hasSavedAuthorization() &&
        !working.current &&
        Date.now() - last >= 1000
      ) {
        last = Date.now();
        await checkRef.current(undefined, true);
      }
      if (!disposed) {
        clearTimeout(timer);
        timer = setTimeout(
          run,
          document.hidden || !hasSavedAuthorization() || canUseCompute()
            ? 60000
            : Math.min(
                30000,
                1000 * 2 ** Math.min(5, recoveryFailures.current),
              ),
        );
      }
    };
    const wake = () => {
      clearTimeout(timer);
      timer = setTimeout(run, 1000);
    };
    timer = setTimeout(run, 3000);
    window.addEventListener("online", wake);
    window.addEventListener("focus", wake);
    document.addEventListener("visibilitychange", wake);
    window.addEventListener("zhiying-compute-error", wake);
    return () => {
      disposed = true;
      clearTimeout(timer);
      window.removeEventListener("online", wake);
      window.removeEventListener("focus", wake);
      document.removeEventListener("visibilitychange", wake);
      window.removeEventListener("zhiying-compute-error", wake);
    };
  }, [mode]);
  if (mode === "legacy") return <>{children}</>;
  if (!checkedAt && mode !== "error")
    return (
      <main className="compute-restoring" role="status" aria-live="polite">
        <span className="brand-logo" role="img" aria-label="知映" />
        <p>正在恢复工作台…</p>
      </main>
    );
  const update =
    cap && installer?.version && !versionAtLeast(cap.version, installer.version);
  const ready = !!cap?.ready;
  const panel = (
    <section
      className="compute-panel"
      aria-labelledby="compute-title"
      role={mounted ? "dialog" : undefined}
      aria-modal={mounted ? true : undefined}
    >
      <div className="compute-heading">
        <div className="compute-brand">
          <span className="brand-logo" role="img" aria-label="知映" />
          <span>
            知映<span className="compute-brand-divider"> / </span>
            <span className="compute-brand-caption">轻剪工作台</span>
          </span>
        </div>
        {mounted && (
          <button
            className="compute-close"
            onClick={() => setOpen(false)}
            aria-label="关闭剪辑准备"
          >
            <Icon name="close" />
          </button>
        )}
      </div>
      <div className="compute-intro">
        <h1 id="compute-title">
          {ready ? "已连接，继续你的创作" : "剪辑准备"}
        </h1>
        <p>
          {ready
            ? "连接已建立，可在工作台继续剪辑。下方可查看各项功能的可用状态。"
            : "首次使用，只需完成安装与连接。之后打开网页，即可继续创作。"}
        </p>
      </div>
      <div
        className={
          "compute-status " +
          (busy ? "pending" : ready && !failed ? "ready" : "attention")
        }
        role={failed ? "alert" : "status"}
        aria-live="polite"
        aria-busy={busy}
        id="compute-status"
      >
        <span className="compute-status-icon">
          <Icon
            name={busy ? "clock" : ready && !failed ? "check" : "info"}
            size={20}
          />
        </span>
        <span>{message}</span>
      </div>
      {!ready && (
        <div className="compute-install-grid">
          <article>
            <div className="compute-step-heading">
              <span className="compute-step">1</span>
              <h2>{installed ? "启动已安装的剪辑服务" : "安装剪辑服务"}</h2>
              <span className="compute-step-note">
                {installed ? "无需重复下载" : "仅首次需要"}
              </span>
            </div>
            <p>
              {installed
                ? "设备重启或服务退出后，先点击启动。网页会自动恢复有效授权；升级、重装或清除授权后按提示重新连接。"
                : "为视频处理、AI 字幕和成片导出做好准备。安装完成后，仍在网页中操作。"}
            </p>
            {installer?.available ? (
              <a
                className={installed ? "button" : "button primary"}
                id="download-companion"
                href={installer.url}
                download
              >
                <Icon name="download" />
                {installed ? "需要升级或修复时再下载" : "下载并安装"}
              </a>
            ) : (
              <button disabled>暂时无法下载</button>
            )}
            <p className="hint compute-download-meta">
              {installer?.available
                ? installer.format === "zip"
                  ? "适用于 Windows 64 位 · 解压后运行 install.bat，按提示选择安装目录"
                  : `适用于 Windows 64 位${installer.size ? ` · ${(installer.size / 1_000_000).toFixed(0)} MB` : ""}`
                : installer?.reason
                  ? "暂时无法获取下载信息，请稍后重新检测"
                  : "正在获取下载信息…"}
            </p>
            {installer?.direct_url && (
              <a className="text-button" href={installer.direct_url} download>
                直接下载 EXE 安装程序
              </a>
            )}
            <div className="compute-installed">
              <span>已经安装？</span>
              <a
                className={installed ? "button primary" : undefined}
                href="zhiying-assistant://open"
              >
                立即启动
                <Icon name="external" size={14} />
              </a>
            </div>
          </article>
          <article>
            <div className="compute-step-heading">
              <span className="compute-step">2</span>
              <h2>连接当前网页</h2>
            </div>
            <p>
              获取这台电脑的连接码，完成连接后即可使用素材、草稿和剪辑功能。
            </p>
            <a
              className="button"
              href="http://127.0.0.1:17877/connect"
              target="_blank"
              rel="noreferrer"
              id="open-local-connect"
            >
              获取连接码
              <Icon name="external" size={14} />
            </a>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void check(code);
              }}
            >
              <label htmlFor="pair-code-input">6 位连接码</label>
              <div className="compute-pair">
                <input
                  id="pair-code-input"
                  disabled={busy}
                  aria-invalid={!!pairError}
                  aria-describedby={pairError ? "pair-error" : "pair-help"}
                  value={code}
                  onChange={(e) =>
                    setCode(e.target.value.replace(/\D/g, "").slice(0, 6))
                  }
                  maxLength={6}
                  inputMode="numeric"
                  autoComplete="off"
                  placeholder="请输入连接码"
                />
                <button
                  className="primary"
                  disabled={busy || code.length !== 6}
                >
                  {operation === "pair" ? "连接中…" : "连接"}
                </button>
              </div>
              {pairError && (
                <p id="pair-error" className="compute-warning" role="alert">
                  {pairError}
                </p>
              )}
              <p id="pair-help" className="hint">
                5 分钟内有效，仅可使用一次。失效后请重新获取。
              </p>
            </form>
          </article>
        </div>
      )}
      {ready && update && installer?.available && (
        <div className="compute-update">
          <span>
            当前版本兼容，可以继续使用。需要升级时，可直接下载安装程序。
          </span>
          <a href={installer.direct_url || installer.url} download>
            下载更新
          </a>
        </div>
      )}
      {cap && (
        <section
          className="compute-features"
          aria-labelledby="compute-features-title"
        >
          <div className="compute-section-heading">
            <h2 id="compute-features-title">功能状态</h2>
            <span>按需使用，自由创作</span>
          </div>
          <div className="compute-checks">
            {cap.checks.map((c) => {
              const copy = capabilityCopy(c);
              return (
                <div
                  key={c.id}
                  className={c.ready ? "is-ready" : "needs-attention"}
                >
                  <span className="compute-feature-icon">
                    <Icon name={c.ready ? "check" : "info"} size={18} />
                  </span>
                  <div>
                    <b>{copy.name}</b>
                    <p>{copy.detail}</p>
                  </div>
                  <span className={c.ready ? "check-ok" : "check-warn"}>
                    {c.ready ? "可用" : "待完善"}
                  </span>
                </div>
              );
            })}
          </div>
        </section>
      )}
      <div className="compute-footer">
        <div className="compute-actions">
          <button
            id="recheck-companion"
            disabled={busy}
            onClick={() => void check()}
          >
            {busy ? "检测中…" : "重新检测"}
          </button>
          {cap && (
            <button
              disabled={busy}
              onClick={async () => {
                if (working.current) return;
                working.current = true;
                setBusy(true);
                setFailed(false);
                setOperation("diagnostics");
                setMessage("正在试运行字幕识别，请稍候…");
                try {
                  await agent("/agent/diagnostics", {});
                  setMessage("字幕识别试运行通过，可以开始生成字幕。");
                } catch (e) {
                  setFailed(true);
                  setMessage(connectionError(e));
                } finally {
                  setBusy(false);
                  setOperation("");
                  working.current = false;
                }
              }}
            >
              检查字幕功能
            </button>
          )}
          {mounted && (
            <button className="primary" onClick={() => setOpen(false)}>
              返回工作台
              <Icon name="right" />
            </button>
          )}
        </div>
        <p id="compute-last-check" className="hint">
          {busy
            ? "正在更新状态…"
            : checkedAt
              ? `最近检查 ${checkedAt}`
              : "等待检查"}
          <span className="sr-only"> · 已完成 {checkCount} 次检测</span>
        </p>
      </div>
      <div className="compute-footnote">
        <p>素材与草稿保存在这台电脑，只有主动发布的成片会上传到平台。</p>
        {cap && (
          <button
            className="compute-disconnect"
            disabled={busy}
            onClick={async () => {
              if (
                !window.confirm(
                  "断开后，当前网页将无法访问这台电脑的素材和草稿。请先保存未完成的编辑。",
                )
              )
                return;
              try {
                await disconnectAgent();
                location.reload();
              } catch (e) {
                setFailed(true);
                setMessage(connectionError(e));
              }
            }}
          >
            断开连接
          </button>
        )}
      </div>
    </section>
  );
  return (
    <>
      {mounted && children}
      {mounted && (
        <button className="compute-indicator" onClick={() => setOpen(true)}>
          <span
            className={
              "compute-indicator-dot " + (cap?.ready ? "" : "disconnected")
            }
          />
          连接与功能
        </button>
      )}
      {(!mounted || open) && (
        <div className={mounted ? "compute-overlay" : "compute-setup"}>
          {panel}
        </div>
      )}
    </>
  );
}
