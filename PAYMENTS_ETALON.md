# 💳 PAYMENTS_ETALON.md

PROJECT: ProductiveTodoBot / Focusly  
VERSION: PAYMENTS_ETALON v2026.01.09-PREMIUM-CRYPTO-STRIPE-01  
Purpose: payment logic and invariants reference.  
This file describes **what is considered correct payment behavior**, not code.

---

## 1. General Principles (P0)

- The single source of truth for Premium is the DB (`users`).
- Any payment **must never worsen** the user’s Premium state.
- Premium is always extended **forward from the later date**.
- UX and payments are decoupled: payment errors **must not break navigation**.
- All payment events are logged via EVT on a best-effort basis.

---

## 2. Premium Sources (Canon)

`premium_source` can take **only** the following values:

- `none` — Premium inactive
- `stars` — one-time package, 30 days
- `crypto` — one-time package, 60 days
- `stripe` — subscription with auto-renewal

---

## 3. Canonical Time Field

### `premium_until`

- UTC datetime
- represents **actual Premium access**
- used for:
  - UX
  - gate / trial
  - Stripe migration

Invariant:
> Premium is considered active if `premium_until > now_utc`.

---

## 4. Stars (Telegram Stars)

### Characteristics

- Type: one-time package
- Duration: **30 days**
- Auto-renewal: ❌ no
- `premium_source = stars`

### Payment Behavior

- `premium_until = max(premium_until, now) + 30 days`
- `premium_source = stars`
- Stripe and Crypto **do not start automatically**
- User receives message:
  > ✅ Premium is active until {date}

---

## 5. Crypto (NOWPayments)

### Characteristics

- Type: one-time package
- Duration: **60 days**
- Auto-renewal: ❌ no
- `premium_source = crypto`

### Payment Behavior

- `premium_until = max(premium_until, now) + 60 days`
- `premium_source = crypto`
- User receives message:
  > ✅ Premium is active until {date}

---

## 6. Stripe (Subscription)

### Characteristics

- Type: subscription
- Period: 30 days
- Auto-renewal: ✅ yes
- `premium_source = stripe`

---

## 7. Prepaid → Stripe Migration (Key Section)

### When It Applies

If:
- Premium is active
- `premium_source ∈ {stars, crypto}`

### Rule

Stripe **must not charge immediately**.

### Mechanism (Canon)

- When creating Stripe Checkout:
  - set `trial_end = premium_until`
- Stripe subscription:
  - starts **after prepaid package expiration**
  - first charge occurs **after trial_end**

Invariant:
> The user never pays twice for the same time period.

---

## 8. Stripe Checkout — Restrictions

- If a Stripe subscription is active:
  - repeated checkout is **forbidden**
- UX must show subscription status and Cancel button

---

## 9. Cancel Stripe Subscription

### Behavior

- Cancel = `cancel_at_period_end = true`
- Premium:
  - remains active until `stripe_current_period_end`
  - after expiration → `premium_source = none`

### Invariants

- Cancel **does not disable Premium immediately**
- The user is explicitly informed

---

## 10. Stripe Webhooks (Canon)

### `checkout.session.completed`

- Persist:
  - `stripe_customer_id`
  - `stripe_subscription_id`
  - `stripe_current_period_end`
  - `premium_source = stripe`
- `premium_until = max(premium_until, stripe_current_period_end)`

### `invoice.paid` (Best-effort)

- Extends Premium by 30 days
- Used only as a fallback

---

## 11. Logging (EVT)

Every payment event must log an EVT:

- `premium.pay.stars.ok`
- `premium.pay.crypto.ok`
- `premium.pay.stripe.checkout_created`
- `premium.pay.stripe.ok`
- `premium.cancel.ok`

EVT:
- best-effort
- must never break UX

---

## 12. Errors and Guarantees

- Payment error:
  - does not change `premium_until`
  - does not change `premium_source`
- Repeated webhooks:
  - idempotent
- Any new payment logic:
  - must be fixed here first
  - then implemented in code

---

## 13. Final Invariant (Primary)

> Premium is **time-based access**,  
> not a set of buttons or payment providers.
