import { Icon } from "../components/Icon";
import {
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";
import {
  clone,
  duration,
  fmt,
  retimeCaptionProject,
  total,
  trimBounds,
} from "../../../static/core.js";
import { bindPlayhead } from "../../../static/playhead.js";
import type { Clip, Project } from "../types";
import type { EditorState, EditorStore } from "./store";
import { AudioLane, audioRoles } from "./AudioTracks";
interface Props {
  s: EditorState;
  store: EditorStore;
  time: number;
  playing: boolean;
  seekRevision: number;
  seek: (time: number) => void;
  pause: () => void;
  onCaption: (id: string) => void;
  onAudio: (id: string) => void;
  selectedAudio: string | null;
  previewDraft: (p: Project | null) => void;
  locked: boolean;
}
export function Timeline(props: Props) {
  const { s, store, time, seek, pause, onCaption, previewDraft, locked } =
      props,
    [zoom, setZoom] = useState(25),
    [following, setFollowing] = useState(true),
    [draft, setDraft] = useState<Project | null>(null),
    [feedback, setFeedback] = useState<{
      text: string;
      x: number;
      y: number;
    } | null>(null);
  const latest = useRef({ ...props, zoom });
  latest.current = { ...props, zoom };
  const head = useRef<HTMLDivElement>(null),
    ruler = useRef<HTMLDivElement>(null),
    scroller = useRef<HTMLDivElement>(null),
    scrub = useRef<ReturnType<typeof bindPlayhead> | null>(null),
    trim = useRef<{ cancel: () => void } | null>(null);
  const followHead = () => {
    const box = scroller.current;
    if (!box || trim.current || scrub.current?.isDragging()) return;
    const x = 90 + latest.current.time * latest.current.zoom;
    const left = box.scrollLeft + 110,
      right = box.scrollLeft + box.clientWidth - 48;
    if (x < left || x > right)
      box.scrollLeft = Math.max(0, x - Math.max(110, box.clientWidth * 0.3));
  };
  useEffect(() => {
    const box = scroller.current;
    if (!box || !props.selectedAudio) return;
    const lane = [...box.querySelectorAll<HTMLElement>("[data-audio-id]")].find(
      (item) => item.dataset.audioId === props.selectedAudio,
    );
    if (!lane) return;
    const row = lane.getBoundingClientRect(), viewport = box.getBoundingClientRect();
    if (row.bottom > viewport.bottom) box.scrollTop += row.bottom - viewport.bottom + 8;
    else if (row.top < viewport.top) box.scrollTop -= viewport.top - row.top + 8;
  }, [props.selectedAudio, s.project.audio_tracks?.length]);
  useEffect(() => {
    setFollowing(true);
    followHead();
  }, [props.seekRevision, zoom, s.id]);
  useEffect(() => {
    if (props.playing) setFollowing(true);
  }, [props.playing]);
  useEffect(() => {
    if (following) followHead();
  }, [time, following, zoom, s.project.clips]);
  useEffect(() => {
    const box = scroller.current;
    if (!box) return;
    const observer = new ResizeObserver(() => {
      if (following) followHead();
    });
    observer.observe(box);
    return () => observer.disconnect();
  }, [following]);
  useEffect(() => {
    scrub.current = bindPlayhead({
      head: head.current!,
      ruler: ruler.current!,
      scroller: scroller.current!,
      getDuration: () => total(latest.current.s.project),
      getZoom: () => latest.current.zoom,
      getTime: () => latest.current.time,
      pause: () => latest.current.pause(),
      seek: (t) => latest.current.seek(t),
      canStart: () => !trim.current,
    });
    return () => {
      scrub.current?.destroy();
      trim.current?.cancel();
    };
  }, []);
  const p = draft || s.project,
    length = total(p),
    width = Math.max(480, length * zoom),
    interval = length > 600 ? 60 : zoom < 20 ? 10 : 5,
    marks = Array.from(
      { length: Math.floor(width / zoom / interval) + 1 },
      (_, i) => i * interval,
    ),
    selected = p.clips.find((c) => c.id === s.selected),
    index = p.clips.findIndex((c) => c.id === s.selected),
    disabled = store.readonly || locked;
  const action = (fn: () => void) => () => void store.safely(fn);
  function begin(
    event: ReactPointerEvent<HTMLButtonElement>,
    clip: Clip,
    edge: "start" | "end",
  ) {
    if (
      event.button !== 0 ||
      disabled ||
      trim.current ||
      scrub.current?.isDragging()
    )
      return;
    event.preventDefault();
    event.stopPropagation();
    pause();
    store.patch({ selected: clip.id });
    const before = clone(s.project),
      pointer = event.pointerId,
      startX = event.clientX,
      scroll = scroller.current!.scrollLeft,
      originalTime = time,
      a = s.assets.find((a) => a.id === clip.asset);
    if (!a) return;
    let current = clone(before);
    store.setInteractionLocked(true);
    document.body.classList.add("is-trimming");
    const cleanup = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", finish);
      window.removeEventListener("pointercancel", cancel);
      window.removeEventListener("blur", cancel);
      document.removeEventListener("keydown", key, true);
      trim.current = null;
      store.setInteractionLocked(false);
      document.body.classList.remove("is-trimming");
      setFeedback(null);
      setDraft(null);
      previewDraft(null);
    };
    const cancel = () => {
      cleanup();
      seek(originalTime);
    };
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        cancel();
      }
    };
    const move = (e: PointerEvent) => {
      if (e.pointerId !== pointer) return;
      const box = scroller.current!,
        rect = box.getBoundingClientRect();
      if (e.clientX > rect.right - 30) box.scrollLeft += 14;
      else if (e.clientX < rect.left + 105) box.scrollLeft -= 14;
      current = clone(before);
      const c = current.clips.find((c) => c.id === clip.id)!;
      Object.assign(
        c,
        trimBounds(
          clip,
          a,
          edge,
          (e.clientX - startX + box.scrollLeft - scroll) / zoom,
        ),
      );
      const remaining = 18000 - (total(before) - duration(clip));
      if (duration(c) > remaining) {
        if (edge === "end") c.end = c.start + remaining * c.speed;
        else c.start = c.end - remaining * c.speed;
      }
      retimeCaptionProject(before, current, s.assets);
      setDraft(current);
      previewDraft(current);
      seek(
        store.offset(c.id) +
          (edge === "end" ? Math.max(0, duration(c) - 0.04) : 0),
      );
      setFeedback({
        text: `${edge === "start" ? "入点" : "出点"} ${c[edge].toFixed(2)}s · 时长 ${duration(c).toFixed(2)}s`,
        x: Math.max(12, Math.min(innerWidth - 300, e.clientX + 12)),
        y: Math.max(12, e.clientY - 48),
      });
    };
    const finish = (e: PointerEvent) => {
      if (e.pointerId !== pointer) return;
      const c = current.clips.find((c) => c.id === clip.id)!;
      cleanup();
      void store.safely(() => {
        store.changeBounds(c.start, c.end);
        seek(
          store.offset(c.id) +
            (edge === "end" ? Math.max(0, duration(c) - 0.04) : 0),
        );
      });
    };
    trim.current = { cancel };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", finish);
    window.addEventListener("pointercancel", cancel);
    window.addEventListener("blur", cancel);
    document.addEventListener("keydown", key, true);
    setDraft(current);
    previewDraft(current);
    move(event.nativeEvent);
  }
  const trimAt = (edge: "start" | "end") => {
    if (!selected) return;
    const point =
      selected.start + (time - store.offset(selected.id)) * selected.speed;
    if (point <= selected.start || point >= selected.end)
      throw Error("请先把播放位置移到所选片段内");
    store.changeBounds(
      edge === "start" ? point : selected.start,
      edge === "end" ? point : selected.end,
    );
    seek(store.offset(selected.id));
  };
  const stamp =
    fmt(Math.floor(Math.round(time * 100) / 100)) +
    "." +
    String(Math.round(time * 100) % 100).padStart(2, "0");
  return (
    <section className="panel timeline-panel">
      <div className="timeline-toolbar">
        <div className="button-group">
          <button
            id="undo"
            disabled={disabled || !s.undoCount}
            onClick={action(store.undo)}
          >
            <Icon name="undo" /> 撤销
          </button>
          <button
            id="redo"
            aria-label="重做"
            title="重做"
            disabled={disabled || !s.redoCount}
            onClick={action(store.redo)}
          >
            <Icon name="redo" />
          </button>
          <span className="divider" />
          <button
            id="split"
            disabled={disabled || !selected}
            onClick={action(() => store.split(time))}
          >
            分割
          </button>
          <button
            id="trim-before"
            disabled={disabled || !selected}
            onClick={action(() => trimAt("start"))}
          >
            裁掉前段
          </button>
          <button
            id="trim-after"
            disabled={disabled || !selected}
            onClick={action(() => trimAt("end"))}
          >
            裁掉后段
          </button>
          <button
            id="move-left"
            disabled={disabled || index <= 0}
            onClick={action(() => {
              store.move(-1);
              if (s.selected) seek(store.offset(s.selected));
            })}
          >
            <Icon name="left" /> 前移
          </button>
          <button
            id="move-right"
            disabled={disabled || index < 0 || index === p.clips.length - 1}
            onClick={action(() => {
              store.move(1);
              if (s.selected) seek(store.offset(s.selected));
            })}
          >
            后移 <Icon name="right" />
          </button>
          <button
            id="duplicate"
            disabled={disabled || !selected}
            onClick={action(() => {
              store.duplicate();
              seek(store.offset(store.snapshot().selected!));
            })}
          >
            复制
          </button>
          <button
            id="remove-clip"
            className="danger-text"
            disabled={disabled || !selected}
            onClick={action(store.remove)}
          >
            删除
          </button>
        </div>
        <span id="timeline-summary" className="hint">
          {p.clips.length} 个片段 · {length.toFixed(1)} 秒
        </span>
        <label className="zoom-label">
          缩放
          <input
            id="timeline-zoom"
            type="range"
            min={10}
            max={80}
            step={5}
            value={zoom}
            disabled={locked}
            aria-label="时间轴缩放"
            onChange={(e) => setZoom(Number(e.target.value))}
          />
        </label>
        <button
          id="timeline-follow"
          aria-pressed={following}
          title={
            following
              ? "手动滚动会暂停跟随，定位或重新播放后恢复"
              : "回到播放头并恢复自动跟随"
          }
          onClick={() => {
            setFollowing(!following);
            if (!following) followHead();
          }}
        >
          {following ? "跟随播放头" : "回到播放头"}
        </button>
      </div>
      <div
        className="timeline-scroll"
        id="timeline-scroll"
        ref={scroller}
        onWheel={() => setFollowing(false)}
        onTouchMove={() => setFollowing(false)}
        onPointerDown={(event) => {
          const box = event.currentTarget,
            rect = box.getBoundingClientRect();
          if (
            event.clientY >= rect.top + box.clientHeight ||
            event.target === box
          )
            setFollowing(false);
        }}
      >
        <div
          className="timeline-content"
          id="timeline-content"
          style={{ width: width + 110 }}
        >
          <div id="ruler" className="ruler" ref={ruler}>
            {marks.map((t) => (
              <span key={t} style={{ left: t * zoom }}>
                {fmt(t)}
              </span>
            ))}
          </div>
          <div className="track-row">
            <span className="track-label">主素材</span>
            <div id="main-track" className="main-track">
              {p.clips.map((c, i) => {
                const a = s.assets.find((a) => a.id === c.asset);
                return (
                  <div
                    key={c.id}
                    className={`clip ${a?.media_kind || ""} ${c.id === s.selected ? "selected" : ""}`}
                    data-clip={c.id}
                    style={{ width: duration(c) * zoom }}
                    title={`${i + 1}. ${a?.name || "素材缺失"} · ${duration(c).toFixed(2)} 秒`}
                  >
                    {(["start", "end"] as const).map((edge) => (
                      <button
                        key={edge}
                        className={"trim-handle " + edge}
                        data-edge={edge}
                        disabled={store.readonly}
                        aria-label={`裁剪第 ${i + 1} 个片段${edge === "start" ? "开头" : "结尾"}`}
                        title="拖动裁剪；方向键逐帧调整"
                        onPointerDown={(e) => begin(e, c, edge)}
                        onKeyDown={(e) => {
                          if (
                            !["ArrowLeft", "ArrowRight"].includes(e.key) ||
                            !a
                          )
                            return;
                          e.preventDefault();
                          e.stopPropagation();
                          void store.safely(() => {
                            store.patch({ selected: c.id });
                            const b = trimBounds(
                              c,
                              a,
                              edge,
                              (e.key === "ArrowLeft" ? -0.04 : 0.04) *
                                (e.shiftKey ? 10 : 1),
                            );
                            store.changeBounds(b.start, b.end);
                          });
                        }}
                      />
                    ))}
                    <button
                      className="clip-select"
                      aria-label={"选择片段 " + a?.name}
                      onClick={() => {
                        if (locked) return;
                        store.patch({ selected: c.id });
                        seek(store.offset(c.id));
                      }}
                    >
                      <strong>
                        {i + 1}. {a?.name || "素材缺失或已到期"}
                      </strong>
                      <small>{duration(c).toFixed(1)}s</small>
                    </button>
                  </div>
                );
              })}
              {!p.clips.length && (
                <span className="track-placeholder">
                  从左侧素材点击 ＋，加入时间轴
                </span>
              )}
            </div>
          </div>
          <div className="track-row">
            <span className="track-label">字幕</span>
            <div id="subtitle-track" className="subtitle-track">
              {p.subtitles.map((r, i) => (
                <button
                  key={r.id || i}
                  className="subtitle-chip"
                  data-caption-index={i}
                  style={{
                    left: r.start * zoom,
                    width: Math.max(2, (r.end - r.start) * zoom),
                  }}
                  title={r.text}
                  onClick={() => onCaption(r.id!)}
                >
                  {r.text}
                </button>
              ))}
              {!p.subtitles.length && (
                <span className="track-placeholder">
                  生成或导入字幕后显示在这里
                </span>
              )}
            </div>
          </div>
          {(p.audio_tracks || []).map((track, i) => (
            <div className="track-row audio-lane" key={track.id} data-audio-id={track.id}>
              <span className="track-label">
                {audioRoles[track.role]} {i + 1}
              </span>
              <div className="audio-lane-body">
                <AudioLane
                  track={track}
                  zoom={zoom}
                  length={length}
                  disabled={store.readonly || locked}
                  label={
                    s.assets.find((a) => a.id === track.asset)?.name ||
                    "音频素材"
                  }
                  select={() => {
                    pause();
                    props.onAudio(track.id);
                  }}
                  commit={(start) =>
                    void store.safely(() =>
                      store.edit((p) => {
                        p.audio_tracks.find((t) => t.id === track.id)!.start =
                          start;
                      }),
                    )
                  }
                />
              </div>
            </div>
          ))}
          <div
            id="playhead"
            className="playhead"
            ref={head}
            role="slider"
            tabIndex={0}
            style={{ left: 90 + time * zoom }}
            aria-label="播放头，左右拖动预览指定时间"
            aria-orientation="horizontal"
            aria-valuemin={0}
            aria-valuemax={length}
            aria-valuenow={Number(time.toFixed(2))}
            aria-valuetext={stamp}
          >
            <span className="playhead-grip" />
            <output id="playhead-time" className="playhead-time">
              {stamp}
            </output>
          </div>
        </div>
      </div>
      <div className="timeline-footer">
        <div className="timeline-hints" aria-label="时间轴操作提示">
          <span>拖动红色播放头预览</span>
          <span>拖动片段两端裁剪</span>
          <span>空格播放</span>
        </div>
        <span className="timeline-save-hint">草稿自动保存</span>
      </div>
      {feedback && (
        <div
          id="trim-feedback"
          role="status"
          style={{ left: feedback.x, top: feedback.y }}
        >
          {feedback.text}
        </div>
      )}
    </section>
  );
}
