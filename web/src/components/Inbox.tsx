import { motion, useReducedMotion } from "motion/react";
import { useId } from "react";
import { imageUrl } from "../api";
import { num, parseTyped, plural, relTime, rp } from "../format";
import type { Stats, Summary } from "../types";
import { ReturnKey } from "./Icons";
import { StampTag } from "./StampTag";
import { Term } from "./Term";

export interface ListProps {
  rows: Summary[] | null;
  error: string | null;
  stats: Stats | null;
  selected: number;
  onSelect: (i: number) => void;
  onOpen: (id: string) => void;
  onRetry: () => void;
  onUpload: () => void;
  /** Claim details that travel with the next upload. */
  claim: ClaimDraft;
  onClaim: (next: ClaimDraft) => void;
}

/** What the person typed about the next upload. `claimed` is whole rupiah. */
export interface ClaimDraft {
  claimed: number | null;
  submitter: string;
  purpose: string;
}

export const EMPTY_CLAIM: ClaimDraft = { claimed: null, submitter: "", purpose: "" };

export const hasClaim = (c: ClaimDraft) =>
  c.claimed !== null || c.submitter.trim() !== "" || c.purpose.trim() !== "";

/** The optional claim details and the upload button, in one bar under the header. */
function ClaimForm({ value, onChange, onSubmit }: { value: ClaimDraft; onChange: (v: ClaimDraft) => void; onSubmit: () => void }) {
  const id = useId();
  const help = `${id}-help`;
  return (
    <form
      className="claim-form"
      aria-labelledby={`${id}-title`}
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
    >
      <h2 id={`${id}-title`} className="claim-title">
        Expense claim details <span className="claim-optional">(optional)</span>
      </h2>
      <div className="claim-field">
        <label className="claim-label" htmlFor={`${id}-who`}>Who is claiming?</label>
        <div className="claim-box">
          <input
            id={`${id}-who`}
            autoComplete="off"
            aria-describedby={help}
            placeholder="Name or employee ID"
            value={value.submitter}
            onChange={(e) => onChange({ ...value, submitter: e.target.value })}
          />
        </div>
      </div>
      <div className="claim-field">
        <label className="claim-label" htmlFor={`${id}-why`}>What was it for?</label>
        <div className="claim-box">
          <input
            id={`${id}-why`}
            autoComplete="off"
            aria-describedby={help}
            placeholder="For example, client lunch"
            value={value.purpose}
            onChange={(e) => onChange({ ...value, purpose: e.target.value })}
          />
        </div>
      </div>
      <div className="claim-field">
        <label className="claim-label" htmlFor={`${id}-amt`}>Amount claimed (Rp)</label>
        <div className="claim-box claim-box-money">
          <span className="rp" aria-hidden="true">Rp</span>
          <input
            id={`${id}-amt`}
            inputMode="numeric"
            autoComplete="off"
            aria-describedby={help}
            value={num(value.claimed)}
            onChange={(e) => onChange({ ...value, claimed: parseTyped(e.target.value) })}
          />
        </div>
      </div>
      <button type="submit" className="btn claim-submit">
        {hasClaim(value) ? "Add receipt" : "Add receipts"}
      </button>
      <p className="claim-help" id={help}>
        Leave blank if this isn't an expense claim. A claim goes with one receipt photo.
      </p>
    </form>
  );
}

/** "3 items · claimed by Budi" */
export const rowSub = (r: Summary) =>
  `${r.item_count === 0 ? "No items" : plural(r.item_count, "item")}${r.submitter ? ` · claimed by ${r.submitter}` : ""}`;

export function Thumb({ id, layout = true }: { id: string; layout?: boolean }) {
  const reduce = useReducedMotion();
  return (
    <motion.div className="thumb" layoutId={layout && !reduce ? `photo-${id}` : undefined}>
      <img src={imageUrl(id, 160)} alt="" loading="lazy" draggable={false} />
    </motion.div>
  );
}

function Skeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="table-skel" aria-hidden="true">
      {Array.from({ length: rows }, (_, i) => (
        <div className="skel-row" key={i} style={{ animationDelay: `${i * 70}ms` }}>
          <span className="skeleton sk-chip" />
          <span className="skeleton sk-thumb" />
          <span className="skeleton sk-line w40" />
          <span className="skeleton sk-line w20" />
        </div>
      ))}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="state" role="alert">
      <h2>Couldn't load your receipts</h2>
      <p>{message}</p>
      <div className="state-actions">
        <button className="btn" onClick={onRetry}>Try again</button>
      </div>
    </div>
  );
}

export function Inbox({ rows, error, stats, selected, onSelect, onOpen, onRetry, onUpload, claim, onClaim }: ListProps) {
  const reduce = useReducedMotion();
  const held = rows?.length ?? stats?.held ?? 0;
  const first = rows?.[0];

  return (
    <section className="view" aria-labelledby="inbox-title">
      <header className="view-head">
        <div>
          <h1 id="inbox-title">
            {rows === null && !error
              ? "Looking for held receipts…"
              : held === 0
                ? "Nothing is waiting for you."
                : `${plural(held, "receipt")} ${held === 1 ? "is" : "are"} held for you.`}
          </h1>
          {stats && (
            <p className="lede">
              {plural(stats.in_ledger, "receipt")} {stats.in_ledger === 1 ? "is" : "are"} in the ledger
              {stats.auto_approval_rate !== null && !stats.demo_data && (
                <>
                  {" "}
                  — <Term tip="Auto-approval rate: the share of receipts filed with no human touch because every check passed.">
                    {Math.round(stats.auto_approval_rate * 100)}% auto-approved
                  </Term>
                </>
              )}
              {stats.corrections_saved > 0 && (
                <>
                  ,{" "}
                  <Term tip="Every number you fix is saved as a new labelled example, so the reader can learn from it later.">
                    {plural(stats.corrections_saved, "fix")} saved for training
                  </Term>
                </>
              )}
              .
            </p>
          )}
        </div>
        <div className="head-actions">
          <button className="btn btn-primary" disabled={!first} onClick={() => first && onOpen(first.doc_id)}>
            Open next held receipt <kbd aria-label="Enter"><ReturnKey /></kbd>
          </button>
        </div>
      </header>

      <ClaimForm value={claim} onChange={onClaim} onSubmit={onUpload} />

      {error ? (
        <ErrorState message={error} onRetry={onRetry} />
      ) : rows === null ? (
        <Skeleton />
      ) : rows.length === 0 ? (
        <div className="state">
          <h2>All clear</h2>
          <p>Every receipt so far has checked out. Add more, and any that don't will wait for you here.</p>
          <div className="state-actions">
            <button className="btn btn-primary" onClick={onUpload}>Add receipts</button>
          </div>
        </div>
      ) : (
        <table className="table" aria-describedby="inbox-title">
          <caption className="sr-only">Held receipts. Use J and K to move, Enter to open.</caption>
          <thead>
            <tr>
              <th scope="col">Status</th>
              <th scope="col">Receipt</th>
              <th scope="col" className="num">Total</th>
              <th scope="col">What doesn't add up</th>
              <th scope="col" className="num">Added</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => {
              const why = r.explanations[0];
              return (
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
                  initial={reduce || i > 11 ? false : { opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.35, delay: Math.min(i, 11) * 0.04, ease: [0.16, 1, 0.3, 1] }}
                >
                  <td><StampTag status={r.status} /></td>
                  <td>
                    <div className="receipt-cell">
                      <Thumb id={r.doc_id} />
                      <div>
                        <div className="strong">{r.first_item ?? "No item names read"}</div>
                        <div className="sub">{rowSub(r)}</div>
                      </div>
                    </div>
                  </td>
                  <td className="num fig-cell">
                    {rp(r.total)}
                    {r.claim_gap !== null && r.claim_gap !== 0 && (
                      <div className="claim-gap">Claim off by {rp(Math.abs(r.claim_gap))}</div>
                    )}
                  </td>
                  <td className="why-cell">
                    {why ? (
                      <>
                        <span>{why.headline}</span>
                        {r.explanations.length > 1 && (
                          <span className="sub"> and {r.explanations.length - 1} more</span>
                        )}
                      </>
                    ) : (
                      <span className="sub">—</span>
                    )}
                  </td>
                  <td className="num sub">{relTime(r.created_at)}</td>
                </motion.tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}
