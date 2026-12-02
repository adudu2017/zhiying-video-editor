import { useEffect, useState } from "react";
import type { Asset } from "../types";
import { request, mediaUrl } from "../api";
import { AsyncButton, useDialog } from "../components/common";
import { fmt } from "../../../static/core.js";
import type { EditorState, EditorStore } from "./store";
import { Icon } from "../components/Icon";
import { DeleteAssetDialog } from "./DeleteAssetDialog";
function Trash({ store }: { store: EditorStore }) {
  const [rows, setRows] = useState<Asset[]>([]),
    [error, setError] = useState("");
  const load = () =>
    request<Asset[]>("/assets?trash=true")
      .then(setRows)
      .catch((e) => setError(String(e.message)));
  useEffect(() => {
    void load();
  }, []);
  return (
    <>
      <p className="hint">
        恢复后可再次加入时间轴。原有到期时间仍然有效；回收站文件仍占用存储空间。
      </p>
      {error && <p className="error">{error}</p>}
      {rows.map((a) => (
        <article className="draft-row" key={a.id}>
          <div>
            <strong>{a.name}</strong>
            <small>
              {fmt(a.duration)} ·{" "}
              {a.media_kind === "audio"
                ? "音频"
                : a.media_kind === "image"
                  ? "图片"
                  : "视频"}
            </small>
          </div>
          <AsyncButton
            data-restore={a.id}
            action={async () => {
              await request("/assets/" + a.id + "/restore", { method: "POST" });
              await load();
              await store.refreshAssets();
              store.notify("素材已恢复");
            }}
          >
            恢复
          </AsyncButton>
        </article>
      ))}
      {!rows.length && !error && <div className="empty-small">回收站为空</div>}
    </>
  );
}
export function AssetPanel({
  s,
  store,
  upload,
  preview,
  added,
}: {
  s: EditorState;
  store: EditorStore;
  upload: () => void;
  preview: (asset: Asset) => void;
  added: () => void;
}) {
  const [query, setQuery] = useState(""),
    dialog = useDialog(),
    rows = s.assets.filter(
      (a) =>
        (a.video || a.audio || a.media_kind === "image") &&
        a.name.toLocaleLowerCase().includes(query.toLocaleLowerCase()),
    );
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    const prevent = (e: DragEvent) => {
      if (Array.from(e.dataTransfer?.types || []).includes("Files"))
        e.preventDefault();
    };
    window.addEventListener("dragover", prevent);
    window.addEventListener("drop", prevent);
    return () => {
      window.removeEventListener("dragover", prevent);
      window.removeEventListener("drop", prevent);
    };
  }, []);
  return (
    <section id="tab-assets" className="tab-body">
      <button
        id="upload"
        className={"upload-button " + (dragging ? "dragging" : "")}
        onDragOver={(e) => {
          e.preventDefault();
          e.dataTransfer.dropEffect =
            s.uploading || store.readonly ? "none" : "copy";
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          if (s.uploading || store.readonly) return;
          const files = Array.from(e.dataTransfer.files);
          if (!files.length) {
            store.notify("请拖入文件；网页链接或图片地址请先下载到电脑再导入");
            return;
          }
          void store.safely(() => store.upload(files));
        }}
        onClick={upload}
        disabled={s.uploading || store.readonly}
      >
        <span className="icon-label">
          <Icon name="plus" /> 导入素材
        </span>
        <small>
          {dragging ? "松开即可导入" : "点击或拖入视频、音频、图片、PPTX"}
        </small>
      </button>
      <p id="upload-state" className="hint" role="status">
        {s.uploadMessage}
      </p>
      <button
        id="add-imported"
        className="import-next"
        hidden={!s.recentImports.length || store.readonly}
        onClick={() =>
          void store.safely(() => {
            store.addAssets(s.recentImports);
            added();
          })
        }
      >
        将刚导入的 {s.recentImports.length} 份素材加入时间轴{" "}
        <Icon name="right" />
      </button>
      <input
        id="asset-search"
        maxLength={100}
        className="search"
        placeholder="搜索素材名称"
        aria-label="搜索素材"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      <div className="section-heading">
        <span>可用素材</span>
        <span>
          <button
            id="trash"
            className="text-button"
            onClick={() =>
              void store.safely(async () => {
                await store.flush();
                dialog.open("素材回收站", <Trash store={store} />);
              })
            }
          >
            回收站
          </button>{" "}
          ·{" "}
          <AsyncButton
            id="demo"
            className="text-button"
            action={async () => {
              await store.submit(
                { kind: "demo" },
                "练习素材（合成画面与提示音）",
              );
              await store.poll();
              store.notify("正在生成示例，完成后点击素材右侧 ＋ 加入时间轴");
            }}
          >
            添加示例
          </AsyncButton>
        </span>
      </div>
      <div id="asset-list" className="asset-list">
        {rows.map((a) => (
          <article className="asset-card" key={a.id}>
            <button
              className="asset-art"
              data-source={a.id}
              title={"预览 " + a.name}
              aria-label={"预览 " + a.name}
              onClick={() => preview(a)}
            >
              <span className="cover-fallback">
                <Icon
                  name={
                    a.media_kind === "audio"
                      ? "audio"
                      : a.media_kind === "image"
                        ? "image"
                        : "play"
                  }
                  size={28}
                />
              </span>
              <img
                key={mediaUrl("/api/assets/" + a.id + "/cover")}
                crossOrigin="anonymous"
                src={mediaUrl("/api/assets/" + a.id + "/cover")}
                loading="lazy"
                alt={a.name + "封面"}
                onError={(e) => {
                  const image = e.currentTarget;
                  if (
                    !image.src.endsWith(
                      "/static/" +
                        (a.media_kind === "audio"
                          ? "audio-cover.png"
                          : "draft-cover.svg"),
                    )
                  )
                    image.src =
                      "/static/" +
                      (a.media_kind === "audio"
                        ? "audio-cover.png"
                        : "draft-cover.svg");
                }}
              />
            </button>
            <div className="asset-meta">
              <strong title={a.name}>{a.name}</strong>
              <small>
                {a.media_kind === "image"
                  ? "图片 · 默认 5 秒"
                  : fmt(a.duration) + (a.video ? " · 视频" : " · 音频")}
                {a.expires ? " · 限期留存" : ""}
              </small>
            </div>
            <div className="asset-actions">
              <button
                className="asset-add"
                data-add={a.id}
                disabled={store.readonly}
                title="加入时间轴"
                aria-label={"加入 " + a.name}
                onClick={() =>
                  void store.safely(() => {
                    store.addAssets([a.id]);
                    added();
                  })
                }
              >
                <Icon name="plus" />
              </button>
              <button
                className="asset-delete"
                data-delete={a.id}
                title="移入回收站"
                aria-label={"删除 " + a.name}
                onClick={() =>
                  dialog.open(
                    "删除素材",
                    <DeleteAssetDialog asset={a} store={store} />,
                  )
                }
              >
                <Icon name="close" />
              </button>
            </div>
          </article>
        ))}
        {!rows.length && (
          <div className="empty-small">
            {query
              ? "没有匹配的素材"
              : "素材库还是空的，导入文件或添加示例开始体验"}
          </div>
        )}
      </div>
    </section>
  );
}
