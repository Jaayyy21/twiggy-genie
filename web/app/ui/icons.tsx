/** Small inline drawings. All are decoration: the text or label next to them says the same. */

const line = {
  "aria-hidden": true,
  viewBox: "0 0 24 24",
  className: "size-5",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

export function Sprig({ className = "size-7" }: { className?: string }) {
  return (
    <svg aria-hidden viewBox="4 4 24 24" className={className}>
      <path d="M16 27V14" stroke="#8fbf7f" strokeWidth="2.2" strokeLinecap="round" />
      <path d="M16 20C9 20 6 16 6 10c6 0 10 3 10 10Z" fill="#8fbf7f" />
      <path d="M16 16c0-7 4-10 10-10 0 6-3 10-10 10Z" fill="var(--color-slip)" />
    </svg>
  );
}

export const SendIcon = () => (
  <svg {...line}>
    <path d="M12 19V5M5.5 11.5 12 5l6.5 6.5" />
  </svg>
);

export const MicIcon = () => (
  <svg {...line}>
    <rect x="9" y="3" width="6" height="11" rx="3" />
    <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" />
  </svg>
);

export const StopIcon = () => (
  <svg {...line}>
    <rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" />
  </svg>
);

export const ChevronIcon = ({ open }: { open: boolean }) => (
  <svg {...line} className={`size-5 transition-transform ${open ? "rotate-180" : ""}`}>
    <path d="m6 9 6 6 6-6" />
  </svg>
);

/** The mark printed on Indian food packets: a dot for veg and egg, a triangle for meat. */
export function DietMark({ type }: { type: "veg" | "egg" | "nonveg" }) {
  const color = { veg: "#1d7a35", egg: "#b57900", nonveg: "#8a3b12" }[type];
  return (
    <svg aria-hidden viewBox="0 0 16 16" className="mt-1 size-4 shrink-0" fill={color}>
      <rect x="1" y="1" width="14" height="14" rx="1.5" fill="#fff" stroke={color} strokeWidth="1.5" />
      {type === "nonveg" ? <path d="M8 4l4.2 7.5H3.8z" /> : <circle cx="8" cy="8" r="3.6" />}
    </svg>
  );
}
