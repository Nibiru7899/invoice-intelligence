import type { Status } from "../types";
import { stampDate } from "./Stamp";

/**
 * The stamp, at rest. Lists carry the signature too: posted rows show a dated impression, held
 * rows a dashed HELD. Shape (solid / dashed / double) and words carry the state, ink only echoes it.
 */
export function StampTag({
  status,
  corrected,
  at,
}: {
  status: Status;
  corrected?: boolean;
  at?: string;
}) {
  const word =
    status === "NEEDS_REVIEW"
      ? "HELD"
      : status === "APPROVED"
        ? corrected
          ? "FIXED · APPROVED"
          : "APPROVED"
        : "AUTO-APPROVED";
  const date = status === "NEEDS_REVIEW" || !at ? null : stampDate(new Date(at)).slice(0, 6);
  const spoken =
    status === "NEEDS_REVIEW"
      ? "Held for review"
      : `${corrected ? "Fixed and approved" : status === "APPROVED" ? "Approved by you" : "Auto-approved"}${
          date ? `, ${date.toLowerCase()}` : ""
        }`;
  return (
    <span className={`stamp-tag stamp-tag-${status.toLowerCase()}`} role="img" aria-label={spoken}>
      <span className="stamp-tag-word">{word}</span>
      {date && <span className="stamp-tag-date">{date}</span>}
    </span>
  );
}
