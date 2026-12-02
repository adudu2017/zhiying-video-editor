import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { clone, fmt, total } from "../../../static/core.js";
import { LivePreview } from "../../../static/preview.js";
import type { Asset, Project } from "../types";
import {
  AsyncButton,
  Brand,
  NameInput,
  Toast,
  useDialog,
} from "../components/common";
import { EditorStore } from "./store";
import { AssetPanel } from "./AssetPanel";
import { CaptionPanel } from "./CaptionPanel";
import { asrView } from "./AsrPanel";
import { Inspector } from "./Inspector";
import { Timeline } from "./Timeline";
import { AudioTracks } from "./AudioTracks";
import { Icon } from "../components/Icon";
import { usePreviewLayout } from "./usePreviewLayout";
import { mediaUrl } from "../api";

function ExportForm({
  project,
  store,
}: {
  project: Project;
  store: EditorStore;
}) {
  const [kind, setKind] = useState("export"),
    dialog = useDialog(),
    audio = kind === "audio_export";
  return (
    <>
      <div className="export-summary" id="export-summary">
        <b>{project.name}</b>
        {project.clips.length} 个片段 · {total(project).toFixed(1)} 秒<br />
        {audio
          ? "MP3 · 192 kbps · 仅声音"
          : `${project.aspect} · ${project.resolution}p · MP4`}
        <br />
        {audio
          ? "画面与字幕不包含在 MP3 中，可单独导出 SRT"
          : project.burn_subtitles && project.subtitles.length
            ? "包含画面字幕"
            : "无字幕画面导出"}
      </div>
      <p className="hint">
        导出后可下载视频，或继续发布到中台。限期素材的成片继承原到期时间。
      </p>
      <label>
        成品格式
        <select
          id="export-format"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
        >
          <option value="export">MP4 视频（音频片段显示统一封面）</option>
          <option value="audio_export">
            MP3 音频（仅声音，不包含画面与字幕）
          </option>
        </select>
      </label>
      <div className="dialog-actions">
        <AsyncButton
          id="confirm-export"
          className="primary"
          action={async () => {
            if (
              audio &&
              !project.audio_tracks?.some((t) => !t.mute && t.volume > 0) &&
              !project.clips.some(
                (c) =>
                  store.snapshot().assets.find((a) => a.id === c.asset)?.audio,
              )
            )
              throw Error("时间轴没有可导出的声音");
            await store.submit({ kind, project }, project.name);
            void store.poll();
            dialog.open(
              "导出任务已提交",
              <>
                <p className="hint">
                  导出将在后台继续处理，可在任务中心查看进度，完成后在成品库播放、编辑或发布。
                </p>
                <div className="dialog-actions">
                  <a className="button" href="/library">
                    成品库
                  </a>
                  <a className="button primary" href="/tasks">
                    查看任务
                  </a>
                </div>
              </>,
            );
          }}
        >
          开始导出
        </AsyncButton>
      </div>
    </>
  );
}
export function Workbench() {
  const [store] = useState(() => new EditorStore()),
    s = useSyncExternalStore(store.subscribe, store.snapshot),
    dialog = useDialog();
  const layout = usePreviewLayout(s.project.aspect);
  const [audioSelection, setAudioSelection] = useState<string | null>(null);
  const [posterDismissed, setPosterDismissed] = useState(false);
  useEffect(() => setPosterDismissed(false), [s.id]);
  const [tab, setTab] = useState<"assets" | "captions" | "audio">("assets"),
    [time, setTime] = useState(0),
    [playing, setPlaying] = useState(false),
    [audition, setAudition] = useState<{ start: number; end: number } | null>(
      null,
    ),
    [seekRevision, setSeekRevision] = useState(0),
    [source, setSource] = useState<Asset | null>(null),
    [trimDraft, setTrimDraft] = useState<Project | null>(null),
    [caption, setCaption] = useState<string | null>(null),
    [focusTick, setFocusTick] = useState(0);
  const canvas = useRef<HTMLCanvasElement>(null),
    engine = useRef<LivePreview | null>(null),
    player = useRef<HTMLVideoElement>(null),
    upload = useRef<HTMLInputElement>(null),
    stopAt = useRef<number | null>(null),
    stateRef = useRef({ project: s.project, assets: s.assets });
  stateRef.current = { project: trimDraft || s.project, assets: s.assets };
  useEffect(() => store.start(), [store]);
  useEffect(() => {
    const preview = new LivePreview(
      canvas.current!,
      () => stateRef.current,
      (t) => {
        if (stopAt.current !== null && t >= stopAt.current) {
          preview.pause();
          stopAt.current = null;
        }
        setTime((old) => (Math.abs(old - t) >= 0.019 ? t : old));
      },
      () => store.notify("素材无法在浏览器预览，请检查格式或导出后复核。"),
      {
        onPlaying: (value: boolean) => {
          setPlaying(value);
          if (!value) {
            setAudition(null);
            stopAt.current = null;
          }
        },
      },
    );
    engine.current = preview;
    return () => {
      preview.dispose();
      engine.current = null;
    };
  }, [store]);
  useEffect(() => {
    engine.current?.refresh();
  }, [s.project, s.assets, trimDraft]);
  useEffect(() => {
    if (source) {
      engine.current?.disable();
    } else {
      player.current?.pause();
      engine.current?.enable();
    }
  }, [source]);
  useEffect(() => {
    if (source && !s.assets.some((a) => a.id === source.id)) setSource(null);
  }, [source, s.assets]);
  const seek = useCallback((t: number) => {
    setPosterDismissed(true);
    stopAt.current = null;
    setAudition(null);
    setSeekRevision((value) => value + 1);
    setSource(null);
    engine.current?.enable();
    engine.current?.seek(t);
  }, []);
  const pause = useCallback(() => engine.current?.pause(), []);
  const previewDraft = useCallback(
    (project: Project | null) => {
      stateRef.current = {
        project: project || store.snapshot().project,
        assets: store.snapshot().assets,
      };
      setTrimDraft(project);
    },
    [store],
  );
  const toggle = () => {
    setPosterDismissed(true);
    stopAt.current = null;
    setAudition(null);
    setSource(null);
    engine.current?.toggle();
  };
  const listen = (start: number, end: number) => {
    if (playing && audition?.start === start && audition.end === end) {
      pause();
      return;
    }
    pause();
    seek(start);
    stopAt.current = end;
    setAudition({ start, end });
    engine.current?.toggle();
  };
  const selectCaption = (id: string, focus = false) => {
    setCaption(id);
    if (focus) {
      setTab("captions");
      setFocusTick((t) => t + 1);
      const row = store.snapshot().project.subtitles.find((r) => r.id === id);
      if (row) {
        pause();
        seek(row.start);
      }
    }
  };
  useEffect(() => {
    const unload = (e: BeforeUnloadEvent) => {
      if (store.snapshot().dirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", unload);
    return () => window.removeEventListener("beforeunload", unload);
  }, [store]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (
        e.isComposing ||
        trimDraft ||
        document.body.classList.contains("is-scrubbing") ||
        (e.target as HTMLElement).closest("input,textarea,select") ||
        document.querySelector("dialog[open]")
      )
        return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        void store.safely(e.shiftKey ? store.redo : store.undo);
      } else if (e.code === "Space") {
        e.preventDefault();
        if (s.project.clips.length) toggle();
      } else if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
        e.preventDefault();
        pause();
        seek(time + (e.key === "ArrowLeft" ? -0.04 : 0.04));
      }
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  });
  const added = () => {
    const id = store.snapshot().selected;
    if (id) {
      const at = store.offset(id);
      seek(at);
      if (at === 0) setPosterDismissed(false);
    }
  };
  const firstAsset = s.assets.find((a) => a.id === s.project.clips[0]?.asset);
  const initialPoster =
    !!firstAsset?.video &&
    !source &&
    !posterDismissed &&
    !playing &&
    time === 0 &&
    !trimDraft;
  const posterUrl =
    s.id && !s.dirty
      ? mediaUrl(
          `/api/projects/${s.id}/cover?cover_rev=3&revision=${s.revision}`,
        )
      : firstAsset
        ? mediaUrl(`/api/assets/${firstAsset.id}/cover?cover_rev=3`)
        : undefined;
  const guidance = asrView(s),
    length = total(trimDraft || s.project),
    centis = Math.round(time * 100),
    stamp =
      fmt(Math.floor(centis / 100)) +
      "." +
      String(centis % 100).padStart(2, "0");
  const navigate = (path: string) =>
    void store.safely(() => store.navigate(path));
  return (
    <>
      <header className="topbar">
        <Brand />
        <div className="project-heading">
          <NameInput
            id="project-name"
            title="最多 100 个字符"
            aria-label="项目名称"
            disabled={store.readonly || s.loading}
            value={s.project.name}
            onCommit={(name) =>
              void store.safely(() => {
                if (!name || name.length > 100)
                  throw Error("项目名称需填写 1～100 个字符");
                store.edit((p) => {
                  p.name = name;
                });
              })
            }
          />
          <button
            id="save-state"
            className={
              "save-state " + (s.saveStatus.includes("失败") ? "failed" : "")
            }
            onClick={() => void store.safely(store.save)}
          >
            {s.saveStatus}
          </button>
        </div>
        <nav>
          <button
            id="new-project"
            disabled={!!trimDraft}
            onClick={() =>
              void store.safely(async () => {
                await store.newProject();
                setCaption(null);
                pause();
                seek(0);
              })
            }
          >
            新建
          </button>
          <button id="open-project" onClick={() => navigate("/drafts")}>
            草稿箱
          </button>
          <button onClick={() => navigate("/library")}>成品库</button>
          <button id="show-jobs" onClick={() => navigate("/tasks")}>
            任务{" "}
            <span id="job-count">
              {
                s.jobs.filter((j) => ["queued", "running"].includes(j.status))
                  .length
              }
            </span>
          </button>
          <button
            id="export"
            className="primary"
            disabled={store.readonly || !s.project.clips.length || !!trimDraft}
            onClick={() =>
              void store.safely(async () => {
                await store.flush();
                if (
                  s.project.clips.some(
                    (c) =>
                      !s.assets.some(
                        (a) =>
                          a.id === c.asset &&
                          (!a.expires || a.expires > Date.now() / 1000),
                      ),
                  )
                )
                  throw Error("部分素材已到期或缺失，请移除后导出");
                dialog.open(
                  "导出成片",
                  <ExportForm
                    project={clone(store.snapshot().project)}
                    store={store}
                  />,
                );
              })
            }
          >
            导出 / 发布 <Icon name="external" />
          </button>
        </nav>
      </header>
      <div className="workflow">
        <span>
          <b>1</b> 导入素材
        </span>
        <i>—</i>
        <span>
          <b>2</b> 剪辑与字幕
        </span>
        <i>—</i>
        <span>
          <b>3</b> 导出并发布
        </span>
      </div>
      {s.error && (
        <div className="notice error" role="alert">
          加载失败：{s.error}{" "}
          <button onClick={() => location.reload()}>重新加载</button>
        </div>
      )}
      <div id="legacy-banner" className="notice" hidden={!store.readonly}>
        此草稿包含高级效果，当前以只读方式打开，原始效果和数据均保留。请新建项目进行编辑。
      </div>
      <input
        id="asset-upload"
        ref={upload}
        type="file"
        accept=".mp4,.mov,.mkv,.webm,.m4v,.png,.jpg,.jpeg,.webp,.pptx,.mp3,.wav,.m4a,.aac,.ogg,.flac"
        multiple
        hidden
        onChange={(e) => {
          const files = Array.from(e.target.files || []);
          e.target.value = "";
          void store.safely(() => store.upload(files));
        }}
      />
      <main
        className={"workspace " + (tab === "captions" ? "caption-mode" : "")}
        ref={layout.workspace}
        aria-busy={s.loading}
      >
        <aside className="panel library">
          <div className="tabs" role="tablist" aria-label="编辑面板">
            <button
              role="tab"
              aria-selected={tab === "assets"}
              data-tab="assets"
              onClick={() => setTab("assets")}
            >
              素材库 <span id="asset-count">{s.assets.length}</span>
            </button>
            <button
              role="tab"
              aria-selected={tab === "captions"}
              data-tab="captions"
              onClick={() => setTab("captions")}
            >
              字幕 <span id="caption-count">{s.project.subtitles.length}</span>
            </button>
            <button
              role="tab"
              data-tab="audio"
              aria-selected={tab === "audio"}
              onClick={() => setTab("audio")}
            >
              音轨 <span>{s.project.audio_tracks?.length || 0}</span>
            </button>
          </div>
          {tab === "audio" ? (
            <AudioTracks
              s={s}
              store={store}
              time={time}
              selected={audioSelection}
              select={setAudioSelection}
            />
          ) : tab === "assets" ? (
            <AssetPanel
              s={s}
              store={store}
              upload={() => upload.current?.click()}
              preview={setSource}
              added={added}
            />
          ) : (
            <CaptionPanel
              s={s}
              store={store}
              time={time}
              playing={playing}
              selected={caption}
              focusTick={focusTick}
              onSelect={selectCaption}
              seek={seek}
              listen={listen}
              audition={audition}
            />
          )}
        </aside>
        <section className="panel preview-panel">
          <div className="panel-heading">
            <h2 id="preview-kind">{source ? "素材预览" : "成片预览"}</h2>
            <span id="preview-size">
              {s.project.aspect} · {s.project.resolution}p
            </span>
          </div>
          <div className="stage" ref={layout.stage}>
            <canvas
              id="live-canvas"
              ref={canvas}
              width={960}
              height={540}
              style={{
                width: layout.frame.width,
                height: layout.frame.height,
                left: "50%",
                top: "50%",
                right: "auto",
                bottom: "auto",
                transform: "translate(-50%, -50%)",
              }}
              hidden={!!source}
              aria-label="剪辑实时预览"
            />
            <video
              id="player"
              crossOrigin="anonymous"
              ref={player}
              key={source?.id || "none"}
              controls
              playsInline
              hidden={!source || source.media_kind === "image"}
              src={
                source && source.media_kind !== "image"
                  ? mediaUrl("/api/assets/" + source.id + "/media")
                  : undefined
              }
              poster={
                source?.media_kind === "audio"
                  ? "/static/audio-cover.png"
                  : source?.video
                    ? mediaUrl(`/api/assets/${source.id}/cover?cover_rev=3`)
                    : undefined
              }
            />
            <img
              id="source-image"
              crossOrigin="anonymous"
              alt="素材预览"
              hidden={source?.media_kind !== "image"}
              src={
                source?.media_kind === "image"
                  ? mediaUrl("/api/assets/" + source.id + "/media")
                  : undefined
              }
            />
            {initialPoster && (
              <div className="composition-poster" aria-label="成片封面预览">
                <img
                  key={posterUrl}
                  src={posterUrl}
                  crossOrigin="anonymous"
                  alt="成片封面"
                  onError={(e) => {
                    const fallback = new URL(
                      "/static/draft-cover.svg",
                      location.origin,
                    ).href;
                    if (e.currentTarget.src !== fallback)
                      e.currentTarget.src = fallback;
                  }}
                />
                <span>封面预览 · 播放或定位后显示实际画面</span>
              </div>
            )}
            <div
              id="empty-stage"
              className="empty-stage"
              hidden={!!s.project.clips.length || !!source}
            >
              <div className="empty-icon" aria-hidden="true">
                <Icon name="play" size={24} />
              </div>
              <h1>让培训内容，更快成片</h1>
              <p>
                导入视频或音频，也可加入图片与课件。
                <br />
                简单剪辑，配上字幕，就可以发布。
              </p>
              <button
                id="empty-upload"
                className="primary"
                disabled={s.loading || s.uploading}
                onClick={() => upload.current?.click()}
              >
                <Icon name="plus" /> 导入第一份素材
              </button>
              <small>原始素材不受剪辑操作影响</small>
            </div>
          </div>
          <div className="transport">
            <button
              id="back-timeline"
              hidden={!source}
              onClick={() => setSource(null)}
            >
              返回成片
            </button>
            <button
              id="live-play"
              className="play"
              disabled={!s.project.clips.length}
              onClick={toggle}
            >
              <Icon name={playing ? "pause" : "play"} />
              {playing ? "暂停" : "播放"}
            </button>
            <span id="current-time">{stamp}</span>
            <input
              id="seek"
              type="range"
              min={0}
              max={length}
              step={0.04}
              value={Math.min(time, length)}
              aria-label="播放位置"
              onChange={(e) => {
                pause();
                seek(Number(e.target.value));
              }}
            />
            <span id="total-duration">{fmt(length)}</span>
          </div>
          <div
            id="caption-guidance"
            className="caption-guidance"
            hidden={
              !s.project.clips.length ||
              store.readonly ||
              !!s.project.subtitles.length
            }
          >
            <span id="caption-guidance-text">
              {guidance.busy
                ? "字幕正在识别，您可以继续剪辑。"
                : guidance.failures.length
                  ? "字幕识别未全部完成，点击查看原因与处理建议。"
                  : guidance.rows.length
                    ? "已有识别结果，可应用到当前成片。"
                    : guidance.audio.length
                      ? "尚无可编辑字幕，可直接导出或生成 AI 字幕。"
                      : "当前片段无音轨，可直接导出或手动添加字幕。"}
            </span>
            <button
              id="caption-next"
              className="text-button"
              onClick={() => setTab("captions")}
            >
              {guidance.busy
                ? "查看进度"
                : guidance.failures.length
                  ? "查看原因"
                  : "处理字幕"}
            </button>
          </div>
          <p id="preview-note" className="preview-note">
            {source
              ? source.name + " · 点击 ＋ 加入时间轴"
              : s.project.clips.length
                ? "预览剪辑画面与字幕 · 导出成片可下载或发布至中台"
                : "先加入素材，再在时间轴上选择要编辑的片段。"}
          </p>
        </section>
        <Inspector
          s={trimDraft ? { ...s, project: trimDraft } : s}
          store={store}
          locked={!!trimDraft}
          seek={seek}
        />
        <Timeline
          selectedAudio={tab === "audio" ? audioSelection : null}
          onAudio={(id) => {
            setAudioSelection(id);
            setTab("audio");
          }}
          s={s}
          store={store}
          time={time}
          playing={playing}
          seekRevision={seekRevision}
          seek={seek}
          pause={pause}
          onCaption={(id) => selectCaption(id, true)}
          previewDraft={previewDraft}
          locked={!!trimDraft}
        />
      </main>
      <Toast message={s.notice} />
    </>
  );
}
