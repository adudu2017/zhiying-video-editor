import { Icon } from "../components/Icon";
import { useEffect, useRef, useState } from "react";
import { parseSubtitles, srt, total, uid } from "../../../static/core.js";
import type { Subtitle } from "../types";
import { NumberInput, useDialog } from "../components/common";
import { AsrPanel } from "./AsrPanel";
import { request } from "../api";
import type { EditorState, EditorStore } from "./store";
interface Props {
  s: EditorState;
  store: EditorStore;
  time: number;
  playing: boolean;
  audition: { start: number; end: number } | null;
  selected: string | null;
  focusTick: number;
  onSelect: (id: string, seek?: boolean) => void;
  seek: (time: number) => void;
  listen: (start: number, end: number) => void;
}
function ReplaceForm({
  s,
  store,
  initial,
  done,
}: {
  s: EditorState;
  store: EditorStore;
  initial: string;
  done: () => void;
}) {
  const [find, setFind] = useState(initial),
    [replacement, setReplacement] = useState("");
  const count = find
    ? s.project.subtitles.filter((r) => r.text.includes(find)).length
    : 0;
  return (
    <>
      <p className="hint">
        按原文字匹配（区分大小写），替换当前项目的所有匹配项；不改变时间，可一键撤销。
      </p>
      <label>
        查找
        <input
          id="replace-find"
          maxLength={1000}
          value={find}
          onChange={(e) => setFind(e.target.value)}
        />
      </label>
      <label>
        替换为
        <input
          id="replace-with"
          maxLength={1000}
          value={replacement}
          onChange={(e) => setReplacement(e.target.value)}
        />
      </label>
      <p id="replace-count" className="hint">
        将修改 {count} 条字幕
      </p>
      <button
        id="replace-all"
        className="primary"
        disabled={!count}
        onClick={() =>
          void store.safely(() => {
            store.edit((p) => {
              const rows = p.subtitles.map((r) => ({
                ...r,
                text: r.text.split(find).join(replacement),
              }));
              if (rows.some((r) => !r.text.trim() || r.text.length > 1000))
                throw Error("替换后字幕不能为空或超过 1000 字");
              p.subtitles = rows;
            });
            done();
            store.notify("替换完成，可通过撤销恢复");
          })
        }
      >
        替换全部
      </button>
    </>
  );
}
function CaptionRow({
  row,
  index,
  props,
}: {
  row: Subtitle;
  index: number;
  props: Props;
}) {
  const { s, store, time, selected, onSelect } = props,
    [text, setText] = useState(row.text),
    composing = useRef(false),
    textarea = useRef<HTMLTextAreaElement>(null),
    readonly = store.readonly,
    id = row.id!;
  useEffect(() => setText(row.text), [row.text]);
  const update = (change: Partial<Subtitle>, typing = false) => {
    store.edit(
      (p) => {
        const i = p.subtitles.findIndex((r) => r.id === id),
          r = { ...p.subtitles[i], ...change };
        if (
          !r.text.trim() ||
          r.text.length > 1000 ||
          !Number.isFinite(r.start) ||
          !Number.isFinite(r.end) ||
          r.start < 0 ||
          r.end - r.start < 0.01 ||
          r.end > total(p) + 0.001
        )
          throw Error(
            "字幕文字不能为空且最多 1000 字；时间须在成片范围内，结束晚于开始",
          );
        p.subtitles[i] = r;
        if (!typing) p.subtitles.sort((a, b) => a.start - b.start);
      },
      { typing: typing ? id : undefined },
    );
  };
  const commitText = (value: string) => {
    if (value.trim() && value.length <= 1000)
      void store.safely(() => update({ text: value }, true));
  };
  useEffect(() => {
    if (props.focusTick && selected === id)
      textarea.current?.focus({ preventScroll: true });
  }, [props.focusTick, selected, id]);
  const action = (fn: () => void) => () => void store.safely(fn);
  const listening =
    props.playing &&
    props.audition?.start === row.start &&
    props.audition.end === row.end;
  return (
    <article
      className={
        "caption " +
        (selected === id ? "selected " : "") +
        (time >= row.start && time < row.end ? "playing" : "")
      }
      data-caption-row={index}
      data-caption-id={id}
    >
      <div className="caption-row-heading">
        <button data-caption-seek={index} onClick={() => onSelect(id, true)}>
          {index + 1}. 定位
        </button>
        <span>{(row.end - row.start).toFixed(2)} 秒</span>
        <button
          data-caption-listen={index}
          className="caption-listen"
          aria-pressed={listening}
          aria-label={`第 ${index + 1} 条字幕${listening ? "停止试听" : "试听本句"}`}
          onClick={() => {
            onSelect(id);
            props.listen(row.start, row.end);
          }}
        >
          <Icon name={listening ? "pause" : "play"} />{" "}
          {listening ? "停止试听" : "试听本句"}
        </button>
      </div>
      <div className="caption-times">
        <label>
          开始
          <NumberInput
            data-caption={index}
            data-key="start"
            min={0}
            max={Math.max(0, total(s.project) - 0.01)}
            step={0.01}
            value={row.start}
            disabled={readonly}
            aria-label={`第 ${index + 1} 条字幕开始秒数`}
            onCommit={(value) =>
              void store.safely(() => update({ start: value }))
            }
          />
        </label>
        <label>
          结束
          <NumberInput
            data-caption={index}
            data-key="end"
            min={0.01}
            max={total(s.project)}
            step={0.01}
            value={row.end}
            disabled={readonly}
            aria-label={`第 ${index + 1} 条字幕结束秒数`}
            onCommit={(value) =>
              void store.safely(() =>
                update({ end: Math.min(value, total(s.project)) }),
              )
            }
          />
        </label>
        <button
          data-caption-stamp={index}
          data-bound="start"
          disabled={readonly}
          onClick={action(() => update({ start: time }))}
        >
          设为开始
        </button>
        <button
          data-caption-stamp={index}
          data-bound="end"
          disabled={readonly}
          onClick={action(() => update({ end: time }))}
        >
          设为结束
        </button>
      </div>
      <textarea
        ref={textarea}
        data-caption={index}
        data-key="text"
        maxLength={1000}
        aria-label={`第 ${index + 1} 条字幕文字`}
        aria-invalid={!text.trim() || text.length > 1000 || undefined}
        disabled={readonly}
        value={text}
        onFocus={() => onSelect(id)}
        onCompositionStart={() => {
          composing.current = true;
        }}
        onCompositionEnd={(e) => {
          composing.current = false;
          commitText(e.currentTarget.value);
        }}
        onChange={(e) => {
          setText(e.target.value);
          if (!composing.current) commitText(e.target.value);
        }}
        onBlur={() => {
          store.endTyping();
          if (!text.trim() || text.length > 1000) {
            setText(row.text);
            store.notify("字幕不能为空且最多 1000 字；如需移除，请点击删除。");
          }
        }}
      />
      <div className="caption-row-actions">
        <button
          data-caption-split={index}
          disabled={readonly}
          onClick={action(() => {
            const point = textarea.current?.selectionStart || 0,
              left = row.text.slice(0, point).trim(),
              right = row.text.slice(point).trim();
            if (!left || !right)
              throw Error("请先在字幕文字中间放置输入光标，再点击拆分");
            if (time - row.start < 0.04 || row.end - time < 0.04)
              throw Error("请把红色播放头移到本条字幕内部，作为拆分时间");
            const next = uid();
            store.edit((p) => {
              const i = p.subtitles.findIndex((r) => r.id === id);
              p.subtitles.splice(
                i,
                1,
                { id: uid(), start: row.start, end: time, text: left },
                { id: next, start: time, end: row.end, text: right },
              );
            });
            onSelect(next, true);
          })}
        >
          按光标拆分
        </button>
        <button
          data-caption-merge={index}
          disabled={readonly || index === s.project.subtitles.length - 1}
          onClick={action(() => {
            const next = s.project.subtitles[index + 1];
            if (!next) return;
            const text = row.text + " " + next.text;
            if (text.length > 1000)
              throw Error("合并后超过 1000 字，请先精简字幕");
            store.edit((p) =>
              p.subtitles.splice(index, 2, {
                id: uid(),
                start: row.start,
                end: Math.max(row.end, next.end),
                text,
              }),
            );
          })}
        >
          合并下一条
        </button>
        <button
          data-delete-caption={index}
          className="danger-text"
          disabled={readonly}
          onClick={action(() =>
            store.edit((p) => {
              p.subtitles = p.subtitles.filter((r) => r.id !== id);
            }),
          )}
        >
          删除
        </button>
      </div>
    </article>
  );
}
export function CaptionPanel(props: Props) {
  const { s, store, selected, focusTick, onSelect, time, playing } = props,
    dialog = useDialog(),
    [query, setQuery] = useState(""),
    [simplifying, setSimplifying] = useState(false),
    [follow, setFollow] = useState(true),
    [open, setOpen] = useState(!s.project.subtitles.length),
    upload = useRef<HTMLInputElement>(null),
    list = useRef<HTMLDivElement>(null);
  const indices = s.project.subtitles
      .map((_, i) => i)
      .filter((i) =>
        s.project.subtitles[i].text
          .toLocaleLowerCase()
          .includes(query.toLocaleLowerCase()),
      ),
    at = indices.findIndex((i) => s.project.subtitles[i].id === selected),
    selectedIndex = s.project.subtitles.findIndex((r) => r.id === selected);
  useEffect(() => {
    if (focusTick) {
      setOpen(false);
      if (selectedIndex >= 0 && !indices.includes(selectedIndex)) setQuery("");
      list.current
        ?.querySelector(`[data-caption-id="${selected}"]`)
        ?.scrollIntoView({ block: "nearest" });
    }
  }, [focusTick]);
  useEffect(() => {
    if (s.asrPending || !s.project.subtitles.length) setOpen(true);
  }, [s.asrPending, s.project.subtitles.length]);
  const playingIndex = s.project.subtitles.findIndex(
    (r) => time >= r.start && time < r.end,
  );
  useEffect(() => {
    if (
      follow &&
      playing &&
      playingIndex >= 0 &&
      !list.current?.contains(document.activeElement)
    )
      list.current
        ?.querySelector(`[data-caption-row="${playingIndex}"]`)
        ?.scrollIntoView({ block: "nearest" });
  }, [playingIndex, playing, follow]);
  const navigate = (delta: number) => {
    const i =
      indices[
        Math.max(0, Math.min(indices.length - 1, at < 0 ? 0 : at + delta))
      ];
    if (i !== undefined) onSelect(s.project.subtitles[i].id!, true);
  };
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (
        !e.isComposing &&
        e.altKey &&
        ["ArrowUp", "ArrowDown"].includes(e.key) &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        navigate(e.key === "ArrowUp" ? -1 : 1);
      }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  });
  return (
    <section id="tab-captions" className="tab-body">
      <details
        id="caption-tools"
        className="ai-card"
        open={open}
        onToggle={(e) => setOpen(e.currentTarget.open)}
      >
        <summary>生成 / 导入字幕</summary>
        <AsrPanel
          s={s}
          store={store}
          listen={props.listen}
          audition={props.audition}
          playing={playing}
        />
        <div className="caption-actions">
          <button
            id="caption-simplify"
            disabled={
              simplifying ||
              store.readonly ||
              !s.config?.simplify ||
              !s.project.subtitles.length
            }
            onClick={() =>
              void store.safely(async () => {
                if (
                  !(await dialog.confirm(
                    "转为简体中文",
                    "将当前字幕及裁剪范围外保留的字幕文字转为简体，时间位置保持不变，可以撤销。",
                  ))
                )
                  return;
                setSimplifying(true);
                try {
                  const original = store.snapshot(),
                    signature = JSON.stringify(original.project);
                  const texts = [
                    ...new Set(
                      [
                        ...original.project.subtitles,
                        ...(original.project.caption_memory || []),
                      ].map((r) => r.text),
                    ),
                  ];
                  const result = await request<{ texts: string[] }>(
                    "/subtitles/simplify",
                    { method: "POST", body: { texts } },
                  );
                  if (
                    store.snapshot().id !== original.id ||
                    JSON.stringify(store.snapshot().project) !== signature
                  )
                    throw Error("字幕内容已变更，请重新执行简体转换");
                  const converted = new Map(
                    texts.map((text, i) => [text, result.texts[i]]),
                  );
                  store.edit(() => {}, {
                    captionTransform: (text) => converted.get(text) ?? text,
                  });
                  store.notify(
                    "字幕已转为简体中文，时间不变，可通过撤销恢复。",
                  );
                } finally {
                  setSimplifying(false);
                }
              })
            }
          >
            {simplifying ? "正在转换…" : "转为简体"}
          </button>
          <button
            id="import-srt"
            disabled={store.readonly}
            onClick={() => upload.current?.click()}
          >
            导入 SRT
          </button>
          <button
            id="download-srt"
            disabled={!s.project.subtitles.length}
            onClick={() => {
              const url = URL.createObjectURL(
                  new Blob([srt(s.project.subtitles)], {
                    type: "text/plain;charset=utf-8",
                  }),
                ),
                a = document.createElement("a");
              a.href = url;
              a.download = s.project.name + ".srt";
              a.click();
              setTimeout(() => URL.revokeObjectURL(url), 1000);
            }}
          >
            导出 SRT
          </button>
          <input
            id="subtitle-upload"
            ref={upload}
            type="file"
            accept=".srt,.json"
            hidden
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file)
                void store.safely(async () => {
                  if (file.size > 5 * 1024 * 1024)
                    throw Error("字幕文件最大 5 MB");
                  const rows = parseSubtitles(await file.text());
                  if (
                    rows.length > 5000 ||
                    rows.some((r) => r.end > total(s.project) + 0.001)
                  )
                    throw Error("字幕数量超过 5000 条或时间超出成片范围");
                  if (
                    s.project.subtitles.length ||
                    s.project.caption_memory?.length
                  ) {
                    if (
                      !(await dialog.confirm(
                        "替换成片字幕",
                        "导入将替换当前字幕，替换后可以撤销。",
                      ))
                    )
                      return;
                  }
                  store.edit(
                    (p) => {
                      p.subtitles = rows;
                    },
                    { resetCaptions: true },
                  );
                });
            }}
          />
        </div>
      </details>
      <div className="caption-toolbar">
        <input
          id="caption-search"
          type="search"
          maxLength={100}
          placeholder="查找字幕中的文字"
          aria-label="查找字幕"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <div className="caption-nav">
          <button
            id="caption-prev"
            disabled={!indices.length || at === 0}
            onClick={() => navigate(-1)}
          >
            ↑ 上一条
          </button>
          <span id="caption-position" role="status">
            {indices.length
              ? at < 0
                ? `${indices.length} 条字幕`
                : `${at + 1} / ${indices.length}`
              : "无匹配字幕"}
          </span>
          <button
            id="caption-next-row"
            disabled={!indices.length || at === indices.length - 1}
            onClick={() => navigate(1)}
          >
            下一条 ↓
          </button>
        </div>
        <div className="caption-actions">
          <button
            id="add-caption"
            disabled={store.readonly}
            onClick={() =>
              void store.safely(() => {
                const end = Math.min(total(s.project), time + 3);
                if (end - time < 0.1)
                  throw Error("请先加入素材，并将播放头移到成片结束前");
                const id = uid();
                store.edit((p) => {
                  p.subtitles.push({
                    id,
                    start: time,
                    end,
                    text: "在这里输入字幕",
                  });
                  p.subtitles.sort((a, b) => a.start - b.start);
                });
                onSelect(id, true);
              })
            }
          >
            <Icon name="plus" /> 添加
          </button>
          <button
            id="caption-replace"
            disabled={store.readonly || !s.project.subtitles.length}
            onClick={() =>
              dialog.open(
                "批量查找替换",
                <ReplaceForm
                  s={s}
                  store={store}
                  initial={query}
                  done={() => {
                    setQuery("");
                    dialog.close();
                  }}
                />,
              )
            }
          >
            查找替换
          </button>
          <button
            id="caption-locate"
            onClick={() => {
              const r = s.project.subtitles.find(
                (r) => time >= r.start && time < r.end,
              );
              if (r) onSelect(r.id!, true);
              else store.notify("当前播放位置没有字幕");
            }}
          >
            定位当前
          </button>
        </div>
        <label className="check">
          <input
            id="caption-follow"
            type="checkbox"
            checked={follow}
            onChange={(e) => setFollow(e.target.checked)}
          />{" "}
          播放时跟随字幕
        </label>
        <p className="hint">
          文字修改即时预览并自动保存 · Alt+↑/↓ 切换
          <br />
          开始 / 结束时间以秒为单位 · 试听本句后自动暂停
        </p>
      </div>
      <div id="caption-list" ref={list}>
        {indices.map((i) => (
          <CaptionRow
            key={s.project.subtitles[i].id || i}
            row={s.project.subtitles[i]}
            index={i}
            props={props}
          />
        ))}
        {!indices.length && (
          <div className="empty-small">
            {s.project.subtitles.length
              ? "没有匹配的字幕，请修改查找文字"
              : "还没有可编辑字幕，展开上方工具识别原声或导入 SRT。"}
          </div>
        )}
      </div>
    </section>
  );
}
