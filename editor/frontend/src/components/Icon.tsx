import type { ReactNode } from "react";

const shapes = {
  check: <path d="m5 12 4 4L19 6" />,
  download: (
    <>
      <path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5" />
    </>
  ),
  link: (
    <>
      <path d="m9 15 6-6M8 16l-1 1a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0m2 1 1-1a4 4 0 0 1 6 6l-4 4a4 4 0 0 1-6 0" />
    </>
  ),
  info: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v6M12 7h.01" />
    </>
  ),
  play: <path d="m9 5 11 7-11 7Z" fill="currentColor" stroke="none" />,
  pause: (
    <path d="M7 5h3v14H7zM14 5h3v14h-3z" fill="currentColor" stroke="none" />
  ),
  plus: <path d="M12 5v14M5 12h14" />,
  close: <path d="m6 6 12 12M6 18 18 6" />,
  external: <path d="M7 17 17 7M7 7h10v10" />,
  left: <path d="M19 12H5m7-7-7 7 7 7" />,
  right: <path d="M5 12h14m-7-7 7 7-7 7" />,
  undo: <path d="m8 4-5 5 5 5M3 9h11a6 6 0 0 1 0 12" />,
  redo: <path d="m16 4 5 5-5 5m5-5H10a6 6 0 0 0 0 12" />,
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  audio: (
    <>
      <path d="M9 17V5l11-2v12M9 8l11-2" />
      <ellipse cx="6" cy="17" rx="3" ry="3" />
      <ellipse cx="17" cy="15" rx="3" ry="3" />
    </>
  ),
  image: (
    <>
      <rect x="3" y="3" width="18" height="18" rx="3" />
      <circle cx="8" cy="8" r="1.5" />
      <path d="m3 17 5-5 4 4 4-6 5 7" />
    </>
  ),
} satisfies Record<string, ReactNode>;

// Decorative icons inherit their control's color and never depend on font glyphs.
export function Icon({
  name,
  size = 16,
}: {
  name: keyof typeof shapes;
  size?: number;
}) {
  return (
    <svg
      className="ui-icon"
      data-icon={name}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {shapes[name]}
    </svg>
  );
}
