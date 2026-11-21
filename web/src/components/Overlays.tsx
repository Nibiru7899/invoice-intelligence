import { AnimatePresence, motion, useReducedMotion } from "motion/react";

export interface ToastItem {
  id: number;
  text: string;
}

export function Toasts({ items }: { items: ToastItem[] }) {
  const reduce = useReducedMotion();
  return (
    <div className="toasts" role="status" aria-live="polite">
      <AnimatePresence>
        {items.map((t) => (
          <motion.p
            key={t.id}
            className="toast"
            initial={reduce ? false : { opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
          >
            {t.text}
          </motion.p>
        ))}
      </AnimatePresence>
    </div>
  );
}

const KEYS: [string, string][] = [
  ["J  /  K", "Move down / up the list"],
  ["Enter", "Open the selected receipt"],
  ["Esc", "Back to the list"],
  ["[  /  ]", "Previous / next receipt while one is open"],
  ["U", "Use the suggested figure on the open receipt"],
  ["Ctrl + Enter", "Approve and stamp the open receipt"],
  ["1  /  2", "Inbox / Ledger"],
  ["?", "Show or hide this list"],
];

export function Shortcuts({ open, onClose }: { open: boolean; onClose: () => void }) {
  const reduce = useReducedMotion();
  return (
    <AnimatePresence>
      {open && (
        <motion.aside
          className="shortcuts"
          aria-label="Keyboard shortcuts"
          initial={reduce ? false : { opacity: 0, y: 12, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 8 }}
          transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
        >
          <div className="shortcuts-head">
            <strong>Keyboard shortcuts</strong>
            <button className="icon-btn" aria-label="Close shortcuts" onClick={onClose}>
              <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
                <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
              </svg>
            </button>
          </div>
          <dl>
            {KEYS.map(([k, d]) => (
              <div key={k}>
                <dt><kbd>{k}</kbd></dt>
                <dd>{d}</dd>
              </div>
            ))}
          </dl>
        </motion.aside>
      )}
    </AnimatePresence>
  );
}
