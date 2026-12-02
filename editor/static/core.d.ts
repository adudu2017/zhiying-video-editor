import type {
  Project,
  Clip,
  Asset,
  Subtitle,
  Anchor,
} from "../frontend/src/types";
export function clone<T>(value: T): T;
export function uid(): string;
export function emptyProject(): Project;
export function makeClip(asset: Asset, start?: number, end?: number): Clip;
export function duration(clip: Clip): number;
export function total(project: Project): number;
export function fmt(time: number): string;
export function trimBounds(
  clip: Clip,
  asset: Asset,
  edge: "start" | "end",
  delta: number,
): { start: number; end: number };
export function parseSubtitles(text: string): Subtitle[];
export function sourceCaptions(clips: Clip[], assets: Asset[]): Subtitle[];
export function srt(rows: Subtitle[]): string;
export function initializeCaptionMemory(project: Project): void;
export function sourceCaptionMemory(clips: Clip[], assets: Asset[]): Anchor[];
export function retimeCaptionProject(
  before: Project,
  after: Project,
  assets?: Asset[],
  aliases?: Record<string, string>,
  preserveGroups?: boolean,
): void;
export function syncCaptionMemory(
  before: Project,
  after: Project,
  options?: { reset?: boolean; sources?: Asset[] | null },
): void;
