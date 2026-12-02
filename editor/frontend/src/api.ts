import type { Config } from "./types";
import {
  agent,
  apiBase,
  computeHeaders,
  currentRuntime,
  mapMedia,
  canUseCompute,
  setComputeConnected,
} from "./localCompute";
export { mediaUrl, downloadUrl } from "./localCompute";
let configuration: Promise<Config> | null = null;
export const getConfig = () =>
  (configuration ??= request<Config>("/config").catch((e) => {
    configuration = null;
    throw e;
  }));
export const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : "操作失败，请重试";
export async function request<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    raw?: boolean;
    signal?: AbortSignal;
  } = {},
): Promise<T> {
  if (!canUseCompute())
    throw Error("本地计算尚未连接，请在环境面板连接或重新检测后再操作");
  const publication = path.match(
    /^\/jobs\/([a-f0-9]{24})\/(publish|unpublish)$/,
  );
  if (
    currentRuntime().mode === "companion" &&
    publication &&
    options.method === "POST"
  ) {
    const [, id, operation] = publication;
    if (operation === "unpublish")
      return agent<T>("/agent/publications/" + id + "/unpublish", {});
    const category = (options.body as { category: string }).category;
    const info = await agent<{
      metadata: Record<string, unknown>;
      claimed: boolean;
    }>("/agent/publications/" + id);
    let claim = {};
    if (!info.claimed) {
      const config = await fetch("/api/portal-config").then((r) => r.json());
      const response = await fetch("/api/transfers", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Portal-Token": config.token,
        },
        body: JSON.stringify({ ...info.metadata, category }),
      });
      if (!response.ok) throw Error("门户发布授权失败，请刷新网页后重试");
      claim = await response.json();
    }
    return agent<T>("/agent/publications/" + id + "/publish", {
      ...claim,
      category,
    });
  }
  const headers: Record<string, string> = computeHeaders();
  if (
    currentRuntime().mode !== "companion" &&
    options.method &&
    options.method !== "GET"
  )
    headers["X-Editor-Token"] = (await getConfig()).token;
  if (options.body !== undefined && !options.raw)
    headers["Content-Type"] = "application/json";
  const response = await fetch(apiBase() + "/api" + path, {
    method: options.method || "GET",
    headers,
    signal: options.signal,
    body:
      options.body === undefined
        ? undefined
        : options.raw
          ? (options.body as BodyInit)
          : JSON.stringify(options.body),
  }).catch((error) => {
    if (options.signal?.aborted) throw error;
    if (currentRuntime().mode === "companion") {
      setComputeConnected(false);
      window.dispatchEvent(new Event("zhiying-compute-error"));
      throw Error(
        "本地助手连接中断，请检查组件是否运行。已保存的草稿仍在本机。",
      );
    }
    throw error;
  });
  if (!response.ok) {
    if (response.status === 401 && currentRuntime().mode === "companion") {
      setComputeConnected(false);
      window.dispatchEvent(new Event("zhiying-compute-error"));
    }
    let detail: unknown;
    try {
      detail = (await response.json()).detail;
    } catch {
      /* Non-JSON proxy response. */
    }
    throw Error(
      typeof detail === "string"
        ? detail
        : `请求失败（${response.status}），请稍后重试`,
    );
  }
  return mapMedia(await response.json()) as T;
}
export function rememberJob(
  id: string,
  value: { kind: string; asset?: string; label?: string },
) {
  try {
    const jobs = JSON.parse(localStorage.getItem("zhiying-mvp-jobs") || "{}");
    jobs[id] = value;
    localStorage.setItem(
      "zhiying-mvp-jobs",
      JSON.stringify(Object.fromEntries(Object.entries(jobs).slice(-100))),
    );
  } catch {
    /* Storage may be disabled. */
  }
}
