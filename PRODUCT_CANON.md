# Focusly — Product Canon (Showcase)

This document defines the **non-negotiable product boundaries** of Focusly.

It exists to answer one question clearly:
**what Focusly is, and what it deliberately is not**.

---

## What Focusly Is

Focusly is a **Telegram-first productivity backend** designed around:

- tasks and purchases as primary domain entities
- strict UX invariants enforced server-side
- real payments as part of the core domain
- predictable behavior under retries and partial failures

Focusly treats productivity as a **stateful system**, not a note-taking app.

---

## Core Product Principles

### 1. Backend Owns the Truth

- all rules are enforced on the backend
- UI is thin and replaceable
- client-side behavior is never trusted

### 2. UX Invariants Over Features

- confirmed flows must never break
- errors must be explicit and recoverable
- no silent failures

### 3. Payments Are First-Class

- Premium is not a flag, it is a state machine
- all activations are idempotent
- retries must never double-charge or double-activate

### 4. Trial Is a Gate

- trial expiration switches the product into read-only mode
- user data is never deleted or hidden
- Premium restores write access, not content

---

## What Focusly Does

Focusly provides:

- task management with explicit lifecycle
- purchase tracking as a separate domain
- daily planning derived from task state
- reminders based on persisted intent
- Premium access via:
  - Stripe subscriptions
  - Telegram Stars (prepaid)
- soft trial gating with UX-safe degradation
- telemetry for product behavior (best-effort, non-blocking)

---

## What Focusly Does NOT Do

Focusly explicitly does **not**:

- try to replace calendars
- provide AI planning or task generation
- act as a note-taking or knowledge base app
- sync with external task managers
- expose automation, scripting, or workflows
- optimize for power users or bulk operations

If a feature breaks UX clarity or backend determinism, it is rejected.

---

## Product Scope Boundaries

| Area | In Scope | Out of Scope |
|----|----|----|
| Tasks | lifecycle, planning, reminders | tags, projects, priorities |
| Purchases | list, mark, checkout | budgeting, analytics |
| Payments | Stripe, Stars, trial | coupons, complex pricing |
| UX | deterministic, minimal | customization, themes |
| Data | persistence, recovery | export, migration tools |

---

## Positioning

Focusly is not a feature-rich productivity suite.

It is a **reliable personal system** that:
- behaves the same every day
- survives errors and retries
- integrates payments without breaking trust

---

## Canon Status

This canon defines **allowed evolution**.

Any change that violates these principles
is considered a regression, even if it adds functionality.
