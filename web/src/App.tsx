import { AnimatePresence, LayoutGroup, motion } from "motion/react";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { plural } from "./format";
import { EMPTY_CLAIM, hasClaim, Inbox, type ClaimDraft } from "./components/Inbox";
import { Ledger } from "./components/Ledger";
import { Rail, type View } from "./components/Rail";
import { Shortcuts, Toasts, type ToastItem } from "./components/Overlays";
import { Workspace } from "./components/Workspace";
import type { Detail, Stats, Summary } from "./types";

interface Route {
  view: View;
  openId: string | null;
}

function readHash(): Route {
  const [, view, id] = window.location.hash.replace(/^#/, "").split("/");
  return { view: view === "ledger" ? "ledger" : "inbox", openId: id ? decodeURIComponent(id) : null };
}

const msg = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");

const gapSize = (r: Summary) => (r.claim_gap ? Math.abs(r.claim_gap) : 0);

/** Held claims that are furthest off come first; everything else keeps the server's order. */
const byClaimGap = (rows: Summary[]) => [...rows].sort((a, b) => gapSize(b) - gapSize(a));

export default function App() {
  const [route, setRoute] = useState<Route>(readHash);
  const [stats, setStats] = useState<Stats | null>(null);
  const [held, setHeld] = useState<Summary[] | null>(null);
  const [ledger, setLedger] = useState<Summary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sel, setSel] = useState({ inbox: 0, ledger: 0 });
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [helpOpen, setHelpOpen] = useState(false);
  /** Claim details for the next upload; all blank when it isn't a claim. */
  const [claim, setClaim] = useState<ClaimDraft>(EMPTY_CLAIM);
  const approveRef = useRef<(() => void) | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const toastId = useRef(0);

  const notify = useCallback((text: string) => {
    const id = ++toastId.current;
    setToasts((t) => [...t.slice(-2), { id, text }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 5200);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [s, h, l] = await Promise.all([api.stats(), api.held(), api.ledger()]);
      setStats(s);
      setHeld(byClaimGap(h));
      setLedger(l);
      setError(null);
    } catch (e) {
      setError(msg(e));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Hash routing: back/forward and deep links work.
  useEffect(() => {
    const on = () => setRoute(readHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const go = useCallback((r: Route) => {
    window.location.hash = `/${r.view}${r.openId ? `/${encodeURIComponent(r.openId)}` : ""}`;
  }, []);

  const list = route.view === "inbox" ? held : ledger;
  const rows = list ?? [];

  const open = useCallback((id: string) => go({ view: route.view, openId: id }), [go, route.view]);
  const back = useCallback(() => go({ view: route.view, openId: null }), [go, route.view]);
  const neighbour = useCallback(
    (dir: 1 | -1) => {
      if (!route.openId) return;
      const i = rows.findIndex((r) => r.doc_id === route.openId);
      const next = rows[i + dir];
      if (next) go({ view: route.view, openId: next.doc_id });
      else notify(dir === 1 ? "That's the last one in the list." : "That's the first one in the list.");
    },
    [rows, route, go, notify],
  );

  const approved = useCallback(
    async (d: Detail) => {
      const before = held ?? [];
      const idx = before.findIndex((r) => r.doc_id === d.doc_id);
      const next = before[idx + 1] ?? before.find((r) => r.doc_id !== d.doc_id);
      await refresh();
      const left = before.length - 1;
      if (next) {
        notify(`Stamped. ${plural(left, "receipt")} still held.`);
        go({ view: "inbox", openId: next.doc_id });
      } else {
        notify("Stamped. That was the last held receipt.");
        go({ view: "inbox", openId: null });
      }
    },
    [held, refresh, notify, go],
  );

  const upload = useCallback(
    async (files: FileList | null) => {
      if (!files || files.length === 0) return;
      let added = 0;
      let dup = 0;
      // A claim belongs to one receipt; the picker allows only one file while claim details are typed.
      const c = files.length === 1 && hasClaim(claim) ? claim : null;
      for (const f of Array.from(files)) {
        try {
          const r = await api.upload(f, c?.claimed, c ?? undefined);
          if (r.duplicate) dup += 1;
          else added += 1;
        } catch (e) {
          notify(`${f.name}: ${msg(e)}`);
        }
      }
      if (added && c) setClaim(EMPTY_CLAIM);
      if (added || dup)
        notify(
          [added && `${plural(added, "receipt")} added`, dup && `${plural(dup, "duplicate")} skipped`]
            .filter(Boolean)
            .join(", ") + ".",
        );
      await refresh();
    },
    [claim, notify, refresh],
  );

  const askUpload = useCallback(() => {
    if (stats && !stats.can_process_uploads) {
      notify("Adding receipts needs the reading model, which isn't loaded on this server. Start it with KIE_MODEL_DIR set.");
      return;
    }
    fileInput.current?.click();
  }, [stats, notify]);

  // Keyboard: lists, open receipt, approve, help.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      const typing = !!t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT");
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter" && route.openId) {
        e.preventDefault();
        approveRef.current?.();
        return;
      }
      if (e.key === "Escape") {
        if (helpOpen) setHelpOpen(false);
        else if (route.openId) back();
        return;
      }
      if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "?") return setHelpOpen((o) => !o);
      if (route.openId) {
        if (e.key === "]") neighbour(1);
        if (e.key === "[") neighbour(-1);
        return;
      }
      if (e.key === "1") return go({ view: "inbox", openId: null });
      if (e.key === "2") return go({ view: "ledger", openId: null });
      const i = sel[route.view];
      if (e.key === "j" || e.key === "ArrowDown") {
        e.preventDefault();
        setSel((s) => ({ ...s, [route.view]: Math.min(i + 1, Math.max(rows.length - 1, 0)) }));
      } else if (e.key === "k" || e.key === "ArrowUp") {
        e.preventDefault();
        setSel((s) => ({ ...s, [route.view]: Math.max(i - 1, 0) }));
      } else if (e.key === "Enter" && rows[i] && !(t && t.tagName === "BUTTON")) {
        open(rows[i].doc_id);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [route, rows, sel, helpOpen, back, neighbour, open, go]);

  // Keep the selected row in view; when a receipt closes, hand focus back to its row.
  const wasOpen = useRef(false);
  useEffect(() => {
    if (route.openId) {
      wasOpen.current = true;
      return;
    }
    const el = document.querySelector<HTMLElement>("tbody tr.sel");
    el?.scrollIntoView({ block: "nearest" });
    if (wasOpen.current) {
      wasOpen.current = false;
      window.setTimeout(() => el?.focus({ preventScroll: true }), 60);
    }
  }, [sel, route]);

  // While a receipt is open, the list underneath is out of reach for keyboard and screen readers.
  const behind = route.openId ? ({ inert: "" } as Record<string, string>) : {};

  const registerApprove = useCallback((fn: (() => void) | null) => {
    approveRef.current = fn;
  }, []);

  return (
    <LayoutGroup>
      <svg width="0" height="0" aria-hidden="true" style={{ position: "absolute" }} focusable="false">
        <filter id="ink-rough" x="-6%" y="-12%" width="112%" height="124%">
          <feTurbulence type="fractalNoise" baseFrequency="0.05" numOctaves="2" seed="4" result="warp" />
          <feDisplacementMap in="SourceGraphic" in2="warp" scale="1.5" />
        </filter>
      </svg>
      <a className="skip" href="#main">Skip to the list</a>
      <div className="shell">
        <Rail
          view={route.view}
          stats={stats}
          onView={(v) => go({ view: v, openId: null })}
          onShortcuts={() => setHelpOpen((o) => !o)}
          shortcutsOpen={helpOpen}
        />
        <main id="main" className="main" tabIndex={-1}>
          {stats?.demo_data && (
            <p className="demo-banner" role="note">
              <strong>Demo data.</strong> Some totals were altered on purpose, so nothing on this
              screen is a result.
            </p>
          )}
          <div className="base-view" {...behind}>
          {route.view === "inbox" ? (
            <Inbox
              rows={held}
              error={error}
              stats={stats}
              selected={sel.inbox}
              onSelect={(i) => setSel((s) => ({ ...s, inbox: i }))}
              onOpen={open}
              onRetry={refresh}
              onUpload={askUpload}
              claim={claim}
              onClaim={setClaim}
            />
          ) : (
            <Ledger
              rows={ledger}
              error={error}
              selected={sel.ledger}
              onSelect={(i) => setSel((s) => ({ ...s, ledger: i }))}
              onOpen={open}
              onRetry={refresh}
              demo={!!stats?.demo_data}
            />
          )}
          </div>
          <AnimatePresence>
            {route.openId && (
              <motion.div
                className="ws-shell"
                key="ws"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.2 }}
              >
                <Workspace
                  key={route.openId}
                  id={route.openId}
                  onApproved={approved}
                  onBack={back}
                  onNeighbour={neighbour}
                  registerApprove={registerApprove}
                  notify={notify}
                />
              </motion.div>
            )}
          </AnimatePresence>
        </main>
      </div>
      <Shortcuts open={helpOpen} onClose={() => setHelpOpen(false)} />
      <Toasts items={toasts} />
      <input
        ref={fileInput}
        type="file"
        accept="image/*"
        multiple={!hasClaim(claim)}
        hidden
        onChange={(e) => {
          void upload(e.target.files);
          e.target.value = "";
        }}
      />
    </LayoutGroup>
  );
}
