import type { Status } from "../types";

export const STATUS_LABEL: Record<Status, string> = {
  NEEDS_REVIEW: "Held",
  AUTO_APPROVED: "Auto-approved",
  APPROVED: "Approved by you",
};

/**
 * State is carried by line form, not hue: solid = in the ledger on its own, dashed = held,
 * double outline = a person fixed or approved it. Colour only reinforces.
 */
export function StatusMark({ status, size = 22 }: { status: Status; size?: number }) {
  const common = { width: size, height: size, viewBox: "0 0 24 24", "aria-hidden": true } as const;
  if (status === "AUTO_APPROVED")
    return (
      <svg {...common} className="mark mark-auto">
        <rect x="2.5" y="4.5" width="19" height="15" rx="3.5" fill="currentColor" />
        <path d="M7.5 12.2l3 3 6-6.4" fill="none" stroke="var(--paper-raised)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  if (status === "APPROVED")
    return (
      <svg {...common} className="mark mark-approved">
        <rect x="2.5" y="3.5" width="19" height="17" rx="4" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <rect x="5.5" y="6.5" width="13" height="11" rx="2" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <path d="M8.8 12.2l2.2 2.2 4.2-4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  return (
    <svg {...common} className="mark mark-held">
      <rect x="2.5" y="4.5" width="19" height="15" rx="3.5" fill="none" stroke="currentColor" strokeWidth="2" strokeDasharray="3.4 2.6" />
      <path d="M8 12h8" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

/** Mark plus its words, so status never depends on shape or colour alone. */
export function StatusLabel({ status, corrected }: { status: Status; corrected?: boolean }) {
  const text =
    status === "APPROVED" && corrected ? "You fixed it" : STATUS_LABEL[status];
  return (
    <span className={`status status-${status.toLowerCase()}`}>
      <StatusMark status={status} />
      <span>{text}</span>
    </span>
  );
}
