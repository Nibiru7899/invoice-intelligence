import { motion, useReducedMotion } from "motion/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { entityField, firstSuggestion } from "../fields";
import { ArrowDown, ArrowLeft, ArrowUp, ReturnKey } from "./Icons";
import { rp, relTime } from "../format";
import type { CheckResponse, Detail, Explanation, Gate, Receipt } from "../types";
import { PhotoPane, type Hover } from "./PhotoPane";
import { Stamp, stampDate } from "./Stamp";
import { StatusLabel } from "./StatusMark";
import { Tape } from "./Tape";

interface Props {
  id: string;
  /** Called after the stamp lands. */
  onApproved: (d: Detail) => void;
  onBack: () => void;
  onNeighbour: (dir: 1 | -1) => void;
  registerApprove: (fn: (() => void) | null) => void;
  notify: (msg: string) => void;
}

const same = (a: Receipt, b: Receipt) => JSON.stringify(a) === JSON.stringify(b);

export function Workspace({ id, onApproved, onBack, onNeighbour, registerApprove, notify }: Props) {
  const reduce = useReducedMotion();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [draft, setDraft] = useState<Receipt | null>(null);
  const [live, setLive] = useState<CheckResponse | null>(null);
  const [checkError, setCheckError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [hover, setHover] = useState<Hover | null>(null);
  const [busy, setBusy] = useState(false);
  const [stamped, setStamped] = useState<Detail | null>(null);
  const [tries, setTries] = useState(0);
  const seq = useRef(0);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    let cancelled = false;
    setDetail(null);
    setDraft(null);
    setLive(null);
    setStamped(null);
    setLoadError(null);
    api
      .receipt(id)
      .then((d) => {
        if (cancelled) return;
        setDetail(d);
        setDraft(d.receipt);
      })
      .catch((e: unknown) => !cancelled && setLoadError(e instanceof ApiError ? e.message : "Couldn't load this receipt."));
    return () => {
      cancelled = true;
    };
  }, [id, tries]);

  // Move keyboard and screen-reader focus into the receipt once it has loaded.
  useEffect(() => {
    if (detail) heading.current?.focus({ preventScroll: true });
  }, [detail?.doc_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const readOnly = detail !== null && detail.status !== "NEEDS_REVIEW";
  const edited = detail !== null && draft !== null && !same(draft, detail.receipt);

  // Re-run the gate shortly after each edit. The server does the maths; the page only shows it.
  useEffect(() => {
    if (!detail || !draft || readOnly) return;
    if (!edited) {
      setLive(null);
      setCheckError(null);
      return;
    }
    const mine = ++seq.current;
    setChecking(true);
    const t = window.setTimeout(() => {
      api
        .check(id, draft)
        .then((r) => {
          if (mine !== seq.current) return;
          setLive(r);
          setCheckError(null);
        })
        .catch(() => mine === seq.current && setCheckError("Couldn't re-check just now. Your edits are kept."))
        .finally(() => mine === seq.current && setChecking(false));
    }, 320);
    return () => window.clearTimeout(t);
  }, [draft, detail, edited, id, readOnly]);

  const gate: Gate | null = live?.gate ?? detail?.gate ?? null;
  const explanations: Explanation[] = useMemo(
    () => live?.explanations ?? detail?.explanations ?? [],
    [live, detail],
  );
  const flagged = useMemo(() => new Set(explanations.flatMap((e) => e.fields)), [explanations]);
  const stillFailing = explanations.length > 0;
  // The arithmetic itself fails (as opposed to a hold for low confidence or a truncated read).
  const mathFails = explanations.some((e) => e.code !== "LOW_CONFIDENCE" && e.code !== "TRUNCATED");
  const claimOnly = mathFails && explanations.every((e) => e.code === "C6" || e.code === "LOW_CONFIDENCE" || e.code === "TRUNCATED");

  const approve = useCallback(async () => {
    if (!detail || !draft || readOnly || busy || stamped) return;
    setBusy(true);
    try {
      const done = await api.approve(id, draft);
      setStamped(done);
      window.setTimeout(() => onApproved(done), reduce ? 700 : 1500);
    } catch (e) {
      notify(e instanceof ApiError ? e.message : "Couldn't approve this receipt. Try again.");
      setBusy(false);
    }
  }, [detail, draft, readOnly, busy, stamped, id, onApproved, notify, reduce]);

  // U applies the first suggested figure, so fix then Ctrl+Enter needs no mouse.
  useEffect(() => {
    if (readOnly || !draft) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      const typing = !!t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA");
      if (typing || e.ctrlKey || e.metaKey || e.altKey || e.key.toLowerCase() !== "u") return;
      const s = firstSuggestion(explanations, draft);
      if (s) {
        e.preventDefault();
        setDraft({ ...draft, [s.field]: s.value });
        notify(`Used ${rp(s.value)} for the ${s.field === "claimed" ? "claimed amount" : s.field}.`);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [readOnly, draft, explanations, notify]);

  useEffect(() => {
    registerApprove(readOnly ? null : approve);
    return () => registerApprove(null);
  }, [approve, readOnly, registerApprove]);

  if (loadError)
    return (
      <div className="state" role="alert">
        <h2>Couldn't open this receipt</h2>
        <p>{loadError}</p>
        <div className="state-actions">
          <button className="btn" onClick={() => setTries((n) => n + 1)}>Try again</button>
          <button className="btn btn-quiet" onClick={onBack}>Back to the list</button>
        </div>
      </div>
    );

  if (!detail || !draft || !gate)
    return (
      <div className="workspace workspace-loading" aria-busy="true" aria-live="polite">
        <div className="photo"><div className="photo-stage"><div className="photo-loading" /></div></div>
        <div className="panel"><div className="skeleton sk-line w60" /><div className="skeleton sk-line w90" /><div className="skeleton sk-line w75" /></div>
        <span className="sr-only">Opening the receipt…</span>
      </div>
    );

  const entities = detail.entities;
  const date = stampDate(detail.updated_at ? new Date(detail.updated_at) : new Date());

  return (
    <motion.div
      className="workspace"
      initial={reduce ? false : { opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.22 }}
    >
      <motion.div
        className={stamped ? "photo-frame thud" : "photo-frame"}
        layoutId={reduce ? undefined : `photo-${id}`}
        animate={stamped && !reduce ? { y: [0, 5, -1, 0] } : { y: 0 }}
        transition={{ duration: 0.34, delay: 0.2 }}
      >
        <PhotoPane id={id} entities={entities} flagged={flagged} hover={hover}>
          {(stamped || readOnly) && (
            <div className="stamp-spot">
              <Stamp date={stamped ? stampDate() : date} label={detail.corrected ? "FIXED + APPROVED" : "APPROVED"} />
            </div>
          )}
        </PhotoPane>
      </motion.div>

      <div className="panel">
        <header className="panel-head">
          <button className="btn btn-quiet back" onClick={onBack}>
            <ArrowLeft /> Back <kbd>Esc</kbd>
          </button>
          <div className="panel-id">
            <h1 className="sr-only" tabIndex={-1} ref={heading}>
              Receipt {id.slice(0, 8)}, {detail.status === "NEEDS_REVIEW" ? "held for review" : "in the ledger"}
            </h1>
            <StatusLabel status={detail.status} corrected={detail.corrected} />
            <span className="sub">
              Receipt {id.slice(0, 8)} · added {relTime(detail.created_at)}
              {detail.submitter && ` · claimed by ${detail.submitter}`}
              {detail.purpose && ` · for ${detail.purpose}`}
            </span>
          </div>
        </header>

        {stamped && (
          <p className="sr-only" role="status">
            Receipt approved and stamped.
          </p>
        )}
        <div className="verdict" aria-live="polite" aria-atomic="false">
          {stillFailing ? (
            <motion.div
              key={explanations.map((e) => e.code).join()}
              className="why"
              initial={reduce ? false : { opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
            >
              <p className="why-head">{explanations[0].headline}</p>
              {explanations[0].difference !== null && explanations[0].difference !== 0 && (
                <p className="why-diff">
                  Off by <strong>{rp(Math.abs(explanations[0].difference))}</strong>
                  {explanations[0].code === "C6"
                    ? explanations[0].difference < 0
                      ? " (the claim is less than the receipt)"
                      : " (the claim is more than the receipt)"
                    : explanations[0].difference < 0
                      ? " (printed figure is too low)"
                      : " (printed figure is too high)"}
                </p>
              )}
              <p className="why-hint">{explanations[0].hint}</p>
              {explanations.length > 1 && (
                <ul className="why-more" aria-label="Other things that don't add up">
                  {explanations.slice(1).map((e, i) => (
                    <li key={e.code + i}>{e.headline}</li>
                  ))}
                </ul>
              )}
            </motion.div>
          ) : (
            <motion.div
              key="clear"
              className="why why-clear"
              initial={reduce ? false : { opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
            >
              <p className="why-head">
                {readOnly
                  ? "This receipt is in the ledger."
                  : edited
                    ? "It adds up now."
                    : "Everything adds up."}
              </p>
              {!readOnly && <p className="why-hint">Approve it when you've compared it with the photo.</p>}
            </motion.div>
          )}
          {checking && <p className="why-hint soft" role="status">Checking again…</p>}
          {checkError && (
            <p className="why-hint err" role="alert">
              {checkError}
            </p>
          )}
        </div>

        <div className="tape-scroll">
          <div className="tape-shadow">
            <Tape
              draft={draft}
              gate={gate}
              explanations={explanations}
              readOnly={readOnly}
              showClaimed={detail.receipt.claimed != null || draft.claimed != null}
              onChange={setDraft}
              onHover={setHover}
            />
          </div>
          {entities.length > 0 && (
            <p className="tiny-note">
              {entities.filter((e) => entityField(e)).length} figures were read from the photo; hover a
              line to see where.
            </p>
          )}
        </div>

        {!readOnly && (
          <footer className="actions">
            {edited && (
              <button className="link" onClick={() => setDraft(detail.receipt)}>Undo my edits</button>
            )}
            <div className="actions-right">
              {mathFails && !busy && (
                <p className="caution">
                  {claimOnly
                    ? "The claim still doesn't match the receipt. Approving pays the claimed amount."
                    : "This still doesn't add up. Approving puts it in the ledger as it is."}
                </p>
              )}
              <div className="nav-pair">
                <button className="btn btn-quiet" onClick={() => onNeighbour(-1)} aria-label="Previous held receipt"><ArrowUp /> <kbd>[</kbd></button>
                <button className="btn btn-quiet" onClick={() => onNeighbour(1)} aria-label="Next held receipt"><ArrowDown /> <kbd>]</kbd></button>
              </div>
              <button className={mathFails ? "btn btn-primary btn-warn" : "btn btn-primary"} onClick={approve} disabled={busy}>
                {busy ? "Stamping…" : mathFails ? "Approve anyway" : "Approve and stamp"}
                {!busy && (
                  <kbd aria-label="Control plus Enter">Ctrl <ReturnKey /></kbd>
                )}
              </button>
            </div>
          </footer>
        )}
      </div>
    </motion.div>
  );
}
