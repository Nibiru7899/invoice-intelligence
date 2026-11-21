# 0010. React review UI with a FastAPI backend (replaces Streamlit)

**Status:** accepted, Session 2, human decision (2026-11-20). Amends AGENTS.md section 3 and 6
("Review app (Streamlit)").

**Context.** The plan called for a Streamlit review app. The human asked for React instead, with
real motion and a distinctive, high-craft interface. Streamlit cannot do keyboard-first
interaction, image overlays with hover linking, or custom motion well.

**Decision.**
- Frontend: React + TypeScript (Vite), `motion` (Framer Motion) for animation, plain CSS with
  design tokens. Fonts are bundled with `@fontsource` (no runtime network).
- Backend: FastAPI (`src/api/`), a thin layer over `LedgerRepository` and `src/validation`. All
  business rules stay in `src/validation`; the UI and API never re-implement them.
- Everything else in the Session 2 plan is unchanged: DynamoDB Local, gate re-check on edit,
  corrections saved as labelled examples.

**Consequences.**
- New permissive dependencies: FastAPI, uvicorn (Python); React, Vite, motion, @fontsource (npm).
  All MIT/OFL. No license-relevant model change.
- `make run` starts DynamoDB Local (docker compose), the API and the Vite dev server. The API runs
  in the train env (it needs torch + RapidOCR to process uploads).
- The "Streamlit" wording in AGENTS.md section 3/6 is superseded by this ADR.
