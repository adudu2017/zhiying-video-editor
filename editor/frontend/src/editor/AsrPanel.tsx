import { Icon } from "../components/Icon";
import { useMemo, useState, useEffect } from "react";
import { sourceCaptions, srt, fmt } from "../../../static/core.js";
import type { Asset, Failure, Job } from "../types";
import { useDialog } from "../components/common";
import type { EditorState, EditorStore } from "./store";

export function asrView(s: EditorState) {
  const sources = [...new Set(s.project.clips.map((c) => c.asset))],
    audio = sources.filter((id) => s.assets.find((a) => a.id === id)?.audio),
    latest = new Map<string, Job>();
  for (const j of s.jobs)
    if (
      j.kind === "asr" &&
      j.asset &&
      sources.includes(j.asset) &&
      !latest.has(j.asset)
    )
      latest.set(j.asset, j);
  const active = [...latest.values()].filter((j) =>
      ["queued", "running"].includes(j.status),
    ),
    busy = s.asrPending || active.length > 0;
  const failures: [string, Failure, string?][] = [...latest]
    .filter(([, j]) => ["failed", "cancelled"].includes(j.status))
    .map(([id, j]) => [
      id,
      j.failure || {
        reason:
          j.status === "cancelled"
            ? "字幕识别已取消"
            : j.error || "字幕识别未完成",
        action:
          "可检查原声后重试，或导入 SRT；仍失败时将任务编号提供给管理员。",
      },
      j.id,
    ]);
  for (const [id, failure] of Object.entries(s.asrErrors))
    if (sources.includes(id)) failures.push([id, failure]);
  const usable = s.assets.filter(
      (a) =>
        !["queued", "running", "failed", "cancelled"].includes(
          latest.get(a.id)?.status || "",
        ) && !s.asrErrors[a.id],
    ),
    rows = sourceCaptions(s.project.clips, usable);
  const retry = audio.filter(
    (id) =>
      !["queued", "running"].includes(latest.get(id)?.status || "") &&
      (s.asrErrors[id] ||
        ["failed", "cancelled"].includes(latest.get(id)?.status || "")),
  );
  return {
    sources,
    audio,
    latest,
    active,
    busy,
    failures,
    usable,
    rows,
    retry,
  };
}
export function AsrPanel({
  s,
  store,
  listen,
  audition,
  playing,
}: {
  s: EditorState;
  store: EditorStore;
  listen: (start: number, end: number) => void;
  audition: { start: number; end: number } | null;
  playing: boolean;
}) {
  const view = useMemo(() => asrView(s), [s]),
    dialog = useDialog(),
    { audio, latest, active, busy, failures, usable, rows, retry } = view;
  const engineAvailable =
    s.asrModel === "default"
      ? !!s.config?.asr
      : !!s.config?.simplify &&
        !!s.config.asr_models?.find((m) => m.id === s.asrModel)?.available;
  const [page, setPage] = useState(0),
    [expanded, setExpanded] = useState(false),
    [search, setSearch] = useState("");
  const filtered = rows.filter((r) =>
    r.text.toLocaleLowerCase().includes(search.toLocaleLowerCase()),
  );
  const pageSize = expanded ? 10 : 3,
    pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const current = Math.min(page, pages - 1);
  const applied =
    s.asrApplied ||
    (!!rows.length &&
      rows.length === s.project.subtitles.length &&
      rows.every((r, i) => {
        const other = s.project.subtitles[i];
        return (
          r.text === other.text &&
          Math.abs(r.start - other.start) < 0.001 &&
          Math.abs(r.end - other.end) < 0.001
        );
      }));
  useEffect(() => setPage(0), [search, expanded, s.project.clips, rows.length]);
  let title = "准备生成字幕",
    message = "",
    tone = "info";
  if (store.readonly) {
    title = "当前草稿只读";
    message = "此历史草稿包含高级效果，请新建项目生成字幕。";
  } else if (!s.project.clips.length)
    message = "先将视频或音频加入时间轴，再生成字幕。";
  else if (!audio.length) {
    title = "当前素材无法自动识别";
    message = "当前片段没有音轨，无法自动识别；可导入 SRT 或手动添加字幕。";
    tone = "warning";
  } else if (busy) {
    const sources = s.asrSources.length ? s.asrSources : [...latest.keys()],
      done = sources.filter((id) => latest.get(id)?.status === "done").length,
      running = active.find((j) => j.status === "running");
    title = running ? "正在生成字幕" : "字幕任务排队中";
    message = `已完成 ${done}/${sources.length} 份素材。${running?.stage || "等待前面的任务完成"}。可继续剪辑，无需重复提交。`;
  } else if (failures.length) {
    title = rows.length ? "部分素材识别成功" : "字幕尚未生成完成";
    message = rows.length
      ? `可应用已成功的 ${rows.length} 条字幕，或先重试未成功的素材。已有校对内容不会自动替换。`
      : "请根据下方原因处理，再重试未成功的素材；也可导入 SRT 或手动添加。";
    tone = "error";
  } else if (applied) {
    title = "字幕已应用";
    message = `当前成片有 ${s.project.subtitles.length} 条字幕。请在下方逐句试听，校对人名、术语与时间；修改会自动保存，确认后可导出成片。`;
    tone = "success";
  } else if (rows.length) {
    title = "识别成功，可以应用字幕";
    message = `当前剪辑范围内有 ${rows.length} 条字幕。点击“应用识别结果”，再逐句校对。不会自动覆盖现有字幕。`;
    tone = "success";
  } else if ([...latest.values()].some((j) => j.status === "done")) {
    title = "识别已完成，当前范围无字幕";
    message =
      "识别结果与当前裁剪范围没有重叠，请调整入点 / 出点至有人声的区间，或手动添加字幕。";
    tone = "warning";
  } else if (!engineAvailable) {
    title = s.config?.asr_unavailable?.reason || "语音识别暂不可用";
    message =
      s.config?.asr_unavailable?.action ||
      "请联系管理员检查本地模型与依赖，或先导入 SRT。";
    tone = "warning";
  } else
    message = s.project.subtitles.length
      ? "已有字幕可继续校对；重新识别不会自动覆盖人工修改，应用结果前会再次确认。"
      : "请确认原声包含清晰人声，再点击“生成字幕”；也可直接剪辑和导出。";
  if (s.asrConnection) {
    message += " " + s.asrConnection;
    tone = "warning";
  }
  const progressSources = s.asrSources.length
      ? s.asrSources
      : [...latest.keys()],
    progress = progressSources.length
      ? Math.round(
          progressSources.reduce(
            (sum, id) =>
              sum +
              (latest.get(id)?.status === "done"
                ? 100
                : latest.get(id)?.progress || 0),
            0,
          ) / progressSources.length,
        )
      : 0;
  const apply = () =>
    store.safely(async () => {
      if (store.readonly || busy) return;
      if (
        s.project.subtitles.length ||
        s.project.caption_memory?.length ||
        failures.length
      ) {
        if (
          !(await dialog.confirm(
            "应用 AI 字幕",
            (failures.length
              ? "本次仅应用已成功素材的结果，其他区间可能没有字幕。"
              : "") +
              "将按当前剪辑替换成片字幕，已有人工校对内容可通过撤销恢复。",
          ))
        )
          return;
      }
      store.edit(
        (p) => {
          p.subtitles = rows;
        },
        { captionSources: usable as Asset[] },
      );
      store.patch({ asrApplied: true, asrIds: [] });
      store.notify(
        `字幕已应用，共 ${rows.length} 条。请逐句试听和校对，再导出成片。`,
      );
    });
  return (
    <>
      <span className="eyebrow">AI 字幕助手</span>
      <h2>把讲解变成字幕</h2>
      <p>识别原声并生成可编辑字幕，人名和术语请人工校对。</p>
      <details className="asr-help">
        <summary>第一次使用？查看操作步骤</summary>
        <ol>
          <li>导入含清晰人声的视频或音频，点击素材上的 ＋ 加入时间轴。</li>
          <li>
            点击“生成字幕”，等待后台识别；期间可继续剪辑，在任务页查看进度或取消。
          </li>
          <li>
            识别成功后点击“应用识别结果”，再逐句试听、校对文字与时间，最后导出。
          </li>
        </ol>
        <p>
          同一源素材只提交一次，识别整个源文件，再按当前裁剪范围映射字幕。静音、音量设置不影响原声识别。
        </p>
        <p>
          示例素材主要是画面和提示音，不适合验证人声识别。建议使用清晰讲解的真实视频。
        </p>
      </details>
      <div className="asr-options">
        <label>
          原声语言
          <select
            id="asr-language"
            value={s.asrLanguage}
            disabled={busy || store.readonly}
            onChange={(e) =>
              store.patch({
                asrLanguage: e.target.value as EditorState["asrLanguage"],
              })
            }
          >
            <option value="zh">简体中文</option>
            <option value="auto">自动识别</option>
          </select>
        </label>
      </div>
      <button
        id="apply-asr"
        className={!applied ? "primary" : undefined}
        hidden={busy || !rows.length || store.readonly}
        onClick={() => void apply()}
      >
        {applied
          ? "重新应用识别结果"
          : failures.length
            ? "应用已成功的结果"
            : "应用识别结果"}
      </button>
      <button
        id="asr"
        className={!rows.length && !applied ? "primary" : undefined}
        aria-describedby="asr-state"
        disabled={store.readonly || !engineAvailable || !audio.length || busy}
        onClick={() =>
          void store.safely(async () => {
            if (
              (rows.length || latest.size) &&
              !(await dialog.confirm(
                "重新识别全部",
                "将重新处理所有源素材，耗时取决于视频长度和模型。现有成片字幕不会自动覆盖，新结果需要预览后再应用。",
              ))
            )
              return;
            await store.startAsr(audio);
          })
        }
      >
        {busy
          ? "正在识别…"
          : rows.length || latest.size
            ? "✦ 重新识别全部"
            : "✦ 生成字幕"}
      </button>
      <div className="asr-status" id="asr-status" data-tone={tone}>
        <strong id="asr-status-title">{title}</strong>
        <p id="asr-state" className="hint" role="status" aria-live="polite">
          {message}
        </p>
        <progress
          id="asr-progress"
          hidden={!busy}
          value={progress}
          max={100}
          aria-label="字幕识别进度"
        />
        <div id="asr-failures">
          {failures.map(([id, failure, job], index) => (
            <div className="asr-failure" key={id + index}>
              <strong>
                {s.assets.find((a) => a.id === id)?.name || "素材不可用"}
              </strong>
              <p>原因：{failure.reason}</p>
              <p>处理建议：{failure.action}</p>
              {job && <small>任务编号：{job}</small>}
            </div>
          ))}
        </div>
        <div className="caption-actions">
          <button
            id="asr-retry"
            hidden={!retry.length || store.readonly}
            disabled={busy || !engineAvailable}
            onClick={() => void store.safely(() => store.startAsr(retry))}
          >
            重试未成功的素材
          </button>
          <a
            id="asr-tasks"
            className="text-button"
            href="/tasks"
            target="_blank"
            rel="noopener"
            hidden={!latest.size && !s.asrIds.length}
          >
            {busy ? "查看任务 / 取消任务" : "查看任务详情"}{" "}
            <Icon name="external" />
          </a>
        </div>
      </div>
      {!busy && rows.length > 0 && (
        <section className="asr-preview" aria-label="识别结果预览">
          <div className="asr-preview-heading">
            <strong>识别结果预览</strong>
            <span>{rows.length} 条</span>
          </div>
          <p className="hint">
            按当前裁剪范围展示，应用前不会改动现有字幕。试听遵循当前音量和静音设置，画面字幕仍是当前成片内容。
          </p>
          {[...latest.values()].some((j) => j.result?.model) && (
            <p className="hint">
              结果模型：
              {[
                ...new Set(
                  [...latest.values()]
                    .map((j) => j.result?.model)
                    .filter(Boolean),
                ),
              ].join("、")}
            </p>
          )}
          {expanded && (
            <input
              id="asr-preview-search"
              aria-label="搜索识别结果"
              placeholder="搜索识别结果"
              maxLength={100}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          )}
          <ol className="asr-preview-list" start={current * pageSize + 1}>
            {filtered
              .slice(current * pageSize, (current + 1) * pageSize)
              .map((r, i) => {
                const listening =
                  playing &&
                  audition?.start === r.start &&
                  audition?.end === r.end;
                return (
                  <li key={`${r.start}-${i}`}>
                    <div className="asr-preview-time">
                      <span>
                        {fmt(r.start)} – {fmt(r.end)}
                      </span>
                      <button
                        className="caption-listen"
                        aria-pressed={listening}
                        onClick={() => listen(r.start, r.end)}
                      >
                        <Icon name={listening ? "pause" : "play"} />
                        {listening ? "停止试听" : "试听本句"}
                      </button>
                    </div>
                    <p>{r.text}</p>
                  </li>
                );
              })}
          </ol>
          {!filtered.length && <p className="hint">没有匹配的识别结果</p>}
          {expanded && (
            <div className="caption-nav">
              <button disabled={!current} onClick={() => setPage(current - 1)}>
                上一页
              </button>
              <span>
                {current + 1} / {pages}
              </span>
              <button
                disabled={current >= pages - 1}
                onClick={() => setPage(current + 1)}
              >
                下一页
              </button>
            </div>
          )}
          <div className="caption-actions">
            <button
              id="asr-preview-expand"
              onClick={() => {
                setExpanded(!expanded);
                setSearch("");
              }}
            >
              {expanded ? "收起预览" : `查看全部 ${rows.length} 条`}
            </button>
            <button
              id="asr-download-result"
              onClick={() => {
                const url = URL.createObjectURL(
                    new Blob([srt(rows)], { type: "text/plain;charset=utf-8" }),
                  ),
                  a = document.createElement("a");
                a.href = url;
                a.download = s.project.name + "-识别结果.srt";
                a.click();
                setTimeout(() => URL.revokeObjectURL(url), 1000);
              }}
            >
              导出识别结果 SRT
            </button>
          </div>
        </section>
      )}
      <p className="hint">
        已烧录在画面里的文字无法直接改掉，新增字幕会叠加。建议使用无字幕原片，再识别原声或导入
        SRT。
      </p>
    </>
  );
}
