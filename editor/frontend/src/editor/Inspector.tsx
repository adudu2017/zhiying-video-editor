import { NumberInput } from "../components/common";
import { duration, total } from "../../../static/core.js";
import type { Clip, Project } from "../types";
import type { EditorStore, EditorState } from "./store";
export function Inspector({
  s,
  store,
  locked,
  seek,
}: {
  s: EditorState;
  store: EditorStore;
  locked: boolean;
  seek: (t: number) => void;
}) {
  const c = s.project.clips.find((c) => c.id === s.selected),
    a = s.assets.find((a) => a.id === c?.asset),
    disabled = store.readonly || locked;
  const change = (patch: Partial<Clip>) =>
    void store.safely(() =>
      store.edit((p) => {
        Object.assign(
          p.clips.find((v) => v.id === s.selected)!,
          patch,
        );
      }),
    );
  const output = (patch: Partial<Project>) =>
    void store.safely(() => store.edit((p) => Object.assign(p, patch)));
  return (
    <aside className="panel inspector">
      <div className="panel-heading">
        <h2>片段属性</h2>
        <span>基础剪辑</span>
      </div>
      <div className="inspector-body">
        <div id="clip-empty" className="empty-small" hidden={!!c}>
          选择时间轴上的片段
          <br />
          调整裁剪范围和声音
        </div>
        <fieldset id="clip-fields" hidden={!c} disabled={disabled}>
          {c && (
            <>
              <div id="clip-name" className="clip-name" title={a?.name}>
                {a?.name || "素材缺失或已到期"}
              </div>
              <div className="field-pair">
                <label>
                  入点 / 秒
                  <NumberInput
                    id="clip-start"
                    value={c.start}
                    min={0}
                    max={Math.max(0, c.end - 0.1)}
                    step={0.01}
                    onCommit={(start) =>
                      void store.safely(() => {
                        store.changeBounds(start, c.end);
                        seek(store.offset(c.id));
                      })
                    }
                  />
                </label>
                <label>
                  出点 / 秒
                  <NumberInput
                    id="clip-end"
                    value={c.end}
                    min={c.start + 0.1}
                    max={Math.min(
                      a?.duration || 0,
                      c.start +
                        Math.max(0, 18000 - total(s.project) + duration(c)) *
                          c.speed,
                    )}
                    step={0.01}
                    onCommit={(end) =>
                      void store.safely(() => {
                        store.changeBounds(c.start, end);
                        seek(store.offset(c.id));
                      })
                    }
                  />
                </label>
              </div>
              <p id="clip-length" className="hint">
                片段时长 {duration(c).toFixed(2)} 秒
                {a?.media_kind === "image" ? " · 调整出点可改变展示时长" : ""}
              </p>
              <details className="inspector-note">
                <summary>字幕联动说明</summary>
                <p>
                  字幕随片段裁剪，已校对文字保留；恢复裁剪范围时，对应字幕也会恢复。
                </p>
              </details>
              <label>
                画面适配
                <select
                  id="clip-fit"
                  value={c.fit}
                  onChange={(e) =>
                    change({ fit: e.target.value as Clip["fit"] })
                  }
                >
                  <option value="contain">完整显示 · 留边</option>
                  <option value="cover">填满画面 · 裁边</option>
                </select>
              </label>
              <label className="check">
                <input
                  id="clip-mute"
                  type="checkbox"
                  checked={c.mute}
                  onChange={(e) => change({ mute: e.target.checked })}
                />{" "}
                静音
              </label>
              <label>
                原声音量{" "}
                <span id="volume-value">{Math.round(c.volume * 100)}%</span>
                <input
                  id="clip-volume"
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  disabled={disabled || c.mute || !a?.audio}
                  value={c.volume}
                  onChange={(e) => change({ volume: Number(e.target.value) })}
                />
              </label>
              <p id="clip-retention" className="hint">
                {a?.expires
                  ? "到期时间：" + new Date(a.expires * 1000).toLocaleString()
                  : ""}
              </p>
            </>
          )}
        </fieldset>
        <div className="output-settings">
          <h3>成片设置</h3>
          <label>
            画面比例
            <select
              id="aspect"
              disabled={disabled}
              value={s.project.aspect}
              onChange={(e) =>
                output({ aspect: e.target.value as Project["aspect"] })
              }
            >
              <option value="16:9">16:9 横屏 · 推荐</option>
              <option value="9:16">9:16 竖屏</option>
              <option value="1:1">1:1 方形</option>
            </select>
          </label>
          <label>
            导出清晰度
            <select
              id="resolution"
              disabled={disabled}
              value={s.project.resolution}
              onChange={(e) =>
                output({
                  resolution: Number(e.target.value) as Project["resolution"],
                })
              }
            >
              <option value={720}>720p · 标准</option>
              <option value={1080}>1080p · 高清</option>
              <option value={480} hidden>
                480p · 历史项目
              </option>
            </select>
          </label>
          <label className="check">
            <input
              id="burn-subtitles"
              type="checkbox"
              disabled={disabled}
              checked={s.project.burn_subtitles}
              onChange={(e) => output({ burn_subtitles: e.target.checked })}
            />{" "}
            在视频中显示字幕
          </label>
        </div>
        <div className="tip">
          <b>一次只需三步</b>
          <p>整理片段 → 校对字幕 → 导出发布。</p>
        </div>
      </div>
    </aside>
  );
}
