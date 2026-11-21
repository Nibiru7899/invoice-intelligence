/** One icon family: 1.8px round strokes on a 16px grid, matching the wordmark's stroke weight. */
const base = {
  viewBox: "0 0 16 16",
  width: 14,
  height: 14,
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
} as const;

export const ArrowLeft = () => (
  <svg {...base}>
    <path d="M13 8H3M7 4L3 8l4 4" />
  </svg>
);
export const ArrowUp = () => (
  <svg {...base}>
    <path d="M8 13V3M4 7l4-4 4 4" />
  </svg>
);
export const ArrowDown = () => (
  <svg {...base}>
    <path d="M8 3v10M4 9l4 4 4-4" />
  </svg>
);
/** The Return key: an arrow that turns left after a corner. */
export const ReturnKey = () => (
  <svg {...base} width={13} height={13}>
    <path d="M13 3v5H3M6.5 4.5L3 8l3.5 3.5" />
  </svg>
);
export const Close = () => (
  <svg {...base} width={12} height={12}>
    <path d="M4 4l8 8M12 4l-8 8" />
  </svg>
);
