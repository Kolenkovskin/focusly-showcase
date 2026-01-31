# Focusly — Backend Architecture Showcase

Focusly is a Telegram-first productivity backend focused on **real-world usage**, **payment correctness**, and **strict UX invariants**.

This repository is a **showcase**, not a production deployment.
It exists to demonstrate backend architecture, contracts, and decision-making behind a live system.

---

## What Focusly Is

Focusly is a personal productivity system built around a few core ideas:

- tasks and purchases as first-class domain entities
- minimal UI, strong backend guarantees
- payments integrated into core logic, not bolted on later
- predictable behavior under retries, failures, and partial flows

The real product runs in production with:
- PostgreSQL
- Telegram Bot API (PTB)
- Stripe subscriptions
- Telegram Stars payments
- async Python backend

This repository focuses on **how it is designed**, not on running the bot.

---

## Core Invariants

Focusly is built around several non-negotiable invariants:

- **UX invariants over features**
  - confirmed flows must never break
  - errors must be explainable and recoverable
- **Payments are state machines**
  - no “fire and forget” billing
  - all activations are idempotent
- **Trial is a gate, not a hack**
  - read-only access after trial expiration
- **Backend-first design**
  - UI is thin, backend enforces rules

---

## What This Repository Contains

This showcase repository includes:

- product and UX canon documents
- domain contracts (tasks, purchases, payments)
- database schema and storage contracts
- selected backend modules illustrating:
  - async DB access
  - payment state handling
  - trial gating
  - event telemetry

It intentionally excludes:
- production entrypoints
- real bot wiring
- secrets and infrastructure details
- deployment scripts

---

## What This Repository Does NOT Try To Do

- it is **not** a ready-to-run bot
- it is **not** an SDK
- it is **not** a tutorial project
- it does **not** expose real credentials or endpoints

If you are looking for implementation patterns rather than a demo app,
this repository is the correct entry point.

---

## Technology Stack (Production)

- Python 3 (async)
- PostgreSQL
- Telegram Bot API
- Stripe (subscriptions)
- Telegram Stars
- Usage-aware trial gating
- Idempotent payment flows

---

## Why This Exists

This repository exists as a **portfolio artifact**.

It shows:
- how a Telegram product can be built as a serious backend system
- how payments influence architecture from day one
- how UX rules can be enforced server-side
- how to keep production behavior predictable over time

---

## Status

This showcase reflects a **real, running product**, but is intentionally frozen
to highlight architecture and contracts rather than ongoing feature work.
