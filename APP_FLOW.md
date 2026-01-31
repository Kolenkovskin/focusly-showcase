# 🔀 APP_FLOW.md

PROJECT: ProductiveTodoBot / Focusly  
VERSION: APP_FLOW v2026.01.09-PREMIUM-CRYPTO-STRIPE-01  
Purpose: canonical description of user and system flows.  
This file describes **state sequences and transitions**, not code implementation.

---

## 1. General Rules (P0)

- Every flow starts **only from an explicit user action**.
- Navigation (ReplyKeyboard) is always available.
- A payment error **must not block** application sections.
- Premium state is determined **exclusively** by `premium_until` and `premium_source`.

---

## 2. Entry Points

### 2.1 Main Menu (ReplyKeyboard)

Always available:
- ✅ Tasks
- 🛒 Purchases
- 🌐 Language

Transitions:
- open the corresponding screens
- **reset any input mode**

---

### 2.2 Inline Navigation

- 💎 Premium — inline button inside screens (Tasks / Purchases / Plan).
- 📅 Day plan — inline button inside Tasks.

---

## 3. Flow: Opening the Premium Screen

**Trigger:** tapping the 💎 Premium inline button.

### Steps:
1. Read from DB:
   - `premium_until`
   - `premium_source`
   - Stripe fields (best-effort)
2. Determine activity:
   - `premium_until > now_utc` → active
3. Render one UX state:
   - Inactive
   - Stars-active
   - Crypto-active
   - Stripe-active

### Available Button Rules (Prepaid States)

- If `premium_source = stars` and Premium is active:
  - available buttons: Crypto, Stripe
  - Stars button is hidden
  - choosing Stripe creates a subscription with `trial_end = premium_until`

- If `premium_source = crypto` and Premium is active:
  - available button: Stripe
  - Stars and Crypto buttons are hidden
  - choosing Stripe creates a subscription with `trial_end = premium_until`

**Invariant:**  
One entry → one screen → no redirects.

---

## 4. Flow: Stars Payment (30 days)

**Trigger:** ⭐ Stars button.

### Steps:
1. Create a Telegram Stars invoice.
2. User completes payment.
3. On success:
   - `premium_until = max(premium_until, now) + 30 days`
   - `premium_source = stars`
4. Show message:
   > ✅ Premium is active until {date}
5. Return to normal navigation.

**If payment fails:**
- Premium state does not change.
- User remains on the current screen.

---

## 5. Flow: Crypto Payment (60 days)

**Trigger:** 🪙 Crypto button.

### Steps:
1. Create a NOWPayments invoice.
2. User completes payment.
3. On success:
   - `premium_until = max(premium_until, now) + 60 days`
   - `premium_source = crypto`
4. Show message:
   > ✅ Premium is active until {date}
5. Return to normal navigation.

---

## 6. Flow: Stripe Checkout (Subscription)

**Trigger:** 💳 Stripe button.

### Preconditions:
- If `premium_source = stripe` **and** Premium is active → checkout is forbidden.

### Steps:
1. Create a Stripe Checkout Session.
2. If Stars or Crypto is active:
   - set `trial_end = premium_until`
3. Show Stripe Checkout redirect button (URL button).
4. User completes payment in Stripe.

---

## 7. Flow: Stripe Webhooks

### 7.1 `checkout.session.completed`

### Steps:
1. Resolve `telegram_id`.
2. Fetch Stripe subscription.
3. Update DB:
   - `premium_source = stripe`
   - `stripe_customer_id`
   - `stripe_subscription_id`
   - `stripe_current_period_end`
   - `premium_until = max(premium_until, stripe_current_period_end)`
4. Record EVT.
5. UX **is not interrupted**.

---

### 7.2 `invoice.paid` (Fallback)

### Steps:
1. Extend Premium by 30 days from `max(premium_until, now)`.
2. Record EVT.
3. Do not immediately change UX.

---

## 8. Flow: Cancel Stripe Subscription

**Trigger:** ❌ Cancel subscription button.

### Steps:
1. Call Stripe API:
   - `cancel_at_period_end = true`
2. Update DB:
   - `stripe_cancel_at_period_end = true`
3. Show message:
   > ✅ Cancellation scheduled for period end.

**Invariants:**
- Premium remains active until period end.
- Payment buttons do not reappear immediately.

---

## 9. Flow: Premium Expiration

**Trigger:** background time check (`premium_until <= now_utc`).

### Result:
- Premium is considered inactive.
- UX state → **Inactive**.
- Available buttons:
  - Stars
  - Stripe
  - Crypto

**Note:**  
`premium_source` may remain in DB, but is treated as `none` at the logic level.

---

## 10. Flow: Errors and Edge Cases

- Repeated webhooks → idempotent.
- Partial DB failures:
  - UX continues to operate.
- EVT failure:
  - does not affect the user.

---

## 11. Core Flow Invariant

> The user **always controls transitions**,  
> and the system guarantees correct time boundaries.

---

## 📅 Scenario: Viewing the “Day Plan” Screen (P0)

### Trigger

The user taps the inline button **“📅 Day plan”**
inside the **Tasks** section.

---

### Input Data

- List of active user tasks
- `due_at` field for each task (UTC or `NULL`)
- Current calendar date (user locale)

---

### Time Boundary Definitions (CANON)

- **Today**:
  - user calendar date (`today`)
- **End of current week (`end_of_week`)**:
  - **Sunday of the current ISO week, 23:59:59**
- The week is defined as:
  - **Monday 00:00**
  - through **Sunday 23:59:59**

This definition is used **in all Plan scenarios**.

---

### Algorithm (Logical, Not Code)

On every screen entry:

1. All tasks are re-evaluated **from scratch**
2. For each task:
   - if `due_at IS NULL` → **No date**
   - if `due_at < now()` and not “today without time” → **Overdue**
   - if `date(due_at) = today` → **Today**
   - if `today < date(due_at) ≤ end_of_week` → **This week**
   - if `date(due_at) > end_of_week` → **Upcoming dates**
3. Columns are rendered strictly in canonical order

---

### UX Invariants

- The screen **does not store state**
- The screen **does not remember previous grouping**
- The screen **requires no background jobs or timers**
- Behavior is identical for RU and EN

---

### Result

The user always sees an **up-to-date plan**
matching the current calendar date,
without manual refresh or hidden logic.

---
