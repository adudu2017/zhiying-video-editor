import { useRef, useState } from "react";
import { NumberInput } from "../components/common";
import { total, uid } from "../../../static/core.js";
import type { AudioTrack } from "../types";
import type { EditorState, EditorStore } from "./store";

export const audioRoles = { voice: "配音", music: "背景音乐", effect: "音效" };
export function AudioLane({
  track,
  zoom,
  length,
  label,
  select,
  commit,
  disabled,
}: {
  track: AudioTrack;
  zoom: number;
  length: number;
  label: string;
  select: () => void;
  commit: (start: number) => void;
  disabled: boolean;
}) {
  const drag = useRef<{ x: number; start: number } | null>(null),
    [position, setPosition] = useState<number | null>(null);
  const moved = (x: number) =>
    Math.round(
      Math.max(
        0,
        Math.min(
          Math.max(0, length - 0.1),
          drag.current!.start + (x - drag.current!.x) / zoom,
        ),
      ) * 100,
    ) / 100;
  return (
    <button
      className={"audio-lane-clip " + (track.mute ? "muted" : "")}
      style={{
        left: (position ?? track.start) * zoom,
        width: Math.max(
          3,
          Math.min(
            track.duration,
            Math.max(0, length - (position ?? track.start)),
          ) * zoom,
        ),
      }}
      disabled={disabled}
      title={label + " · 拖动调整开始位置，点击编辑音轨"}
      onClick={select}
      onPointerDown={(e) => {
        if (e.button !== 0) return;
        select();
        drag.current = { x: e.clientX, start: track.start };
        e.currentTarget.setPointerCapture(e.pointerId);
        e.preventDefault();
      }}
      onPointerMove={(e) => {
        if (drag.current) setPosition(moved(e.clientX));
      }}
      onPointerUp={(e) => {
        if (drag.current) {
          const start = moved(e.clientX);
          drag.current = null;
          setPosition(null);
          commit(start);
        }
      }}
      onPointerCancel={() => {
        drag.current = null;
        setPosition(null);
      }}
      onKeyDown={(e) => {
        if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
          e.preventDefault();
          commit(
            Math.max(
              0,
              Math.min(
                length - 0.1,
                track.start + (e.key === "ArrowLeft" ? -0.1 : 0.1),
              ),
            ),
          );
        }
      }}
    >
      {label} {track.mute ? "· 静音" : ""}
    </button>
  );
}
export function AudioTracks({
  s,
  store,
  selected,
  select,
  time,
}: {
  s: EditorState;
  store: EditorStore;
  selected: string | null;
  select: (id: string) => void;
  time: number;
}) {
  const [assetId, setAssetId] = useState("");
  const assets = s.assets.filter((a) => a.audio),
    tracks = s.project.audio_tracks || [],
    length = total(s.project);
  const change = (id: string, patch: Partial<AudioTrack>) =>
    void store.safely(() =>
      store.edit((p) => {
        const t = p.audio_tracks.find((t) => t.id === id)!;
        Object.assign(t, patch);
        if (!t.loop)
          t.duration = Math.min(t.duration, t.source_end - t.source_start);
        const source = assets.find((a) => a.id === t.asset);
        if (
          [
            t.start,
            t.source_start,
            t.source_end,
            t.duration,
            t.volume,
            t.fade_in,
            t.fade_out,
          ].some((n) => !Number.isFinite(n)) ||
          t.start < 0 ||
          t.start > 21600 ||
          t.source_start < 0 ||
          t.source_end - t.source_start < 0.1 ||
          t.source_end > (source?.duration || 0) + 0.01 ||
          t.duration < 0.1 ||
          t.duration > 18000 ||
          t.volume < 0 ||
          t.volume > 1 ||
          t.fade_in < 0 ||
          t.fade_in > 5 ||
          t.fade_out < 0 ||
          t.fade_out > 5
        )
          throw Error("请输入有效的音轨时间和音量，裁剪范围不能超出源音频");
      }),
    );
  return (
    <section className="tab-body audio-editor">
      <h3>配音、音乐与音效</h3>
      <p className="hint">
        各音轨可同时播放。主素材决定成片时长，超出部分不会导出。最多添加 16
        条音轨。
      </p>
      <label>
        选择有声音的素材
        <select
          id="audio-asset"
          value={assetId}
          onChange={(e) => setAssetId(e.target.value)}
        >
          <option value="">请选择素材</option>
          {assets.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </label>
      <button
        id="add-audio-track"
        className="primary"
        disabled={!assetId || !length || tracks.length >= 16 || store.readonly}
        onClick={() =>
          void store.safely(() => {
            const a = assets.find((a) => a.id === assetId)!;
            const id = uid();
            const start = Math.min(time, Math.max(0, length - 0.1));
            store.edit((p) =>
              p.audio_tracks.push({
                id,
                asset: a.id,
                role: "music",
                start,
                source_start: 0,
                source_end: a.duration,
                duration: Math.min(a.duration, length - start),
                volume: 0.3,
                mute: false,
                loop: false,
                fade_in: 0,
                fade_out: 0,
              }),
            );
            select(id);
          })
        }
      >
        添加独立音轨
      </button>
      {!length && <p className="hint">请先将画面或音频加入主素材轨道。</p>}
      {tracks.map((t, i) => {
        const a = assets.find((a) => a.id === t.asset);
        return (
          <article
            className={
              "audio-track-card " + (selected === t.id ? "selected" : "")
            }
            key={t.id}
          >
            <button
              className="audio-track-heading"
              onClick={() => select(t.id)}
            >
              <b>
                {i + 1}. {audioRoles[t.role]}
              </b>
              <span title={a?.name}>{a?.name || "素材不可用"}</span>
            </button>
            {selected === t.id && (
              <fieldset disabled={store.readonly}>
                <label>
                  用途
                  <select
                    aria-label="用途"
                    value={t.role}
                    onChange={(e) =>
                      change(t.id, {
                        role: e.target.value as AudioTrack["role"],
                      })
                    }
                  >
                    {Object.entries(audioRoles).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="field-pair">
                  <label>
                    开始位置 / 秒
                    <NumberInput
                      aria-label="音轨开始位置"
                      value={t.start}
                      min={0}
                      max={Math.max(0, length - 0.1)}
                      step={0.01}
                      onCommit={(start) => change(t.id, { start })}
                    />
                  </label>
                  <label>
                    播放时长 / 秒
                    <NumberInput
                      aria-label="音轨播放时长"
                      value={t.duration}
                      min={0.1}
                      max={t.loop ? 18000 : t.source_end - t.source_start}
                      step={0.01}
                      onCommit={(duration) => change(t.id, { duration })}
                    />
                  </label>
                </div>
                <div className="field-pair">
                  <label>
                    源音频入点 / 秒
                    <NumberInput
                      aria-label="音轨入点"
                      value={t.source_start}
                      min={0}
                      max={t.source_end - 0.1}
                      step={0.01}
                      onCommit={(source_start) =>
                        change(t.id, { source_start })
                      }
                    />
                  </label>
                  <label>
                    源音频出点 / 秒
                    <NumberInput
                      aria-label="音轨出点"
                      value={t.source_end}
                      min={t.source_start + 0.1}
                      max={a?.duration || t.source_end}
                      step={0.01}
                      onCommit={(source_end) => change(t.id, { source_end })}
                    />
                  </label>
                </div>
                <label>
                  音量 {Math.round(t.volume * 100)}%
                  <input
                    aria-label="音轨音量"
                    type="range"
                    min={0}
                    max={1}
                    step={0.01}
                    value={t.volume}
                    onChange={(e) =>
                      change(t.id, { volume: Number(e.target.value) })
                    }
                  />
                </label>
                <div className="audio-flags">
                  <label>
                    <input
                      type="checkbox"
                      checked={t.mute}
                      onChange={(e) => change(t.id, { mute: e.target.checked })}
                    />
                    静音
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={t.loop}
                      onChange={(e) => change(t.id, { loop: e.target.checked })}
                    />
                    循环所选范围
                  </label>
                </div>
                <div className="field-pair">
                  <label>
                    淡入 / 秒
                    <NumberInput
                      value={t.fade_in}
                      min={0}
                      max={5}
                      step={0.1}
                      onCommit={(fade_in) => change(t.id, { fade_in })}
                    />
                  </label>
                  <label>
                    淡出 / 秒
                    <NumberInput
                      value={t.fade_out}
                      min={0}
                      max={5}
                      step={0.1}
                      onCommit={(fade_out) => change(t.id, { fade_out })}
                    />
                  </label>
                </div>
                <button
                  className="danger-text"
                  onClick={() =>
                    void store.safely(() =>
                      store.edit((p) => {
                        p.audio_tracks = p.audio_tracks.filter(
                          (r) => r.id !== t.id,
                        );
                      }),
                    )
                  }
                >
                  删除音轨
                </button>
              </fieldset>
            )}
          </article>
        );
      })}
    </section>
  );
}
