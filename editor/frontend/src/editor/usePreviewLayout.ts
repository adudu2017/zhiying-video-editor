import { useLayoutEffect, useRef, useState } from "react";

// Use measured CSS pixels: older enterprise Chromium builds do not support dvh.
// The canvas backing resolution must never contribute to a grid track's height.
export function usePreviewLayout(aspect: string) {
  const workspace = useRef<HTMLElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [frame, setFrame] = useState({ width: 0, height: 0 });
  useLayoutEffect(() => {
    const element = workspace.current;
    if (!element) return;
    const measure = () => {
      const top = element.getBoundingClientRect().top + window.scrollY;
      element.style.setProperty(
        "--workspace-height",
        `${Math.max(540, window.innerHeight - top)}px`,
      );
    };
    measure();
    window.addEventListener("resize", measure);
    const observer = new ResizeObserver(measure);
    for (const el of document.querySelectorAll(".topbar, .workflow"))
      observer.observe(el);
    return () => {
      window.removeEventListener("resize", measure);
      observer.disconnect();
    };
  }, []);
  useLayoutEffect(() => {
    const element = stage.current;
    if (!element) return;
    const measure = () => {
      const ratio = aspect === "9:16" ? 9 / 16 : aspect === "1:1" ? 1 : 16 / 9;
      const width = Math.max(
        0,
        Math.min(element.clientWidth, element.clientHeight * ratio),
      );
      const height = width / ratio;
      setFrame((old) =>
        Math.abs(old.width - width) < 0.1 && Math.abs(old.height - height) < 0.1
          ? old
          : { width, height },
      );
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [aspect]);
  return { workspace, stage, frame };
}
