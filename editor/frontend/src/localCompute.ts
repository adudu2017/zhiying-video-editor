export interface Runtime {
  mode: "legacy" | "companion";
  base: string;
  protocol: number;
  minimum_version: string;
  latest_version: string;
}
export interface Capability {
  version: string;
  protocol: number;
  ready: boolean;
  checks: { id: string; name: string; ready: boolean; detail: string }[];
}
export interface Installer {
  available: boolean;
  version: string;
  url?: string;
  size?: number;
  sha256?: string;
  reason?: string;
  format?: string;
  payload_size?: number;
  direct_url?: string;
}
let runtime: Runtime = {
  mode: "legacy",
  base: "",
  protocol: 1,
  minimum_version: "1.0.0",
  latest_version: "1.0.0",
};
let token = "",
  mediaToken = "";
let initialized = false;
let connected = false;
let mediaExpires = 0;
let lastCapability: Capability | null = null;
let capabilityAt = 0;
let checking: Promise<Capability> | null = null;
export function hasSavedAuthorization() {
  return !!token;
}
export function knownInstallation() {
  try {
    return !!localStorage.getItem("zhiying-installed-v1");
  } catch {
    return !!lastCapability;
  }
}
export function canUseCompute() {
  return initialized && (runtime.mode === "legacy" || connected);
}
export function setComputeConnected(value: boolean) {
  if (connected === value) return;
  connected = value;
  window.dispatchEvent(new Event("zhiying-compute-state"));
}
export function connectionRequirement() {
  return window.isSecureContext
    ? ""
    : "当前网页使用不安全的 HTTP 地址，无法在此入口连接本地助手。请联系管理员提供受信任的 HTTPS 地址后重新连接；连接码不能解除浏览器限制。仅在门户服务器本机测试时，可使用 http://localhost:" +
        (location.port || "80") +
        "/。";
}
const key = "zhiying-local-companion-v1";
export function currentRuntime() {
  return runtime;
}
export async function initializeRuntime() {
  const response = await fetch("/api/runtime", {
    signal: AbortSignal.timeout(6000),
  });
  if (response.status === 404) {
    initialized = true;
    return runtime;
  }
  if (!response.ok) throw Error("网页运行配置加载失败，请刷新重试");
  const value = await response.json();
  if (value.mode !== "companion" || value.base !== "http://127.0.0.1:17877")
    throw Error("本地计算连接配置无效");
  runtime = value;
  initialized = true;
  try {
    token = localStorage.getItem(key) || "";
  } catch {
    /* Private browser mode. */
  }
  return runtime;
}
export function computeHeaders(): Record<string, string> {
  return runtime.mode === "companion" && token
    ? { Authorization: "Bearer " + token }
    : {};
}
export function apiBase() {
  return runtime.mode === "companion" ? runtime.base : "";
}
export function mediaUrl(path: string) {
  if (runtime.mode === "companion" && path.startsWith(runtime.base + "/api/")) {
    const url = new URL(path);
    url.searchParams.delete("local_media");
    path = url.pathname + url.search;
  }
  if (runtime.mode !== "companion" || !path.startsWith("/api/")) return path;
  return (
    runtime.base +
    path +
    (path.includes("?") ? "&" : "?") +
    "local_media=" +
    encodeURIComponent(mediaToken)
  );
}
export function downloadUrl(path: string) {
  const url = new URL(mediaUrl(path), location.origin);
  url.searchParams.set("download", "1");
  return url.href;
}
export function mapMedia(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(mapMedia);
  if (!value || typeof value !== "object") return value;
  const item = Object.fromEntries(
    Object.entries(value).map(([k, v]) => [
      k,
      ["url", "cover", "preview_url"].includes(k) && typeof v === "string"
        ? mediaUrl(v)
        : mapMedia(v),
    ]),
  );
  if (typeof item.media_kind === "string" && typeof item.id === "string")
    item.preview_url = mediaUrl("/api/assets/" + item.id + "/media");
  return item;
}
export async function agent<T>(path: string, body?: unknown): Promise<T> {
  const requirement = connectionRequirement();
  if (requirement) throw Error(requirement);
  let response: Response;
  const sentToken = token;
  try {
    response = await fetch(runtime.base + path, {
      method: body === undefined ? "GET" : "POST",
      headers: {
        ...computeHeaders(),
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(
        path.includes("/publications/")
          ? 1800000
          : path === "/agent/diagnostics"
            ? 120000
            : 15000,
      ),
    });
  } catch (error) {
    setComputeConnected(false);
    throw Error(
      (error instanceof Error &&
      ["TimeoutError", "AbortError"].includes(error.name)
        ? "本地助手响应超时。"
        : "无法连接本地助手，可能尚未启动或被浏览器权限拦截。") +
        "请先打开本地连接面板确认助手运行，再检查浏览器对当前网站的本地网络／回环网络访问权限，允许后点击重新检测。",
    );
  }
  if (!response.ok) {
    const result = await response.json().catch(() => ({}));
    if (response.status === 401) {
      setComputeConnected(false);
      try {
        const saved = localStorage.getItem(key) || "";
        if (token === sentToken && saved === sentToken) {
          localStorage.removeItem(key);
          token = "";
          mediaToken = "";
          mediaExpires = 0;
        } else if (saved && saved !== sentToken) token = saved;
      } catch {
        if (token === sentToken) {
          token = "";
          mediaToken = "";
          mediaExpires = 0;
        }
      }
    }
    throw Error(
      typeof result.detail === "string"
        ? result.detail
        : `本地助手请求失败（${response.status}）`,
    );
  }
  return response.json();
}
export function versionAtLeast(actual: string, required: string) {
  const a = actual.split(".").map(Number),
    b = required.split(".").map(Number);
  if (
    a.length !== 3 ||
    b.length !== 3 ||
    [...a, ...b].some((n) => !Number.isInteger(n))
  )
    return false;
  for (let i = 0; i < 3; i++) {
    if (a[i] !== b[i]) return a[i] > b[i];
  }
  return true;
}
export function checkAgent(force = true): Promise<Capability> {
  return (checking ??= performCheck(force).finally(() => {
    checking = null;
  }));
}
async function performCheck(force: boolean): Promise<Capability> {
  const health = await agent<{
    product: string;
    protocol: number;
    version: string;
  }>("/agent/health");
  if (health.product !== "zhiying-companion")
    throw Error("本机端口被其他应用占用，请检查安装");
  try {
    localStorage.setItem("zhiying-installed-v1", health.version);
  } catch {}
  if (
    health.protocol !== runtime.protocol ||
    !versionAtLeast(health.version, runtime.minimum_version)
  )
    throw Error("本地助手版本不兼容，请下载安装新版");
  if (!token)
    throw Error("助手已启动，尚未授权此网页。请打开本地连接面板，输入连接码。");
  if (!connected || !mediaToken || Date.now() >= mediaExpires - 12 * 3600000) {
    const oldMedia = mediaToken;
    const session = await agent<{
      media_token: string;
      media_expires?: number;
    }>("/agent/session", { media_token: mediaToken });
    mediaToken = session.media_token;
    mediaExpires = session.media_expires
      ? session.media_expires * 1000
      : Date.now() + 86400000;
    if (connected && oldMedia !== mediaToken)
      window.dispatchEvent(new Event("zhiying-media-refresh"));
  }
  const reload =
    force ||
    !connected ||
    !lastCapability ||
    lastCapability.version !== health.version ||
    Date.now() - capabilityAt > 300000;
  const capability = reload
    ? await agent<Capability>("/agent/capabilities")
    : lastCapability!;
  lastCapability = capability;
  if (reload) capabilityAt = Date.now();
  setComputeConnected(capability.ready);
  return capability;
}
export async function pairAgent(code: string) {
  if (!/^\d{6}$/.test(code))
    throw Error("请输入本地连接面板中的 6 位数字连接码");
  const result = await agent<{ token: string; media_token: string }>(
    "/agent/pair",
    { code },
  );
  token = result.token;
  mediaToken = result.media_token;
  mediaExpires = Date.now() + 86400000;
  try {
    localStorage.setItem(key, token);
  } catch {}
}
export async function disconnectAgent() {
  await agent("/agent/revoke", {});
  setComputeConnected(false);
  token = "";
  mediaToken = "";
  mediaExpires = 0;
  try {
    localStorage.removeItem(key);
  } catch {}
}
window.addEventListener("storage", (event) => {
  if (event.key !== key) return;
  token = event.newValue || "";
  mediaToken = "";
  mediaExpires = 0;
  setComputeConnected(false);
  window.dispatchEvent(new Event("zhiying-compute-error"));
});
