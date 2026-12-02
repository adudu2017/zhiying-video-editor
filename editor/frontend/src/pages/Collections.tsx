import { Icon } from "../components/Icon";
import { watchJobs } from "../polling";
import { canUseCompute } from "../localCompute";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  errorMessage,
  request,
  getConfig,
  rememberJob,
  mediaUrl,
  downloadUrl,
} from "../api";
import type { Draft, Job, Output, Page } from "../types";
import {
  AsyncButton,
  PageHeader,
  Pagination,
  Toast,
  useDialog,
  useNotice,
} from "../components/common";
import { total, fmt } from "../../../static/core.js";
const kinds: Record<string, string> = {
  export: "视频导出",
  audio_export: "音频导出",
  asr: "字幕识别",
  pptx: "课件导入",
  demo: "示例素材",
  tts: "语音合成",
  preview: "合成预览",
  semantic: "语义拆课",
  silence: "静音检测",
  translate: "字幕翻译",
  card: "图片生成",
  redact: "脱敏分析",
};
const statusNames: Record<Job["status"], string> = {
  queued: "排队中",
  running: "处理中",
  done: "已完成",
  failed: "失败",
  cancelled: "已取消",
};
function PublishForm({
  output,
  done,
}: {
  output: Output;
  done: () => Promise<void>;
}) {
  const [category, setCategory] = useState("培训微课");
  return (
    <>
      <div className="export-summary">
        <b>{output.title}</b>
        {output.format.toUpperCase()} · 发布后可在中台使用
      </div>
      <label>
        资产分类
        <input
          id="publish-category"
          maxLength={40}
          value={category}
          onChange={(e) => setCategory(e.target.value)}
        />
      </label>
      <div className="dialog-actions">
        <AsyncButton
          id="publish-confirm"
          className="primary"
          action={async () => {
            if (!category.trim() || category.length > 40)
              throw Error("资产分类需填写 1～40 个字符");
            await request("/jobs/" + output.id + "/publish", {
              method: "POST",
              body: { category: category.trim() },
            });
            await done();
          }}
        >
          确认发布
        </AsyncButton>
      </div>
    </>
  );
}
function Playback({ output }: { output: Output }) {
  const ref = useRef<HTMLVideoElement | HTMLAudioElement | null>(null);
  useEffect(
    () => () => {
      ref.current?.pause();
    },
    [],
  );
  return output.format === "mp3" ? (
    <>
      <img
        crossOrigin="anonymous"
        className="audio-poster"
        src="/static/audio-cover.png"
        alt="音频封面"
      />
      <audio
        ref={(el) => {
          ref.current = el;
        }}
        controls
        autoPlay
        src={output.url}
        style={{ width: "100%" }}
      />
    </>
  ) : (
    <video
      ref={(el) => {
        ref.current = el;
      }}
      controls
      autoPlay
      playsInline
      src={output.url}
      style={{ width: "100%", maxHeight: "60vh" }}
    />
  );
}
export function Collections({
  kind,
}: {
  kind: "drafts" | "library" | "tasks";
}) {
  const title = { drafts: "草稿箱", library: "成品库", tasks: "任务中心" }[
      kind
    ],
    dialog = useDialog(),
    { notice, notify } = useNotice();
  const [query, setQuery] = useState(""),
    [search, setSearch] = useState(""),
    [status, setStatus] = useState("all"),
    [page, setPage] = useState(1),
    [data, setData] = useState<Page<Draft | Output | Job>>({
      items: [],
      total: 0,
      page: 1,
      pages: 1,
    }),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true);
  const sequence = useRef(0),
    mounted = useRef(true);
  const hasActive = useRef(false);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(query.trim());
      setPage(1);
    }, 250);
    return () => clearTimeout(timer);
  }, [query]);
  const load = useCallback(async () => {
    if (!canUseCompute()) return false;
    const seq = ++sequence.current;
    try {
      await getConfig();
      let result: Page<Draft | Output | Job>;
      if (kind === "drafts") {
        const all = await request<Draft[]>("/projects"),
          rows = all.filter((r) =>
            r.project.name
              .toLocaleLowerCase()
              .includes(search.toLocaleLowerCase()),
          ),
          pages = Math.max(1, Math.ceil(rows.length / 24)),
          current = Math.min(page, pages);
        result = {
          items: rows.slice((current - 1) * 24, current * 24),
          total: rows.length,
          page: current,
          pages,
        };
      } else
        result = await request<Page<Output | Job>>(
          "/" +
            (kind === "library" ? "outputs" : "tasks") +
            "?" +
            new URLSearchParams({ q: search, status, page: String(page) }),
        );
      if (seq === sequence.current && mounted.current) {
        setData(result);
        hasActive.current =
          kind === "tasks" &&
          result.items.some(
            (row) =>
              "status" in row && ["queued", "running"].includes(row.status),
          );
        setError("");
      }
    } catch (e) {
      if (seq === sequence.current && mounted.current)
        setError(errorMessage(e));
      return false;
    } finally {
      if (mounted.current) setLoading(false);
    }
  }, [kind, search, status, page]);
  useEffect(() => {
    mounted.current = true;
    void load();
    const stop =
      kind === "tasks" ? watchJobs(load, () => hasActive.current) : undefined;
    const reconnect = () => {
      if (kind !== "tasks" && canUseCompute()) void load();
    };
    window.addEventListener("zhiying-compute-state", reconnect);
    window.addEventListener("zhiying-media-refresh", reconnect);
    return () => {
      mounted.current = false;
      sequence.current++;
      stop?.();
      window.removeEventListener("zhiying-compute-state", reconnect);
      window.removeEventListener("zhiying-media-refresh", reconnect);
    };
  }, [load, kind]);
  const run = async (fn: () => Promise<void>) => {
    try {
      await fn();
    } catch (e) {
      notify(errorMessage(e));
    }
  };
  const filters =
    kind === "library"
      ? [
          ["all", "全部成品"],
          ["unpublished", "待发布"],
          ["published", "已发布"],
        ]
      : kind === "tasks"
        ? [
            ["all", "全部"],
            ["active", "进行中"],
            ["done", "已完成"],
            ["failed", "失败"],
            ["cancelled", "已取消"],
          ]
        : [];
  const removeDraft = async (row: Draft) => {
    if (
      !(await dialog.confirm(
        "删除草稿",
        `删除“${row.project.name}”？此操作无法撤销，原始素材和已导出成品保留。`,
      ))
    )
      return;
    await request("/projects/" + row.id + "?revision=" + row.revision, {
      method: "DELETE",
    });
    try {
      if (localStorage.getItem("zhiying-mvp-last") === row.id)
        localStorage.removeItem("zhiying-mvp-last");
    } catch {}
    await load();
    notify("草稿已删除");
  };
  return (
    <>
      <PageHeader page={"/" + kind} />
      <main className="library-page">
        <h1>{title}</h1>
        <p>
          {kind === "drafts"
            ? "继续编辑作品，或整理不再需要的草稿。"
            : kind === "library"
              ? "管理已导出的视频与音频，预览、下载并发布到中台。"
              : "集中查看处理进度、完成结果及失败原因。"}
        </p>
        <div className="outputs-toolbar">
          <div className="tabs">
            {filters.map(([value, label]) => (
              <button
                key={value}
                data-status={value}
                aria-pressed={status === value}
                onClick={() => {
                  setStatus(value);
                  setPage(1);
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <input
            id="output-search"
            maxLength={100}
            value={query}
            placeholder={"搜索" + title}
            aria-label={"搜索" + title}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button id="refresh-outputs" onClick={() => void load()}>
            刷新
          </button>
        </div>
        <p id="output-count" className="hint" role="status">
          {loading ? "正在加载…" : `共 ${data.total} 条`}
        </p>
        {error && (
          <p className="error" role="alert">
            加载失败：{error}，可点击刷新重试。
          </p>
        )}
        <div id="published" className="published-grid">
          {data.items.map((item) => {
            if (kind === "drafts") {
              const row = item as Draft,
                p = row.project;
              return (
                <article className="panel output-card" key={row.id}>
                  <a
                    className="output-cover"
                    href={"/?project=" + row.id}
                    aria-label={"编辑 " + p.name}
                  >
                    <img
                      crossOrigin="anonymous"
                      src={mediaUrl("/api/projects/" + row.id + "/cover")}
                      alt={p.name + "封面"}
                      loading="lazy"
                      onError={(e) => {
                        if (
                          !e.currentTarget.src.endsWith(
                            "/static/draft-cover.svg",
                          )
                        )
                          e.currentTarget.src = "/static/draft-cover.svg";
                      }}
                    />
                    <span className="format-tag">
                      {p.clips.length} 个片段 · {total(p).toFixed(1)} 秒
                    </span>
                  </a>
                  <div className="output-meta">
                    <div className="output-title">
                      <h2>{p.name}</h2>
                      <span className="pill">草稿</span>
                    </div>
                    <p className="note">
                      更新于 {new Date(row.updated * 1000).toLocaleString()}
                    </p>
                    <p className="note">
                      {p.aspect} · {p.resolution}p · {p.subtitles.length} 条字幕
                    </p>
                    <div className="output-actions">
                      <a
                        className="button primary"
                        data-edit={row.id}
                        href={"/?project=" + row.id}
                      >
                        继续编辑
                      </a>
                      <button
                        data-delete={row.id}
                        className="danger-text"
                        onClick={() => void run(() => removeDraft(row))}
                      >
                        删除草稿
                      </button>
                    </div>
                  </div>
                </article>
              );
            }
            if (kind === "library") {
              const output = item as Output;
              return (
                <article className="panel output-card" key={output.id}>
                  <button
                    className="output-cover"
                    data-play={output.id}
                    aria-label={"播放 " + output.title}
                    onClick={() =>
                      dialog.open(output.title, <Playback output={output} />)
                    }
                  >
                    <img
                      crossOrigin="anonymous"
                      src={output.cover}
                      alt={output.title + "封面"}
                      loading="lazy"
                      onError={(e) => (e.currentTarget.hidden = true)}
                    />
                    <span className="output-play">
                      <Icon
                        name={output.format === "mp3" ? "audio" : "play"}
                        size={20}
                      />
                    </span>
                    <span className="format-tag">
                      {output.format.toUpperCase()} · {fmt(output.duration)}
                    </span>
                  </button>
                  <div className="output-meta">
                    <div className="output-title">
                      <h2 title={output.title}>{output.title}</h2>
                      <span
                        className={
                          "pill " + (output.published ? "published" : "")
                        }
                      >
                        {output.published ? "已发布" : "待发布"}
                      </span>
                    </div>
                    <p className="note">
                      {new Date(output.created * 1000).toLocaleString()} ·{" "}
                      {(output.size / 1024 / 1024).toFixed(1)} MB
                    </p>
                    {output.expires && (
                      <p className="note">
                        到期：{new Date(output.expires * 1000).toLocaleString()}
                      </p>
                    )}
                    {output.published && (
                      <p className="note">分类：{output.category}</p>
                    )}
                    <div className="output-actions">
                      <a
                        className="button"
                        href={downloadUrl(output.url)}
                        download={
                          output.title.replace(/[\\/:*?"<>|]/g, "_") +
                          "." +
                          output.format
                        }
                      >
                        下载 {output.format.toUpperCase()}
                      </a>
                      {output.published ? (
                        <button
                          className="danger-text"
                          data-unpublish={output.id}
                          onClick={() =>
                            void run(async () => {
                              if (
                                !(await dialog.confirm(
                                  "撤销发布",
                                  `撤销“${output.title}”后将从中台下架，成品保留，可下载及重新发布。已有下载不受影响，已缓冲的播放可能继续。`,
                                ))
                              )
                                return;
                              await request(
                                "/jobs/" + output.id + "/unpublish",
                                { method: "POST" },
                              );
                              await load();
                              notify("已撤销发布，成品保留，可重新发布");
                            })
                          }
                        >
                          撤销发布
                        </button>
                      ) : (
                        <>
                          <AsyncButton
                            data-edit={output.id}
                            action={async () => {
                              const row = await request<Draft>(
                                "/outputs/" + output.id + "/edit",
                                { method: "POST" },
                              );
                              location.href = "/?project=" + row.id;
                            }}
                          >
                            二次编辑
                          </AsyncButton>
                          <button
                            className="primary"
                            data-publish={output.id}
                            onClick={() =>
                              dialog.open(
                                "发布成品",
                                <PublishForm
                                  output={output}
                                  done={async () => {
                                    dialog.close();
                                    await load();
                                    notify("已发布到中台");
                                  }}
                                />,
                              )
                            }
                          >
                            发布到中台
                          </button>
                          <button
                            className="danger-text"
                            data-delete={output.id}
                            onClick={() =>
                              void run(async () => {
                                if (
                                  !(await dialog.confirm(
                                    "删除待发布成品",
                                    `删除“${output.title}”？导出文件将被删除，原始素材及已有草稿保留。`,
                                  ))
                                )
                                  return;
                                await request("/outputs/" + output.id, {
                                  method: "DELETE",
                                });
                                await load();
                                notify("成品已删除");
                              })
                            }
                          >
                            删除
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                </article>
              );
            }
            const job = item as Job;
            return (
              <article
                className="panel task-card"
                key={job.id}
                id={"task-" + job.id}
              >
                <header>
                  <span className="task-icon">
                    <Icon
                      name={job.kind.includes("export") ? "external" : "clock"}
                      size={20}
                    />
                  </span>
                  <span className="pill">{statusNames[job.status]}</span>
                </header>
                <h2>{job.label || kinds[job.kind] || job.kind}</h2>
                <p className="note">
                  {kinds[job.kind] || job.kind} ·{" "}
                  {new Date(job.created * 1000).toLocaleString()}
                </p>
                <progress
                  value={job.progress || 0}
                  max={100}
                  aria-label="任务进度"
                />
                <p className="note">{job.stage}</p>
                {job.failure ? (
                  <>
                    <p className="error">原因：{job.failure.reason}</p>
                    <p className="note">处理建议：{job.failure.action}</p>
                    <p className="note">任务编号：{job.id}</p>
                  </>
                ) : (
                  job.error && <p className="error">{job.error}</p>
                )}
                {job.kind === "asr" && job.status === "done" && (
                  <p className="note">
                    识别成功，共 {job.result.subtitles?.length || 0}{" "}
                    条源字幕。返回剪辑后应用结果，再校对文字和时间；现有字幕不会自动覆盖。
                  </p>
                )}
                <div className="output-actions">
                  {["queued", "running"].includes(job.status) && (
                    <AsyncButton
                      data-cancel={job.id}
                      action={async () => {
                        await request("/jobs/" + job.id + "/cancel", {
                          method: "POST",
                        });
                        await load();
                      }}
                    >
                      取消任务
                    </AsyncButton>
                  )}
                  {job.result.url && (
                    <>
                      <a
                        className="button"
                        href={downloadUrl(job.result.url!)}
                        download
                      >
                        下载成品
                      </a>
                      <a className="button primary" href="/library">
                        查看成品库
                      </a>
                    </>
                  )}
                  {job.kind === "asr" && job.status === "done" && (
                    <a className="button" href="/">
                      返回剪辑校对字幕
                    </a>
                  )}
                  {job.kind === "asr" &&
                    job.asset &&
                    ["failed", "cancelled"].includes(job.status) && (
                      <AsyncButton
                        data-retry={job.id}
                        action={async () => {
                          const result = await request<{ id: string }>(
                            "/jobs",
                            {
                              method: "POST",
                              body: { kind: "asr", asset: job.asset },
                            },
                          );
                          rememberJob(result.id, {
                            kind: "asr",
                            asset: job.asset!,
                            label: job.label,
                          });
                          await load();
                          notify("已提交识别任务");
                        }}
                      >
                        重新识别
                      </AsyncButton>
                    )}
                </div>
              </article>
            );
          })}
          {!loading && !data.items.length && !error && (
            <div className="empty-small">
              暂无匹配的{title}
              <p>
                <a className="button" href="/">
                  返回工作台
                </a>
              </p>
            </div>
          )}
        </div>
        <Pagination page={data.page} pages={data.pages} onPage={setPage} />
      </main>
      <Toast message={notice} />
    </>
  );
}
