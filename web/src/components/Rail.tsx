import { motion, useReducedMotion } from "motion/react";
import type { Stats } from "../types";
import { Count } from "./Count";

export type View = "inbox" | "ledger";

interface Props {
  view: View;
  stats: Stats | null;
  onView: (v: View) => void;
  onShortcuts: () => void;
  shortcutsOpen: boolean;
}

function Wordmark() {
  return (
    <div className="wordmark">
      <svg viewBox="0 0 32 32" width="26" height="26" aria-hidden="true">
        <rect x="3" y="5" width="26" height="22" rx="4.5" fill="none" stroke="currentColor" strokeWidth="2.4" />
        <rect x="7.5" y="9.5" width="17" height="13" rx="2" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <path d="M11 16.2l3.2 3.2 6-6.4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span>Receipt Desk</span>
    </div>
  );
}

export function Rail({ view, stats, onView, onShortcuts, shortcutsOpen }: Props) {
  const reduce = useReducedMotion();
  const items: { id: View; label: string; count: number | null; key: string }[] = [
    { id: "inbox", label: "Inbox", count: stats ? stats.held : null, key: "1" },
    { id: "ledger", label: "Ledger", count: stats ? stats.in_ledger : null, key: "2" },
  ];
  return (
    <nav className="rail" aria-label="Main">
      <Wordmark />
      <ul>
        {items.map((it) => (
          <li key={it.id}>
            <button
              className={view === it.id ? "nav on" : "nav"}
              aria-current={view === it.id ? "page" : undefined}
              onClick={() => onView(it.id)}
            >
              {view === it.id && (
                <motion.span
                  layoutId="nav-ink"
                  className="nav-ink"
                  transition={reduce ? { duration: 0 } : { type: "spring", stiffness: 520, damping: 38 }}
                />
              )}
              <span className="nav-label">{it.label}</span>
              {it.count !== null && (
                <span className={it.id === "inbox" && it.count > 0 ? "badge badge-held" : "badge"}>
                  <Count value={it.count} />
                </span>
              )}
              <kbd>{it.key}</kbd>
            </button>
          </li>
        ))}
      </ul>
      <div className="rail-foot">
        <button className="link-light" aria-expanded={shortcutsOpen} onClick={onShortcuts}>
          Keyboard shortcuts <kbd>?</kbd>
        </button>
        <p>Nothing is posted that the maths hasn't checked or you haven't approved.</p>
      </div>
    </nav>
  );
}
