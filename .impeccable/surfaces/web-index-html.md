---
version: 1
slug: "web-index-html"
primary_target: "web/index.html"
related_targets: []
---

# Surface: review app (web/), Operate mode

Audience and job: solo bookkeeper clears the held-receipt queue by keyboard, fixing the flagged number and approving; finance lead reads the ledger counts. Primary task per screen: Inbox = open the next held receipt; Receipt = fix and approve; Ledger = scan what was posted.
Constraints: React + TypeScript + motion; FastAPI behind it; gate rules only in src/validation; PII never logged; reduced-motion respected; WCAG AA; colour never the only carrier of state.
Unresolved: none.

## Direction contract

THESIS: The gate's arithmetic is the visible spine of the product. A held receipt shows its adding-machine tape with the failing line struck through and the difference written in the margin in plain words; approving presses a rubber stamp onto the receipt. Refuses the category default: a card grid of KPI tiles over a data table.

OWN-WORLD: Cool paper ground (#F2F4F7, never cream), near-black ink, one committed stamp-pad violet-blue carrying the shell rail, selection and the stamp; vermillion-orange (Okabe-Ito) only for a failed check; sky blue only for information. State is shape before hue: solid filled stamp = in ledger, dashed outline = held for review, double outline = fixed by a person. Archivo (variable, width axis) for UI and expanded caps for stamp lettering; tabular figures everywhere money appears; Rp with thousands separators.

STORY: Bookkeeper opens the app and sees how many receipts are held and, for each, the reason in words. They press Enter, see the photo with the offending number boxed and the tape beside it showing "Items add up to 52,000 but the total says 25,000", type the right figure, watch the tape re-foot live, press Ctrl+Enter, and the stamp lands. The ledger lists stamped receipts; the finance lead reads the counts.

FIRST VIEWPORT: 1440x900. Left rail 232px in stamp violet: wordmark, nav (Inbox with held count, Ledger), shortcut hint at the foot. Main area: a quiet header line with today's three counts as plain sentences (not tiles), then the Inbox table: status mark, thumbnail, first item name, total in Rp, reason in plain words, age. The first held row is focused; the primary action "Open next held receipt" (Enter) sits top right. Signature moment lives in the Receipt workspace: photo left with box overlay linked to tape lines right.

FORM: operate-mode candidate 6 of my own grounded list (Indonesian rubber stamp ritual), with one raise from the emission-line-rail challenger (state carried by line form not hue). Seed key c0b77b91.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
