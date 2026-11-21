import { useId, useState, type ReactNode } from "react";

/**
 * A word with a plain-language definition on hover or keyboard focus (every metric has one).
 * The definition can be dismissed with Esc and stays open while the pointer is over it.
 */
export function Term({ tip, children }: { tip: string; children: ReactNode }) {
  const id = useId();
  const [dismissed, setDismissed] = useState(false);
  return (
    <span
      className={dismissed ? "term dismissed" : "term"}
      tabIndex={0}
      aria-describedby={id}
      onKeyDown={(e) => {
        if (e.key === "Escape" && !dismissed) {
          e.stopPropagation();
          setDismissed(true);
        }
      }}
      onMouseLeave={() => setDismissed(false)}
      onBlur={() => setDismissed(false)}
    >
      {children}
      <span className="tip" role="tooltip" id={id}>
        {tip}
      </span>
    </span>
  );
}
