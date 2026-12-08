import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useId } from "react";
import { CHECK_FIELDS, GROUP_OF, firstSuggestion, suggestionFor } from "../fields";
import { num, parseTyped, rp } from "../format";
import type { Explanation, Gate, LineItem, MoneyField, Receipt } from "../types";
import type { Hover } from "./PhotoPane";
import { Count } from "./Count";
import { Close } from "./Icons";

type RowState = "ok" | "bad" | "unsure" | "idle";

// Holds that are about the reader's confidence, not about the arithmetic.
const isSoft = (code: string) => code === "LOW_CONFIDENCE" || code === "TRUNCATED";

interface Props {
  draft: Receipt;
  gate: Gate;
  explanations: Explanation[];
  readOnly: boolean;
  /** Show the "Claimed" row (this receipt is, or was, an expense claim). */
  showClaimed: boolean;
  onChange: (next: Receipt) => void;
  onHover: (h: Hover | null) => void;
}

type TapeField = MoneyField | "claimed";

/** A drawn tick: the auditor's "agreed" mark, drawn on when a figure checks out. */
function Tick() {
  const reduce = useReducedMotion();
  return (
    <svg className="tick" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <motion.path
        d="M4 10.5l4 4 8-9"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        pathLength={1}
        strokeDasharray={1}
        initial={reduce ? false : { strokeDashoffset: 1 }}
        animate={{ strokeDashoffset: 0 }}
        transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
      />
    </svg>
  );
}

function Strike() {
  return (
    <svg className="strike" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <path d="M4 16L16 4M5 5l10 10" stroke="currentColor" strokeWidth="2" strokeLinecap="round" opacity="0" />
      <path d="M4 15.5L16 4.5" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="10" cy="10" r="8" fill="none" stroke="currentColor" strokeWidth="1.6" strokeDasharray="3 2.4" />
    </svg>
  );
}

/** A dashed ring: "look at this", not "this is wrong". */
function Unsure() {
  return (
    <svg className="unsure" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <circle cx="10" cy="10" r="7.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeDasharray="3.2 2.4" />
      <circle cx="10" cy="10" r="1.6" fill="currentColor" />
    </svg>
  );
}

function Mark({ state }: { state: RowState }) {
  if (state === "ok") return <span className="rowmark ok" title="Checked: this adds up"><Tick /></span>;
  if (state === "bad") return <span className="rowmark bad" title="This figure is part of what doesn't add up"><Strike /></span>;
  if (state === "unsure") return <span className="rowmark unsure" title="The reader wasn't sure of this one: compare it with the photo"><Unsure /></span>;
  return <span className="rowmark" aria-hidden="true" />;
}

const SR = ({ children }: { children: string }) => <span className="sr-only">{children}</span>;

function MoneyInput({
  value,
  label,
  disabled,
  onChange,
  bad,
  id,
}: {
  value: number | null;
  label: string;
  disabled: boolean;
  onChange: (v: number | null) => void;
  bad?: boolean;
  id?: string;
}) {
  return (
    <input
      id={id}
      className={`fig${bad ? " fig-bad" : ""}`}
      inputMode="numeric"
      aria-label={label}
      aria-invalid={bad || undefined}
      value={num(value)}
      disabled={disabled}
      placeholder="—"
      onChange={(e) => onChange(parseTyped(e.target.value))}
      onFocus={(e) => e.currentTarget.select()}
    />
  );
}

export function Tape({ draft, gate, explanations, readOnly, showClaimed, onChange, onHover }: Props) {
  const reduce = useReducedMotion();
  const uid = useId();
  const failedGroups = new Set(explanations.filter((e) => !isSoft(e.code)).flatMap((e) => e.fields));
  const unsureGroups = new Set(explanations.filter((e) => isSoft(e.code)).flatMap((e) => e.fields));
  const okGroups = new Set(
    gate.checks
      .filter((c) => c.status === "pass")
      .flatMap((c) => CHECK_FIELDS[c.name] ?? []),
  );
  const stateOf = (group: string): RowState =>
    failedGroups.has(group)
      ? "bad"
      : unsureGroups.has(group)
        ? "unsure"
        : okGroups.has(group)
          ? "ok"
          : "idle";

  const itemsSum = draft.items.reduce((s, i) => s + (i.price ?? 0), 0);
  const set = <K extends keyof Receipt>(k: K, v: Receipt[K]) => onChange({ ...draft, [k]: v });
  const setItem = (i: number, patch: Partial<LineItem>) =>
    set(
      "items",
      draft.items.map((it, j) => (j === i ? { ...it, ...patch } : it)),
    );

  const first = firstSuggestion(explanations, draft);

  const summaryRows: { field: MoneyField; label: string; always?: boolean }[] = [
    { field: "subtotal", label: "Subtotal", always: true },
    { field: "discount", label: "Discount" },
    { field: "service", label: "Service charge" },
    { field: "othersvc", label: "Other service charge" },
    { field: "tax", label: "Tax" },
    { field: "total", label: "Total", always: true },
  ];
  const payRows: { field: MoneyField; label: string }[] = [
    { field: "cash", label: "Cash" },
    { field: "change", label: "Change" },
    { field: "card", label: "Card" },
    { field: "emoney", label: "E-money" },
  ];

  const renderRow = (field: TapeField, label: string) => {
    const group = GROUP_OF[field];
    const state = stateOf(group);
    const sug = suggestionFor(explanations, group);
    const value = draft[field] ?? null;
    const showSug = !readOnly && state === "bad" && sug && sug.field === field && sug.value !== value;
    return (
      <li
        key={field}
        className={`row row-${state}${field === "total" ? " row-total" : ""}`}
        onMouseEnter={() => onHover({ group, value })}
        onMouseLeave={() => onHover(null)}
        onFocusCapture={() => onHover({ group, value })}
        onBlurCapture={() => onHover(null)}
      >
        <Mark state={state} />
        <label className="row-label" htmlFor={`${uid}-${field}`}>
          {label}
        </label>
        <span className="leader" aria-hidden="true" />
        <span className="rp" aria-hidden="true">Rp</span>
        <span className="fig-wrap">
          <MoneyInput
            id={`${uid}-${field}`}
            value={value}
            label={`${label}, in rupiah`}
            disabled={readOnly}
            bad={state === "bad"}
            onChange={(v) => set(field, v)}
          />
        </span>
        <AnimatePresence initial={false}>
          {showSug && sug && (
            <motion.div
              className="suggest"
              initial={reduce ? false : { height: 0, opacity: 0 }}
              animate={{ height: "auto", opacity: 1 }}
              exit={{ height: 0, opacity: 0 }}
              transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
            >
              <span>
                {sug.field === "claimed" ? (
                  <>The receipt says <strong>{rp(sug.value)}</strong>.</>
                ) : (
                  <>The items point to <strong>{rp(sug.value)}</strong>.</>
                )}
              </span>
              <button type="button" className="btn btn-small" onClick={() => set(sug.field, sug.value)}>
                Use {rp(sug.value)}
                {first && first.field === sug.field && <kbd>U</kbd>}
              </button>
            </motion.div>
          )}
        </AnimatePresence>
      </li>
    );
  };

  const itemState = stateOf("items");

  return (
    <div className="tape" onMouseLeave={() => onHover(null)}>
      <section aria-labelledby={`${uid}-items`}>
        <h2 id={`${uid}-items`} className="tape-head">
          <Mark state={itemState} />
          Items
        </h2>
        {draft.items.length === 0 && <p className="tape-empty">No items were read from this receipt.</p>}
        <ul className="items">
          {draft.items.map((it, i) => (
            <li
              key={i}
              className="item"
              onMouseEnter={() => onHover({ group: "items", value: it.price })}
              onMouseLeave={() => onHover(null)}
              onFocusCapture={() => onHover({ group: "items", value: it.price })}
              onBlurCapture={() => onHover(null)}
            >
              <input
                className="qty"
                inputMode="numeric"
                aria-label={`Item ${i + 1} quantity`}
                value={it.cnt ?? ""}
                disabled={readOnly}
                placeholder="1"
                onChange={(e) => setItem(i, { cnt: parseTyped(e.target.value) })}
                onFocus={(e) => e.currentTarget.select()}
              />
              <span className="times" aria-hidden="true"><Close /></span>
              <input
                className="name"
                aria-label={`Item ${i + 1} name`}
                value={it.nm ?? ""}
                disabled={readOnly}
                placeholder="Item name"
                onChange={(e) => setItem(i, { nm: e.target.value || null })}
              />
              <span className="rp" aria-hidden="true">Rp</span>
              <MoneyInput
                value={it.price}
                label={`Item ${i + 1} price, in rupiah`}
                disabled={readOnly}
                onChange={(v) => setItem(i, { price: v })}
              />
              {!readOnly && (
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={`Remove item ${i + 1}`}
                  onClick={() => set("items", draft.items.filter((_, j) => j !== i))}
                >
                  <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
                    <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                  </svg>
                </button>
              )}
            </li>
          ))}
        </ul>
        {!readOnly && (
          <button
            type="button"
            className="link add"
            onClick={() => set("items", [...draft.items, { nm: null, cnt: 1, unitprice: null, price: null, discountprice: null, subs: [] }])}
          >
            + Add an item
          </button>
        )}
        <div className="footing" aria-live="polite">
          <span>Items add up to</span>
          <span className="leader" aria-hidden="true" />
          <strong className="footing-sum"><Count value={itemsSum} format={rp} /></strong>
        </div>
      </section>

      <section aria-labelledby={`${uid}-sum`}>
        <h2 id={`${uid}-sum`} className="sr-only">Subtotal, charges and total</h2>
        <ul className="rows">
          {summaryRows
            .filter((r) => r.always || draft[r.field] !== null || failedGroups.has(GROUP_OF[r.field]))
            .map((r) => renderRow(r.field, r.label))}
        </ul>
      </section>

      {payRows.some((r) => draft[r.field] !== null) && (
        <section aria-labelledby={`${uid}-pay`}>
          <h2 id={`${uid}-pay`} className="tape-head tape-head-quiet">Payment</h2>
          <ul className="rows">
            {payRows.filter((r) => draft[r.field] !== null).map((r) => renderRow(r.field, r.label))}
          </ul>
        </section>
      )}

      {(showClaimed || failedGroups.has("claimed")) && (
        <section aria-labelledby={`${uid}-claim`}>
          <h2 id={`${uid}-claim`} className="tape-head tape-head-quiet">Expense claim</h2>
          <ul className="rows">{renderRow("claimed", "Claimed")}</ul>
        </section>
      )}
      <p className="tape-serial" aria-hidden="true">
        No. {draft.doc_id.slice(0, 8)} · {draft.items.length} {draft.items.length === 1 ? "item" : "items"}
      </p>
      <SR>End of receipt.</SR>
    </div>
  );
}
