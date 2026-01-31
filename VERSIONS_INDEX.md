# 🧾 VERSIONS_INDEX.md

PROJECT: ProductiveTodoBot / Focusly  
Purpose: version index of canonical project files.  
Rule: **append-only** — new entries are added at the end; old entries are never edited.

---

## 2025

- **UX_ETALON v2025.12.22-I18N-RU-EN-01**  
  Base UX canon with RU/EN localization and I18N keys.

---

## 2026

### 2026-01-09 — Premium / Payments Canon (Stars + Crypto + Stripe)

- **UX_ETALON v2026.01.09-PREMIUM-CRYPTO-MENU-01**  
  Main menu fixed (3 ReplyKeyboard buttons).  
  Premium states canonized: Inactive / Stars-active / Crypto-active / Stripe-active.  
  Button matrix and Stripe migration texts canonized.

- **PAYMENTS_ETALON v2026.01.09-PREMIUM-CRYPTO-STRIPE-01**  
  Payment logic canonized: Stars (30d), Crypto (60d), Stripe subscription.  
  Prepaid → Stripe migration mechanism fixed via `trial_end = premium_until`.  
  Stripe cancel invariants and webhook handling defined.

- **DB_SCHEMA v2026.01.09-PREMIUM-CRYPTO-STRIPE-01**  
  Fields `premium_until` and `premium_source` canonized.  
  Allowed Premium source values and Stripe fields fixed.  
  Time logic and prohibitions on UX-derived fields defined.

- **APP_FLOW v2026.01.09-PREMIUM-CRYPTO-STRIPE-01**  
  User and system flows described: payments, migration, cancel, expiration.  
  Entry points and navigation invariants fixed.

- **REMINDERS v2026.01.09-PREMIUM-NOTIFY-01**  
  Post-payment notifications canonized (Stars / Crypto / Stripe).  
  Explicit absence of FOMO and Premium expiration reminders fixed.

---

## Update Rules

- Any change to UX / Payments / DB / Flow:
  1) must be fixed first in the corresponding `*_ETALON.md`,
  2) then added as a new entry here,
  3) only after that may code be changed.
- Deleting or rewriting past entries is forbidden.

---
