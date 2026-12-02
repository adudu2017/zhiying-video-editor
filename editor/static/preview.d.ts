import type { Project, Asset } from "../frontend/src/types";
export class LivePreview {
  constructor(
    canvas: HTMLCanvasElement,
    state: () => { project: Project; assets: Asset[] },
    onTime: (time: number) => void,
    onError: (message: string) => void,
    controls?: { onPlaying: (playing: boolean) => void },
  );
  time: number;
  playing: boolean;
  enabled: boolean;
  enable(): void;
  disable(): void;
  pause(): void;
  seek(time: number): void;
  toggle(): void;
  refresh(): void;
  dispose(): void;
}
