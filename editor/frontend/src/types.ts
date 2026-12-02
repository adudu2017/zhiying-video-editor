export interface Subtitle {
  id?: string | null;
  start: number;
  end: number;
  text: string;
}
export interface Anchor extends Subtitle {
  id: string;
  clip_id: string;
  group_id: string;
}
export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}
export interface Keyframe {
  time: number;
  zoom: number;
  x: number;
  y: number;
}
export interface Clip {
  id: string;
  asset: string;
  start: number;
  end: number;
  speed: number;
  volume: number;
  rotation: 0 | 90 | 180 | 270;
  fit: "contain" | "cover";
  fade: number;
  brightness: number;
  contrast: number;
  saturation: number;
  denoise: boolean;
  mute: boolean;
  blur: Rect | null;
  keyframes: Keyframe[];
  redactions: {
    start: number;
    end: number;
    rect: Rect | null;
    mute: boolean;
    label: string;
  }[];
  locked: boolean;
}
export interface AudioTrack {
  id: string;
  asset: string;
  role: "voice" | "music" | "effect";
  start: number;
  source_start: number;
  source_end: number;
  duration: number;
  volume: number;
  mute: boolean;
  loop: boolean;
  fade_in: number;
  fade_out: number;
}
export interface Project {
  name: string;
  clips: Clip[];
  subtitles: Subtitle[];
  caption_memory: Anchor[] | null;
  overlays: {
    asset: string;
    start: number;
    source_start: number;
    duration: number;
    x: number;
    y: number;
    width: number;
  }[];
  music: {
    asset: string;
    volume: number;
    start: number;
    loop: boolean;
    fade: number;
  } | null;
  audio_tracks: AudioTrack[];
  aspect: "16:9" | "9:16" | "1:1";
  resolution: 480 | 720 | 1080;
  title: string;
  title_duration: number;
  watermark: string;
  subtitle_size: number;
  subtitle_color: "white" | "yellow";
  burn_subtitles: boolean;
  normalize_audio: boolean;
}
export interface Asset {
  id: string;
  name: string;
  duration: number;
  width: number;
  height: number;
  audio: number;
  video: number;
  media_kind: "video" | "audio" | "image";
  transcript: Subtitle[];
  expires: number | null;
  preview_url?: string;
}
export interface Draft {
  id: string;
  revision: number;
  updated: number;
  project: Project;
}
export interface Failure {
  code?: string;
  reason: string;
  action: string;
}
export interface Config {
  token: string;
  asr: boolean;
  asr_unavailable: Failure | null;
  max_upload_mb: number;
  pptx: boolean;
  simplify?: boolean;
  asr_model?: string;
  asr_models?: { id: "sensevoice" | "tiny" | "small"; available: boolean }[];
}
export interface Job {
  id: string;
  kind: string;
  asset?: string | null;
  label?: string;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  stage: string;
  progress: number;
  created: number;
  error: string;
  failure?: Failure | null;
  expires?: number | null;
  result: {
    url?: string;
    subtitles?: Subtitle[];
    asset?: string | Asset;
    duration?: number;
    model?: string;
    language?: string;
    script?: string;
  };
}
export interface Output {
  id: string;
  title: string;
  format: "mp4" | "mp3";
  duration: number;
  size: number;
  created: number;
  expires: number | null;
  published: boolean;
  category: string;
  url: string;
  cover: string;
}
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  pages: number;
}
export interface Submission {
  kind: string;
  asset?: string;
  project?: Project;
  asr_language?: "zh" | "auto" | "en";
  asr_model?: "default" | "sensevoice" | "tiny" | "small";
}
