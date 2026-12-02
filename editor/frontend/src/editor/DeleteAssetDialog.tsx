import { useCallback, useEffect, useState } from "react";
import type { Asset } from "../types";
import { errorMessage, request } from "../api";
import { useDialog } from "../components/common";
import type { EditorStore } from "./store";

interface Usage {
  can_delete: boolean;
  drafts: { id: string; name: string; locations: string[] }[];
  tasks: { id: string; kind: string; status: string }[];
}

export function DeleteAssetDialog({
  asset,
  store,
}: {
  asset: Asset;
  store: EditorStore;
}) {
  const dialog = useDialog();
  const [usage, setUsage] = useState<Usage | null>(null);
  const [busy, setBusy] = useState(true),
    [error, setError] = useState("");
  const inspect = useCallback(async () => {
    // Flush again at confirmation: another save may have been pending while opening.
    await store.flush();
    const result = await request<Usage>(`/assets/${asset.id}/usage`).catch(
      (e) => {
        if (errorMessage(e) === "Not Found")
          throw Error(
            "请应用本次电脑端增量补丁并重启剪辑服务，再检查素材引用。",
          );
        throw e;
      },
    );
    setUsage(result);
    return result;
  }, [asset.id, store]);
  const refresh = useCallback(async () => {
    setBusy(true);
    setError("");
    setUsage(null);
    try {
      await inspect();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }, [inspect]);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  const remove = async () => {
    setBusy(true);
    setError("");
    try {
      const current = await inspect();
      if (!current.can_delete) return;
      await request(`/assets/${asset.id}`, { method: "DELETE" });
      // The undo stack must not retain an operation that restores a deleted source.
      store.forgetDeletedAsset(asset.id);
      dialog.close();
      store.notify("已移入回收站，可在素材库恢复");
      await store
        .refreshAssets()
        .catch(() =>
          store.notify("素材已删除，列表刷新失败，请重新打开素材库"),
        );
    } catch (e) {
      setError(errorMessage(e));
      // A second page could have added a reference after inspection. Keep the
      // actual failure visible and update the list; never force-delete it.
      await request<Usage>(`/assets/${asset.id}/usage`)
        .then(setUsage)
        .catch(() => {});
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="asset-delete-dialog" aria-busy={busy}>
      <p>将“{asset.name}”移入回收站，之后可以恢复。</p>
      {busy && (
        <p className="hint" role="status">
          正在同步草稿并核对引用…
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {usage?.can_delete && (
        <p className="hint" data-unused>
          没有草稿或进行中的任务引用，可以删除。
        </p>
      )}
      {!!usage?.drafts.length && (
        <>
          <p>
            还有 {usage.drafts.length}{" "}
            个草稿使用此素材。当前时间轴为空，不代表其他草稿已解除引用。
          </p>
          <div className="asset-reference-list">
            {usage.drafts.map((row) => (
              <article className="draft-row" key={row.id}>
                <div>
                  <strong>{row.name}</strong>
                  <small>
                    {row.id === store.snapshot().id ? "当前草稿" : "其他草稿"} ·{" "}
                    {row.locations.join("、")} · {row.id.slice(-6)}
                  </small>
                </div>
                <button
                  disabled={busy}
                  onClick={() => {
                    if (row.id === store.snapshot().id) {
                      dialog.close();
                      return;
                    }
                    void store.safely(() =>
                      store.navigate("/?project=" + encodeURIComponent(row.id)),
                    );
                  }}
                >
                  打开草稿
                </button>
              </article>
            ))}
          </div>
          <p className="hint">
            在对应草稿中移除引用片段、音轨或配乐并保存；不再需要的草稿也可在草稿箱删除。
          </p>
        </>
      )}
      {!!usage?.tasks.length && (
        <>
          <p>
            有 {usage.tasks.length} 个任务正在使用此素材，请完成或取消后重试。
          </p>
          <div className="asset-reference-list">
            {usage.tasks.map((row) => (
              <p key={row.id}>
                任务 {row.id.slice(-6)} ·{" "}
                {row.status === "queued" ? "等待执行" : "执行中"}
              </p>
            ))}
          </div>
          <button
            disabled={busy}
            onClick={() => void store.safely(() => store.navigate("/tasks"))}
          >
            查看任务
          </button>
        </>
      )}
      <div className="dialog-actions">
        <button disabled={busy} onClick={() => void refresh()}>
          重新检查
        </button>
        <button id="confirm-no" onClick={dialog.close}>
          取消
        </button>
        <button
          id="confirm-yes"
          className="primary"
          disabled={busy || !usage?.can_delete}
          onClick={() => void remove()}
        >
          移入回收站
        </button>
      </div>
    </div>
  );
}
