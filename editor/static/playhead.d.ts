export function bindPlayhead(options: {
  head: HTMLElement;
  ruler: HTMLElement;
  scroller: HTMLElement;
  getDuration: () => number;
  getZoom: () => number;
  getTime: () => number;
  pause: () => void;
  seek: (time: number) => void;
  canStart?: () => boolean;
}): { cancel: () => void; isDragging: () => boolean; destroy: () => void };
