# 🗄 DB_SCHEMA.md

PROJECT: ProductiveTodoBot / Focusly  
VERSION: DB_SCHEMA v2026.01.09-PREMIUM-CRYPTO-STRIPE-01  
Purpose: database schema and field semantics reference.  
This file describes **what data is stored and what it means**, not SQL implementation.

---

## 1. General Principles (P0)

- Canonical database: **PostgreSQL**.
- Single source of truth for Premium: the `users` table.
- Any schema change:
  - is fixed here first,
  - then applied via migrations.
- Missing fields **must not break UX** (best-effort reads).

---

## 2. `users` Table (Key)

### 2.1 Required Fields

| Field | Type | Purpose |
|------|------|---------|
| `telegram_id` | bigint (PK) | Unique Telegram user ID |
| `language` | text | UI language (`ru` / `en`) |
| `created_at` | timestamptz | First interaction timestamp |

---

### 2.2 Premium State

| Field | Type | Purpose |
|------|------|---------|
| `user_premium` | boolean | Premium flag (duplicates `premium_until > now`) |
| `premium_until` | timestamptz | Premium access expiration (UTC) |
| `premium_source` | text | Premium source (see below) |

#### `premium_source` — Canonical Values

- `none` — Premium inactive
- `stars` — one-time 30-day package (Telegram Stars)
- `crypto` — one-time 60-day package (NOWPayments)
- `stripe` — Stripe subscription

Invariants:
- `premium_source` **cannot** take other values.
- When `premium_until` expires:
  - `premium_source` is treated as `none` at the logic level.
- `premium_source` describes the **source of the last active period**, not payment history.

---

## 3. Stripe Fields (Optional)

Used **only** if the user interacted with Stripe.

| Field | Type | Purpose |
|------|------|---------|
| `stripe_customer_id` | text | Stripe customer ID |
| `stripe_subscription_id` | text | Stripe subscription ID |
| `stripe_sub_status` | text | Subscription status (`active`, `trialing`, `past_due`, etc.) |
| `stripe_current_period_end` | timestamptz | End of current Stripe period |
| `stripe_cancel_at_period_end` | boolean | Cancel subscription at period end |

Invariants:
- Absence of Stripe fields **does not indicate an error**.
- If `stripe_cancel_at_period_end = true`:
  - Premium remains active until `stripe_current_period_end`.

---

## 4. `payments` Table

Used for **audit and idempotency**, not for UX.

### Fields

| Field | Type | Purpose |
|------|------|---------|
| `id` | bigint (PK) | Record identifier |
| `telegram_id` | bigint | User |
| `provider` | text | `stars` / `crypto` / `stripe` |
| `status` | text | Event status |
| `provider_payment_id` | text | Provider payment ID |
| `created_at` | timestamptz | Event timestamp |

Invariants:
- Repeated events **do not create duplicates**.
- UX **does not read** from `payments`.

---

## 5. `events` Table (EVT)

Used for behavior logging.

### Fields

| Field | Type | Purpose |
|------|------|---------|
| `id` | bigint (PK) | Event identifier |
| `telegram_id` | bigint | User |
| `event_type` | text | Event type |
| `source` | text | Source |
| `meta` | jsonb | Context |
| `created_at` | timestamptz | Timestamp |

Invariants:
- EVT is best-effort.
- Missing EVT **must not break logic**.

---

## 6. Time Logic (Canon)

- All timestamps are stored in **UTC**.
- Comparison:
  - `premium_until > now_utc` → Premium active.
- Premium extension:
  - `premium_until = max(premium_until, now_utc) + duration`.

---

## 7. Forbidden to Store

- Derived UX states (e.g., `premium_state`).
- Duplicate timers.
- Local dates without timezone.

---

## 8. Primary Schema Invariant

> The database stores **facts and time bounds**,  
> not buttons, screens, or UX decisions.
