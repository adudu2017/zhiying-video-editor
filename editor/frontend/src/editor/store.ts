import {
  clone,
  emptyProject,
  initializeCaptionMemory,
  total,
  retimeCaptionProject,
  syncCaptionMemory,
  makeClip,
  duration,
  uid,
} from "../../../static/core.js";
import { errorMessage, getConfig, rememberJob, request } from "../api";
import { canUseCompute } from "../localCompute";
import { watchJobs } from "../polling";
import type {
  Asset,
  Config,
  Draft,
  Failure,
  Job,
  Project,
  Submission,
} from "../types";

export const isAdvanced = (p: Project) =>
  !!(
    p.overlays.length ||
    p.music ||
    p.title ||
    p.watermark ||
    p.normalize_audio ||
    p.subtitle_size !== 30 ||
    p.subtitle_color !== "white" ||
    p.clips.some(
      (c) =>
        c.speed !== 1 ||
        c.rotation !== 0 ||
        c.fade !== 0 ||
        c.brightness !== 0 ||
        c.contrast !== 1 ||
        c.saturation !== 1 ||
        c.denoise ||
        c.blur ||
        c.locked ||
        c.volume > 1 ||
        c.keyframes.length ||
        c.redactions.length,
    )
  );
const blank = (): Project => ({ ...emptyProject(), watermark: "" });
export interface EditorState {
  project: Project;
  assets: Asset[];
  jobs: Job[];
  config: Config | null;
  id: string | null;
  revision: number;
  selected: string | null;
  dirty: boolean;
  saveStatus: string;
  loading: boolean;
  error: string;
  notice: string;
  undoCount: number;
  redoCount: number;
  recentImports: string[];
  uploading: boolean;
  uploadMessage: string;
  asrPending: boolean;
  asrIds: string[];
  asrSources: string[];
  asrErrors: Record<string, Failure>;
  asrConnection: string;
  asrApplied: boolean;
  asrLanguage: "zh" | "auto";
  asrModel: "default" | "sensevoice" | "tiny" | "small";
}
export interface EditOptions {
  retime?: boolean;
  aliases?: Record<string, string>;
  preserveGroups?: boolean;
  resetCaptions?: boolean;
  captionSources?: Asset[];
  captionTransform?: (text: string) => string;
  typing?: string;
}
export class EditorStore {
  private state: EditorState = {
    project: blank(),
    assets: [],
    jobs: [],
    config: null,
    id: null,
    revision: 0,
    selected: null,
    dirty: false,
    saveStatus: "尚未保存",
    loading: true,
    error: "",
    notice: "",
    undoCount: 0,
    redoCount: 0,
    recentImports: [],
    uploading: false,
    uploadMessage: "PPT 按静态页面导入，不保留动画。",
    asrPending: false,
    asrIds: [],
    asrSources: [],
    asrErrors: {},
    asrConnection: "",
    asrApplied: false,
    asrLanguage: "zh",
    asrModel: "default",
  };
  private listeners = new Set<() => void>();
  private past: Project[] = [];
  private future: Project[] = [];
  private typing: string | undefined;
  private version = 0;
  private generation = 0;
  private projectEpoch = 0;
  private saveTimer: ReturnType<typeof setTimeout> | undefined;
  private stopPolling: (() => void) | undefined;
  private toastTimer: ReturnType<typeof setTimeout> | undefined;
  private saveChain = Promise.resolve();
  private polling = false;
  private submittingEpoch: number | null = null;
  private interactionLocked = false;
  private knownDone = new Set<string>();
  snapshot = () => this.state;
  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };
  patch = (change: Partial<EditorState>) => {
    this.state = { ...this.state, ...change };
    this.listeners.forEach((fn) => fn());
  };
  notify = (notice: string) => {
    this.patch({ notice });
    clearTimeout(this.toastTimer);
    this.toastTimer = setTimeout(() => this.patch({ notice: "" }), 6000);
  };
  safely = async (action: () => void | Promise<unknown>) => {
    try {
      await action();
    } catch (error) {
      this.notify(errorMessage(error));
    }
  };
  get readonly() {
    return isAdvanced(this.state.project);
  }
  setInteractionLocked = (locked: boolean) => {
    this.interactionLocked = locked;
  };
  writable() {
    if (this.interactionLocked) throw Error("请先完成或取消片段裁剪");
    if (this.readonly) throw Error("此历史草稿为只读，请新建项目");
    if (this.state.loading) throw Error("项目仍在加载，请稍后");
  }
  endTyping = () => {
    this.typing = undefined;
  };
  edit = (mutate: (p: Project) => void, options: EditOptions = {}) => {
    this.writable();
    const before = clone(this.state.project),
      after = clone(before);
    initializeCaptionMemory(before);
    mutate(after);
    if (options.retime)
      retimeCaptionProject(
        before,
        after,
        this.state.assets,
        options.aliases,
        options.preserveGroups,
      );
    else if (
      options.captionSources ||
      options.resetCaptions ||
      JSON.stringify(before.subtitles) !== JSON.stringify(after.subtitles)
    )
      syncCaptionMemory(before, after, {
        sources: options.captionSources,
        reset: options.resetCaptions,
      });
    if (options.captionTransform) {
      initializeCaptionMemory(after);
      for (const row of [...after.subtitles, ...(after.caption_memory || [])])
        row.text = options.captionTransform(row.text);
    }
    if (total(after) > 18000 + 0.001 || after.clips.length > 200)
      throw Error("成片最长 5 小时，最多 200 个片段");
    if (
      after.subtitles.length > 5000 ||
      (after.caption_memory?.length || 0) > 20000
    )
      throw Error("字幕数量超出上限，请拆分项目");
    if (JSON.stringify(before) === JSON.stringify(after)) return;
    if (!options.typing || this.typing !== options.typing) {
      this.past.push(before);
      if (this.past.length > 60) this.past.shift();
    }
    this.typing = options.typing;
    this.future = [];
    this.commit(after);
  };
  private commit(project: Project) {
    this.version++;
    this.patch({
      project,
      dirty: true,
      saveStatus: "正在保存…",
      selected: project.clips.some((c) => c.id === this.state.selected)
        ? this.state.selected
        : project.clips[0]?.id || null,
      undoCount: this.past.length,
      redoCount: this.future.length,
      asrApplied: project.subtitles.length ? this.state.asrApplied : false,
    });
    clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(() => void this.save().catch(() => {}), 650);
  }
  undo = () => {
    this.writable();
    this.typing = undefined;
    const p = this.past.pop();
    if (p) {
      this.future.push(clone(this.state.project));
      this.patch({ asrApplied: false });
      this.commit(p);
    }
  };
  redo = () => {
    this.writable();
    this.typing = undefined;
    const p = this.future.pop();
    if (p) {
      this.past.push(clone(this.state.project));
      this.patch({ asrApplied: false });
      this.commit(p);
    }
  };
  save = (): Promise<void> => {
    clearTimeout(this.saveTimer);
    const operation = this.saveChain
      .catch(() => {})
      .then(async () => {
        if (!this.state.dirty || this.readonly) return;
        const version = this.version,
          project = clone(this.state.project),
          id = this.state.id,
          epoch = this.projectEpoch;
        try {
          const row = await request<Draft>(
            id ? "/projects/" + id : "/projects",
            {
              method: id ? "PUT" : "POST",
              body: id ? { project, revision: this.state.revision } : project,
            },
          );
          if (epoch !== this.projectEpoch) return;
          this.patch({
            id: row.id,
            revision: row.revision,
            dirty: version !== this.version,
            saveStatus: version === this.version ? "已保存" : "有更改待保存",
          });
          try {
            localStorage.setItem("zhiying-mvp-last", row.id);
          } catch {}
          history.replaceState(null, "", "/?project=" + row.id);
        } catch (error) {
          this.patch({ saveStatus: "保存失败 · 点击重试" });
          throw error;
        }
      });
    this.saveChain = operation;
    return operation;
  };
  flush = async () => {
    await this.save();
    if (this.state.dirty) await this.save();
    if (this.state.dirty) throw Error("仍有更改未保存，请稍后再试");
  };
  navigate = async (path: string) => {
    if (this.interactionLocked) throw Error("请先完成或取消片段裁剪");
    await this.flush();
    location.href = path;
  };
  private load(row: Draft | null) {
    this.projectEpoch++;
    this.version++;
    this.past = [];
    this.future = [];
    this.typing = undefined;
    const project = clone(row?.project || blank());
    project.audio_tracks ??= [];
    initializeCaptionMemory(project);
    this.patch({
      project,
      id: row?.id || null,
      revision: row?.revision || 0,
      dirty: false,
      selected: project.clips[0]?.id || null,
      saveStatus: row
        ? isAdvanced(project)
          ? "历史项目 · 只读"
          : "已保存"
        : "尚未保存",
      undoCount: 0,
      redoCount: 0,
      asrPending: false,
      asrIds: [],
      asrSources: [],
      asrErrors: {},
      asrApplied: false,
    });
  }
  newProject = async () => {
    await this.flush();
    this.load(null);
    try {
      localStorage.removeItem("zhiying-mvp-last");
    } catch {}
    history.replaceState(null, "", "/");
  };
  start = () => {
    const generation = ++this.generation;
    const reconnect = () => {
      if (canUseCompute()) void this.refreshAssets().catch(() => {});
    };
    window.addEventListener("zhiying-compute-state", reconnect);
    window.addEventListener("zhiying-media-refresh", reconnect);
    void (async () => {
      try {
        const [config, assets, drafts] = await Promise.all([
          getConfig(),
          request<Asset[]>("/assets"),
          request<Draft[]>("/projects"),
        ]);
        let last: string | null = null;
        try {
          last = localStorage.getItem("zhiying-mvp-last");
        } catch {}
        const id = new URLSearchParams(location.search).get("project");
        const row = id
          ? await request<Draft>("/projects/" + encodeURIComponent(id))
          : drafts.find((d) => d.id === last && !isAdvanced(d.project)) || null;
        if (generation !== this.generation) return;
        this.patch({ config, assets, loading: false, error: "" });
        this.load(row);
        await this.poll();
      } catch (error) {
        if (generation === this.generation)
          this.patch({
            loading: false,
            error: errorMessage(error),
            saveStatus: "服务连接失败，请刷新重试",
          });
      }
      if (generation === this.generation) {
        this.stopPolling = watchJobs(
          async () => {
            try {
              await this.poll();
            } catch (error) {
              this.patch({
                asrConnection:
                  "任务进度暂不可用。连接中断时已暂停查询，请在环境面板重新检测；后台任务可能仍在执行，请勿重复提交。",
              });
              throw error;
            }
          },
          () =>
            this.state.asrPending ||
            this.state.jobs.some((j) =>
              ["queued", "running"].includes(j.status),
            ),
        );
      }
    })();
    return () => {
      window.removeEventListener("zhiying-compute-state", reconnect);
      window.removeEventListener("zhiying-media-refresh", reconnect);
      this.generation++;
      this.stopPolling?.();
      clearTimeout(this.saveTimer);
      clearTimeout(this.toastTimer);
    };
  };
  refreshAssets = async () => {
    const assets = await request<Asset[]>("/assets");
    this.patch({
      assets,
      recentImports: this.state.recentImports.filter((id) =>
        assets.some((a) => a.id === id),
      ),
    });
  };
  forgetDeletedAsset = (id: string) => {
    const contains = (p: Project) =>
      p.clips.some((c) => c.asset === id) ||
      p.overlays.some((c) => c.asset === id) ||
      p.audio_tracks?.some((c) => c.asset === id) ||
      p.music?.asset === id;
    if ([...this.past, ...this.future].some(contains)) {
      this.past = [];
      this.future = [];
      this.typing = undefined;
    }
    this.patch({
      assets: this.state.assets.filter((a) => a.id !== id),
      recentImports: this.state.recentImports.filter((aid) => aid !== id),
      undoCount: this.past.length,
      redoCount: this.future.length,
    });
  };
  submit = async (body: Submission, label?: string) => {
    const { id } = await request<{ id: string }>("/jobs", {
      method: "POST",
      body,
    });
    rememberJob(id, { kind: body.kind, asset: body.asset, label });
    window.dispatchEvent(new Event("zhiying-jobs-changed"));
    return id;
  };
  poll = async () => {
    if (this.polling || !canUseCompute()) return;
    this.polling = true;
    try {
      const generation = this.generation;
      let jobs = await request<Job[]>("/jobs");
      const missing = this.state.asrIds.filter(
        (id) => !jobs.some((j) => j.id === id),
      );
      if (missing.length)
        jobs = jobs.concat(
          await Promise.all(missing.map((id) => request<Job>("/jobs/" + id))),
        );
      if (generation !== this.generation) return;
      const fresh = jobs.filter(
        (j) => j.status === "done" && !this.knownDone.has(j.id),
      );
      if (fresh.some((j) => ["asr", "pptx", "demo"].includes(j.kind)))
        await this.refreshAssets();
      fresh.forEach((j) => this.knownDone.add(j.id));
      const pending =
        this.submittingEpoch === this.projectEpoch ||
        this.state.asrIds.some(
          (id) =>
            !jobs.some(
              (j) => j.id === id && !["queued", "running"].includes(j.status),
            ),
        );
      if (this.state.asrPending && !pending && this.state.asrIds.length) {
        const done = this.state.asrIds.filter((id) =>
          jobs.some((j) => j.id === id && j.status === "done"),
        ).length;
        this.notify(
          done === this.state.asrIds.length &&
            !Object.keys(this.state.asrErrors).length
            ? "字幕识别成功，请应用结果后逐句校对。"
            : `字幕识别结束：${done}/${this.state.asrIds.length} 份成功，请查看原因与建议。`,
        );
      }
      this.patch({ jobs, asrPending: pending, asrConnection: "" });
    } finally {
      this.polling = false;
    }
  };
  upload = async (files: File[]) => {
    this.writable();
    this.patch({ uploading: true, recentImports: [] });
    try {
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        if (file.name.length > 200)
          throw Error("文件名最多 200 个字符，请重命名后导入");
        if (
          file.size >
          (this.state.config?.max_upload_mb || 1024) * 1024 * 1024
        )
          throw Error("文件超过上传上限");
        this.patch({
          uploadMessage: `正在导入 ${i + 1}/${files.length}：${file.name}`,
        });
        const result = await request<Asset & { job_id?: string }>(
          "/assets?" + new URLSearchParams({ name: file.name }),
          { method: "POST", body: file, raw: true },
        );
        if (result.job_id)
          rememberJob(result.job_id, { kind: "pptx", label: file.name });
        else
          this.patch({
            recentImports: [...this.state.recentImports, result.id],
          });
        await this.refreshAssets();
      }
      this.patch({
        uploadMessage: "文件已接收，可加入时间轴开始剪辑；PPT 转换进度见任务。",
      });
    } catch (error) {
      this.patch({ uploadMessage: "导入未完成：" + errorMessage(error) });
      throw error;
    } finally {
      this.patch({ uploading: false });
    }
  };
  addAssets = (ids: string[]) => {
    const assets = ids
        .map((id) => this.state.assets.find((a) => a.id === id))
        .filter((a): a is Asset => !!a),
      clips = assets.map((a) => makeClip(a));
    if (!clips.length) return;
    this.edit(
      (p) => {
        p.clips.push(...clips);
        if (p.name === "未命名培训视频" && p.clips.length === clips.length)
          p.name =
            assets[0].name
              .replace(/\.[^.]+$/, "")
              .slice(0, 100)
              .replace(/[\uD800-\uDBFF]$/, "") || p.name;
      },
      { retime: true },
    );
    this.patch({
      selected: clips[0].id,
      recentImports: this.state.recentImports.filter((id) => !ids.includes(id)),
    });
  };
  offset = (id: string) => {
    let at = 0;
    for (const clip of this.state.project.clips) {
      if (clip.id === id) return at;
      at += duration(clip);
    }
    return at;
  };
  selectedClip = () =>
    this.state.project.clips.find((c) => c.id === this.state.selected);
  changeBounds = (start: number, end: number) => {
    const selected = this.state.selected,
      a = this.state.assets.find((a) => a.id === this.selectedClip()?.asset);
    if (
      !a ||
      !Number.isFinite(start) ||
      !Number.isFinite(end) ||
      start < 0 ||
      end - start < 0.1 - 1e-8 ||
      end > a.duration + 0.005
    )
      throw Error("请填写有效范围，片段至少 0.1 秒、不能超出素材");
    this.edit(
      (p) => {
        const c = p.clips.find((c) => c.id === selected)!;
        c.start = start;
        c.end = Math.min(a.duration, end);
      },
      { retime: true },
    );
  };
  split = (time: number) => {
    const c = this.selectedClip();
    if (!c) return;
    const point = c.start + (time - this.offset(c.id)) * c.speed;
    if (point - c.start < 0.1 || c.end - point < 0.1)
      throw Error("请将播放头移到所选片段内部，分割后每段至少 0.1 秒");
    const right = { ...clone(c), id: uid(), start: point };
    this.edit(
      (p) => {
        const i = p.clips.findIndex((v) => v.id === c.id);
        p.clips[i].end = point;
        p.clips.splice(i + 1, 0, right);
      },
      { retime: true, aliases: { [right.id]: c.id }, preserveGroups: true },
    );
    this.patch({ selected: right.id });
  };
  duplicate = () => {
    const c = this.selectedClip();
    if (!c) return;
    const copy = { ...clone(c), id: uid() };
    this.edit(
      (p) =>
        p.clips.splice(p.clips.findIndex((v) => v.id === c.id) + 1, 0, copy),
      { retime: true, aliases: { [copy.id]: c.id } },
    );
    this.patch({ selected: copy.id });
  };
  move = (delta: number) => {
    const i = this.state.project.clips.findIndex(
        (c) => c.id === this.state.selected,
      ),
      j = i + delta;
    if (i < 0 || j < 0 || j >= this.state.project.clips.length) return;
    this.edit(
      (p) => {
        [p.clips[i], p.clips[j]] = [p.clips[j], p.clips[i]];
      },
      { retime: true },
    );
  };
  remove = () =>
    this.edit(
      (p) => {
        p.clips = p.clips.filter((c) => c.id !== this.state.selected);
      },
      { retime: true },
    );
  startAsr = async (ids: string[]) => {
    this.writable();
    if (this.state.asrPending || !ids.length) return;
    const epoch = this.projectEpoch;
    const options = {
      asr_language: this.state.asrLanguage,
      asr_model: "sensevoice" as const,
    };
    this.submittingEpoch = epoch;
    this.patch({
      asrPending: true,
      asrIds: [],
      asrSources: ids,
      asrApplied: false,
      asrConnection: "",
    });
    try {
      await this.flush();
      for (const asset of ids) {
        if (epoch !== this.projectEpoch) return;
        try {
          const id = await this.submit(
            { kind: "asr", asset, ...options },
            this.state.assets.find((a) => a.id === asset)?.name,
          );
          if (epoch !== this.projectEpoch) return;
          const errors = { ...this.state.asrErrors };
          delete errors[asset];
          this.patch({ asrIds: [...this.state.asrIds, id], asrErrors: errors });
        } catch (error) {
          if (epoch !== this.projectEpoch) return;
          this.patch({
            asrErrors: {
              ...this.state.asrErrors,
              [asset]: {
                reason: errorMessage(error),
                action:
                  "请检查服务连接或队列容量，再重试。已成功提交的任务会继续执行。",
              },
            },
          });
        }
      }
    } catch (error) {
      if (epoch === this.projectEpoch)
        this.patch({
          asrErrors: Object.fromEntries(
            ids.map((id) => [
              id,
              {
                reason: "提交前保存草稿失败：" + errorMessage(error),
                action: "请先解决保存冲突或服务连接问题，再重试。",
              },
            ]),
          ),
        });
    } finally {
      if (this.submittingEpoch === epoch) this.submittingEpoch = null;
      if (epoch === this.projectEpoch) {
        this.patch({ asrPending: !!this.state.asrIds.length });
        try {
          await this.poll();
        } catch {
          this.patch({
            asrConnection: "无法获取最新进度，正在自动重连，请勿重复提交。",
          });
        }
      }
    }
  };
}
