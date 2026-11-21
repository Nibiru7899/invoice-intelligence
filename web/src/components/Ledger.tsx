import { motion, useReducedMotion } from "motion/react";
import { useState } from "react";
import { plural, relTime, rp } from "../format";
import type { Summary } from "../types";
import { Count } from "./Count";
import { ErrorState, Thumb, rowSub } from "./Inbox";
import { ledgerCsvUrl } from "../api";
import { StampTag } from "./StampTag";
import { Term } from "./Term";

interface Props {
  rows: Summary[] | null;
  error: string | null;
  selected: number;
  onSelect: (i: number) => void;
  onOpen: (id: string) => void;
  onRetry: () => void;
  demo?: boolean;
}

type Filter = "all" | "AUTO_APPROVED" | "APPROVED";
const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "AUTO_APPROVED", label: "Auto-approved" },
  { id: "APPROVED", label: "Approved by you" },
];

export function Ledger({ rows, error, selected, onSelect, onOpen, onRetry, demo }: Props) {
  const reduce = useReducedMotion();
  const [filter, setFilter] = useState<Filter>("all");
  const shown = rows?.filter((r) => filter === "all" || r.status === filter) ?? null;
  const posted = shown?.reduce((s, r) => s + (r.total ?? 0), 0) ?? 0;

  return (
    <section className="view" aria-labelledby="ledger-title">
      <header className="view-head">
        <div>
          <h1 id="ledger-title">
            {shown === null && !error
              ? "Opening the ledger…"
              : shown?.length === 0
                ? "The ledger is empty."
                : `${plural(shown?.length ?? 0, "receipt")} posted, ${rp(posted)} in total${demo ? " (demo data)" : ""}.`}
          </h1>
          <p className="lede">
            Receipts get here two ways: every check passed (<Term tip="Auto-approved: every accounting check passed and the reader was sure of each amount, so no person needed to look.">auto-approved</Term>),
            or you fixed and approved them.
          </p>
        </div>
        <div className="head-actions ledger-actions">
        <a className="btn" href={ledgerCsvUrl} download="ledger.csv">
          Download CSV
        </a>
        <div className="segmented" role="group" aria-label="Show">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              className={filter === f.id ? "seg on" : "seg"}
              aria-pressed={filter === f.id}
              onClick={() => {
                setFilter(f.id);
                onSelect(0);
              }}
            >
              {f.label}
            </button>
          ))}
        </div>
        </div>
      </header>

      {error ? (
        <ErrorState message={error} onRetry={onRetry} />
      ) : shown === null ? (
        <div className="table-skel" aria-hidden="true">
          {[0, 1, 2, 3].map((i) => (
            <div className="skel-row" key={i}><span className="skeleton sk-chip" /><span className="skeleton sk-thumb" /><span className="skeleton sk-line w40" /></div>
          ))}
        </div>
      ) : shown.length === 0 ? (
        <div className="state">
          <h2>Nothing posted yet</h2>
          <p>Receipts appear here once they check out on their own, or after you approve them from the inbox.</p>
        </div>
      ) : (
        <table className="table" aria-describedby="ledger-title">
          <caption className="sr-only">Posted receipts, newest first.</caption>
          <thead>
            <tr>
              <th scope="col">How it got here</th>
              <th scope="col">Receipt</th>
              <th scope="col" className="num">Total</th>
              <th scope="col" className="num">Posted</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((r, i) => (
              <motion.tr
                key={r.doc_id}
                className={i === selected ? "sel" : undefined}
                aria-current={i === selected ? "true" : undefined}
                tabIndex={i === selected ? 0 : -1}
                onClick={() => {
                  onSelect(i);
                  onOpen(r.doc_id);
                }}
                onFocus={() => onSelect(i)}
                initial={reduce || i > 11 ? false : { opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.3, delay: Math.min(i, 11) * 0.03, ease: [0.16, 1, 0.3, 1] }}
              >
                <td><StampTag status={r.status} corrected={r.corrected} at={r.updated_at} /></td>
                <td>
                  <div className="receipt-cell">
                    <Thumb id={r.doc_id} />
                    <div>
                      <div className="strong">{r.first_item ?? "No item names read"}</div>
                      <div className="sub">{rowSub(r)}</div>
                    </div>
                  </div>
                </td>
                <td className="num fig-cell">{rp(r.total)}</td>
                <td className="num sub">{relTime(r.updated_at)}</td>
              </motion.tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="tiny-note ledger-note">
        Posted so far: <strong><Count value={posted} format={rp} /></strong>
      </p>
    </section>
  );
}
