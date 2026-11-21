---
name: Receipt Desk
description: A rubber-stamp review desk where the gate's arithmetic is a visible adding-machine tape and approval is a stamp impression.
colors:
  paper: "#f1f3f7"
  paper-raised: "#fafbfd"
  paper-sunk: "#e5e8ef"
  tape-stock: "#fdfdfe"
  ink: "#141926"
  ink-soft: "#424a5c"
  ink-faint: "#5b6376"
  rule: "#c9cfdb"
  rule-soft: "#dde1ea"
  field-line: "#7b8396"
  stamp: "#3730a3"
  stamp-deep: "#25207a"
  stamp-wash: "#e3e1f6"
  on-rail: "#f1f3f7"
  on-rail-soft: "#c8c4f2"
  flag: "#a83f00"
  flag-line: "#d55e00"
  flag-wash: "#fbe8da"
typography:
  display:
    fontFamily: "Archivo Variable, Archivo, system-ui, sans-serif"
    fontSize: "clamp(25px, 2.5vw, 33px)"
    fontWeight: 660
    lineHeight: 1.12
    letterSpacing: "-0.012em"
    fontVariation: "'wdth' 108"
  headline:
    fontFamily: "Archivo Variable, Archivo, system-ui, sans-serif"
    fontSize: "22px"
    fontWeight: 650
    lineHeight: 1.45
    fontVariation: "'wdth' 106"
  title:
    fontFamily: "Archivo Variable, Archivo, system-ui, sans-serif"
    fontSize: "17.5px"
    fontWeight: 650
    lineHeight: 1.28
    fontVariation: "'wdth' 104"
  body:
    fontFamily: "Archivo Variable, Archivo, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 450
    lineHeight: 1.45
    fontFeature: "tabular-nums"
  label:
    fontFamily: "Archivo Variable, Archivo, system-ui, sans-serif"
    fontSize: "12.5px"
    fontWeight: 700
    lineHeight: 1.45
    letterSpacing: "0.07em"
    fontVariation: "'wdth' 108"
  stamp-lettering:
    fontFamily: "Archivo Variable, Archivo, system-ui, sans-serif"
    fontSize: "11px"
    fontWeight: 800
    lineHeight: 1.1
    letterSpacing: "0.09em"
    fontVariation: "'wdth' 118"
rounded:
  xs: "6px"
  sm: "8px"
  md: "11px"
  lg: "12px"
  xl: "16px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "10px"
  md: "16px"
  lg: "24px"
  xl: "46px"
  rail: "248px"
components:
  button:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "44px"
  button-primary:
    backgroundColor: "{colors.stamp}"
    textColor: "#ffffff"
    rounded: "{rounded.md}"
    padding: "0 16px"
    height: "44px"
  button-warn:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.flag}"
    rounded: "{rounded.md}"
    height: "44px"
  button-small:
    backgroundColor: "{colors.stamp-wash}"
    textColor: "{colors.stamp-deep}"
    rounded: "{rounded.md}"
    height: "34px"
  rail:
    backgroundColor: "{colors.stamp-deep}"
    textColor: "{colors.on-rail}"
    width: "{spacing.rail}"
  nav-item-active:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.stamp-deep}"
    rounded: "{rounded.lg}"
    height: "46px"
  table-row:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.lg}"
    padding: "12px 16px"
  table-row-selected:
    backgroundColor: "{colors.stamp-wash}"
  tape:
    backgroundColor: "{colors.tape-stock}"
    textColor: "{colors.ink}"
    padding: "30px 18px 40px"
  tape-field:
    backgroundColor: "{colors.paper-raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.xs}"
  tape-field-focus:
    backgroundColor: "{colors.stamp-wash}"
  why-callout:
    backgroundColor: "{colors.flag-wash}"
    textColor: "{colors.flag}"
    rounded: "13px"
    padding: "14px 16px"
  tooltip:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "10px"
    padding: "10px 13px"
  toast:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
    rounded: "{rounded.lg}"
    padding: "12px 18px"
  stamp-tag-held:
    textColor: "{colors.flag}"
    rounded: "7px"
  stamp-tag-auto:
    textColor: "{colors.stamp}"
    rounded: "7px"
  stamp-tag-approved:
    textColor: "{colors.stamp}"
    rounded: "7px"
---

# Design System: Receipt Desk

## Overview

**Creative North Star: "The Stamp Desk"**

Receipt Desk is a review tool for a solo bookkeeper clearing held receipts by keyboard, and it borrows its materials from the Indonesian back office: cool stock paper, an adding-machine tape, and a rubber stamp. The gate's arithmetic is the visible spine. A held receipt shows its tape with the failing figure struck through and the difference written in plain words above it. Approving presses a dated stamp onto the photo.

State is carried by shape first and hue second: a solid filled mark is posted on its own, a dashed outline is held, a double outline was fixed or approved by a person. Words always travel with the shape. The shell is a committed stamp-pad violet rail; the rest is quiet ink on cool paper. Density is operate-mode: tables of single-line rows, a two-pane workspace, 44px targets, and shortcuts shown as keycaps.

**Key Characteristics:**
- Cool blue-grey paper with a faint multiply-blended grain; never cream.
- One violet ink for the shell, selection, focus, primary action and the stamp.
- Vermillion appears only when a check has failed or a receipt is held.
- Archivo variable with the width axis doing the hierarchy work; tabular figures everywhere.
- Flat at rest; depth is paper-on-paper (tape and photo lift off a sunk ground).
- Light only; there is no dark mode.

## Colors

A cool paper ground, near-black ink, one committed violet-blue, and a single warning vermillion held in reserve.

### Primary
- **Stamp Violet** (`stamp`): selection border, focus ring, caret, links, primary button, the posted/approved status marks and the stamp itself.
- **Stamp Deep** (`stamp-deep`): the whole left rail, the active tab text, hover and pressed ink.
- **Stamp Wash** (`stamp-wash`): selected table row, focused field background, the "all clear" callout, small-button fill, active count badge.

### Tertiary (failure only)
- **Flag Text** (`flag`): vermillion text on light grounds, passes contrast; used for the difference sentence, caution copy, the HELD stamp, struck figures.
- **Flag Line** (`flag-line`, Okabe-Ito vermillion): strokes and shapes only (dashed HELD outline, overlay box, struck-figure line, warn button border). Too light for body text.
- **Flag Wash** (`flag-wash`): the "why" callout and the demo banner.

### Neutral
- **Paper** (`paper`): page ground and the active nav tab, so the tab reads as a sheet continuing into the page.
- **Paper Raised** (`paper-raised`): table rows, panel, buttons, popovers.
- **Paper Sunk** (`paper-sunk`): the ground behind the photo and tape, segmented-control track, skeleton base, hover fill.
- **Tape Stock** (`tape-stock`): the tape strip only; the lightest surface in the app.
- **Ink / Ink Soft / Ink Faint**: primary text, secondary text, tertiary text. Ink Faint is the floor for any readable caption.
- **Rule / Rule Soft**: panel borders and row hairlines. **Field Line** underlines editable fields at 3.67:1 on the raised surface (non-text contrast).
- **On Rail / On Rail Soft**: text on the violet rail.

### Named Rules
**The Failure-Only Vermillion Rule.** Vermillion marks a failed check or a held receipt and nothing else. It is never decoration, never a brand accent, never "warning" for its own sake.
**The Shape-Before-Hue Rule.** Every status is legible in greyscale: solid, dashed or double, plus words. Hue only echoes.
**The One Ink Rule.** Violet is the only chromatic ink outside failure. No second accent is shipped; there is no information-blue in the build.

## Typography

**Display, UI and stamp lettering:** Archivo Variable (via `@fontsource-variable/archivo/wdth.css`), fallback Archivo, system-ui, sans-serif.

**Character:** One family, one axis. Width (`wdth`) separates voices: 96 for the tape's narrow printout, 104-108 for headings, 112-125 for expanded stamp lettering and the wordmark. Body is weight 450 with tabular numerals set on the body, so money columns align everywhere.

### Hierarchy
- **Display** (660, `clamp(25px, 2.5vw, 33px)`, 1.12, wdth 108): the one h1 per list view, max 24ch.
- **Headline** (650, 22px, wdth 106): empty/error state titles.
- **Title** (650, 17.5px, 1.28, wdth 104): the why-callout headline; tape total label is 700 at 17px.
- **Body** (450, 15px base, 1.45): UI copy; lede 15.5px in Ink Soft capped at 64ch; state copy 16px.
- **Label** (700, 12.5px, +0.07em, uppercase, wdth 108): tape row labels and tape section heads only; table column heads are plain 12.5px/650 sentence case.
- **Stamp lettering** (800, 11px list tag / 56px full stamp, +0.09em, wdth 118-125): stamp tags, the pressed stamp, the wordmark (12.5px, +0.16em, wdth 125).
- **Figures** (600-700, 16-19px, tabular): editable money fields and the total.

### Named Rules
**The Width-Axis Rule.** Hierarchy is made with weight and `wdth`, not with a second family.
**The Struck-Capitals Rule.** Uppercase tracked type is native to the printed tape and the stamp. Keep it inside those two objects; headings and page chrome stay sentence case.
**The Plain Figures Rule.** Money is always tabular, thousands-separated Rp, right-aligned.

## Layout

A two-column shell: a fixed 248px (`--rail-w`) violet rail, then a scrolling main. List views sit in a `.view` capped at 1280px with 38px 46px 60px padding and a header row (h1 + lede left, actions right, 30px below). The Receipt workspace is a fixed overlay beside the rail: photo pane left (1.12fr), a 430-560px panel right containing why-callout, tape scroll, then a pinned action bar with the single primary action.

Spacing rhythm is small and practical: 4px, 6px, 10-12px, 14-16px, 22-26px, 38-46px; table rows are separate floating bars with 6px spacing. Breakpoints: at 1060px the workspace stacks (photo 38vh over panel); at 860px the rail becomes a top tab strip, tabs turn to top-rounded folders, the table collapses to stacked cards, and shortcut keycaps hide. Reduced motion collapses all animation to near-zero duration.

Known gap: the rail width is 248px in the build; the original brief said 232px.

## Elevation & Depth

Flat at rest, with paper-on-paper layering. The tape and photo sit on a sunk ground and lift off it with soft ambient shadows; floating UI (tooltips, toasts, shortcut sheet) carries a deeper soft shadow. The primary button has a faint inner top highlight and a violet under-glow. All shadows are soft and blurred; there are no hard offset shadows.

### Shadow Vocabulary
- **Tape lift** (`filter: drop-shadow(0 1px 1px rgba(20,25,38,.18)) drop-shadow(0 14px 14px rgba(20,25,38,.14))`): applied around the masked tape so the torn edge casts correctly.
- **Photo lift** (`0 1px 2px rgba(20,25,38,.18), 0 18px 36px -18px rgba(20,25,38,.45)`): the receipt photo.
- **Panel edge** (`-18px 0 40px -34px rgba(20,25,38,.5)`): the workspace panel against the photo.
- **Floating** (`0 12px 28px -12px`, `0 16px 34px -14px`, `0 24px 48px -20px`, all ink at .5-.7): tooltip, toast, shortcut sheet.
- **Primary glow** (`0 1px 0 rgba(255,255,255,.2) inset, 0 8px 16px -8px rgba(55,48,163,.6)`): primary button only.

### Named Rules
**The Paper-On-Paper Rule.** Lift is reserved for things that are physically sheets (tape, photo, panel) or float above the page (tip, toast, sheet). Rows and cards stay flat.

## Shapes

Soft-cornered sheets with a few deliberate silhouettes. Radii run 6px (fields, keycaps, focus), 8px (icon buttons, skeleton), 11px (buttons), 12px (rows, nav tabs, tooltips, toasts; `--radius`), 16px (photo pane), pill (count badges). The tape is the signature silhouette: a 410px-max strip, punched with a row of 18px-pitch holes along the top and torn into a zigzag along the bottom via a CSS mask. Stamps are rounded rectangles drawn with a rough-ink SVG filter; list tags are rotated -2.2deg, the full stamp lands at about -7.5deg. Line form carries meaning: solid 2px (auto-approved), dashed 2px (held), 4px double (human-approved), and a 4px double rule above the tape total versus a 1.5px solid footing rule above the items sum.

## Components

### Buttons
- **Shape:** 11px radius, 44px min height, 1px Rule border, 620 weight 14.5px; small variant 34px.
- **Default:** Paper Raised with Rule border; hover to white with Ink Faint border; active nudges down 1px; disabled at 50%.
- **Primary:** Stamp Violet fill, Stamp Deep border, white text, inner highlight and glow. One per screen (Open next held / Approve), with its keycap inside.
- **Warn:** raised fill, Flag text and Flag Line border; hover washes to Flag Wash.
- **Quiet / link / icon:** transparent with Paper Sunk hover; link is violet, underlined at 3px offset; icon button 30px.
- **Small:** Stamp Wash fill, violet border, Stamp Deep text, 34px.

### Navigation (rail)
Violet rail with a 125-wide caps wordmark, 46px tabs, keycap hints and count badges. The active tab is a Paper-colored sheet whose left corners are rounded 12px and that bleeds into the main area. A held count badge is outlined, not filled (shape carries "held"). Foot holds a shortcuts link and a demo note.

### Status mark and stamp tag
Mark (22px SVG): filled rect with check = auto-approved; double-outline with check = approved by a person; dashed rect with dash = held. The stamp tag is the list-view impression: AUTO-APPROVED / APPROVED / FIXED - APPROVED with a dated line (e.g. 21 NOV), or a dashed HELD in Flag color. Each has an aria-label in plain words.

### Table (Inbox, Ledger)
Rows are separate 12px-rounded bars on Paper Raised with Rule Soft hairlines, 46x62 thumbnails, right-aligned tabular figures, reasons in plain words. Selected row: Stamp Wash with violet border. Hover goes to white. Below 860px rows become stacked cards.

### Tape (signature)
Narrow adding-machine roll on Tape Stock at wdth 96. Items are a grid of qty x name x amount fields with a Rp prefix; editable fields are dotted-underlined (Field Line), hover to Paper Sunk, focus to Stamp Wash with a 2px violet underline. A failed figure is struck through in Flag Line with Flag text. The items sum sits under a solid rule; summary rows (subtotal, tax, service, total) have dotted leaders, a pass or fail row mark, and the total takes a 4px double rule. A suggestion line can offer the correcting figure. Serial caption at the foot, uppercase tracked.

### Why callout
Flag Wash block with a 17.5px headline, the difference as a plain sentence ("Items add up to X but the total says Y"), a hint, and secondary reasons prefixed "Also:". Becomes Stamp Wash when the receipt is clear.

### Photo pane and overlay
Photo on a sunk ground with Photo lift. SVG boxes over words: neutral hairline by default, hover in violet (3px, 14% fill), flagged in vermillion (3px, 14% fill, slow 1.9s pulse), with a small Ink label chip.

### Pressed stamp
On approve a full APPROVED stamp lands on the photo near 24% from top: scale from 2.4 and -16deg down through a small overshoot to -7.5deg, blur clearing, 0.62s, ease `cubic-bezier(.16,1,.3,1)`; reduced motion is a 0.2s fade. Violet, multiply-blended, rough-ink filter, dated "DD MON YYYY - RECEIPT DESK".

### Inputs, tooltips, states
Terms with a dotted underline reveal an Ink tooltip (300ms-free: 0.16s fade) that stays hoverable (WCAG 1.4.13 bridge) and dismissible. Loading is a shimmering skeleton in Paper Sunk (row skeletons for lists, a shimmer over the photo); empty and error states are an h2, a sentence and actions. Toasts are Ink pills centered at the bottom; the shortcut sheet is a raised 316px popover anchored to the rail. Segmented control: sunk track, raised active segment in Stamp Deep.

## Do's and Don'ts

### Do:
- **Do** carry every status with shape and words (solid / dashed / double) and let color echo it.
- **Do** keep violet (`stamp`, `stamp-deep`, `stamp-wash`) as the only chromatic ink outside failure.
- **Do** reserve vermillion for failed checks and held receipts; use `flag` for text and `flag-line` for strokes.
- **Do** set money in tabular figures, right-aligned, thousands-separated, prefixed Rp.
- **Do** explain a gate failure in a sentence with the numbers before offering the control to fix it.
- **Do** keep one primary button per screen with its shortcut keycap inside it, at least 44px tall.
- **Do** give every new data view skeleton, empty and error states, and respect `prefers-reduced-motion`.
- **Do** use `wdth` and weight within Archivo to build hierarchy.

### Don't:
- **Don't** use vermillion as a brand accent or decorative color.
- **Don't** introduce a second chromatic accent; the surface brief's information blue was never shipped.
- **Don't** use hard offset shadows or heavy glows; lift is soft and ambient.
- **Don't** use cream or warm paper; the ground stays cool blue-grey.
- **Don't** carry state with hue alone, and don't use icons that are glyph characters; marks are inline SVG.
- **Don't** swap in a card grid of KPI tiles; counts are plain sentences and list rows.
- **Don't** use uppercase tracked type for headings or page chrome; it belongs to the tape and stamps.

### Not canonized (build carries, do not inherit)
- Hard-coded one-off hexes outside the token set (`#2f2994` primary hover, `#d8d5f3` small-button hover, `#eef0f5` shimmer, `#fff` hover, `#fdfdfe` tape) and two `!important` overrides (`.num`, `.demo-note`).
- No dark mode (`color-scheme: light` only); the brief's 232px rail and `#F2F4F7` paper differ slightly from the shipped 248px and `#f1f3f7`.
- Item grouping limits on the tape are a model concern, not a UI one.
