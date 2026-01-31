# 🎛 UX_ETALON.md

PROJECT: ProductiveTodoBot / Focusly  
VERSION: UX_ETALON v2026.01.09-PREMIUM-CRYPTO-MENU-01  
Purpose: user experience (UX) reference standard.  
This file describes **what the user sees and understands**, not code implementation.

---

## 1. Core UX Principles (Invariants)

- Navigation is stronger than input mode.
- The user always understands the current Premium state.
- Premium is a value showcase, not a menu item.
- No automatic transitions or unsolicited messages.
- RU and EN are logically identical.
- Any UX change must be fixed here first, then in code.

---

## 2. Main Menu (ReplyKeyboard)

### Canonical structure

The main menu **always consists of 3 buttons**.

RU / EN:
- ✅ Tasks
- 🛒 Purchases
- 🌐 Language

Invariants:
- Order is fixed.
- Main menu does not change based on Premium state.
- 💎 Premium is **not** a main menu item.
- 📅 Daily plan is **not** a main menu item.

---

## 3. Inline Navigation Inside Screens

### Where Premium Lives

- 💎 **Premium** — inline button inside screens (Tasks, Purchases, Plan).
- 📅 **Daily plan** — inline button inside Tasks.

Invariants:
- Inline buttons may change depending on Premium state.
- Main menu is always accessible.

---

## 4. 💎 Premium Screen (Key Screen)

The Premium screen answers one question:  
**why pay and what happens after payment**.

### 4.1 Slogan (mandatory)

RU:  
> Чтобы день не разваливался и дела не терялись.

EN:  
> So your day doesn’t fall apart and your tasks don’t get lost.

---

## 4.2 Premium Sources (Canon)

- `none` — Premium inactive
- `stars` — one-time package **30 days**
- `crypto` — one-time package **60 days**
- `stripe` — subscription with auto-renewal

---

## 4.3 Premium UI States (Canonical Matrix)

### A) Stripe-active (active subscription)

Condition:
- Premium active
- `premium_source = stripe`

EN:
> Premium is active until **{date}**.  
> You can cancel the subscription; Premium stays active until period end.

Buttons:
- ✅ Cancel subscription
- ❌ Stars
- ❌ Crypto
- ❌ Repeated Stripe

---

### B) Stars-active (Stars package active)

Condition:
- Premium active
- `premium_source = stars`

EN:
> Premium is active until **{date}** (Stars).  
> Paying with Stripe switches you to a subscription.  
> Stripe **won’t charge now**; first charge after **{date}**.

Buttons:
- ✅ Stripe — subscription
- ✅ Crypto — 60 days
- ❌ Stars

---

### C) Crypto-active (Crypto package active)

Condition:
- Premium active
- `premium_source = crypto`

Same semantics as Stars-active, different source:

EN:
> Premium is active until **{date}** (Crypto).  
> Paying with Stripe switches you to a subscription.  
> Stripe **won’t charge now**; first charge after **{date}**.

Buttons:
- ✅ Stripe — subscription
- ❌ Stars
- ❌ Crypto

---

### D) Inactive (Premium inactive)

EN:
> Premium is not active.  
> After payment it will be active until **{date}**.

Buttons:
- ✅ Stars — 30 days
- ✅ Stripe — subscription
- ✅ Crypto — 60 days

---

## 4.4 Button Return Rules

- Stars expired → Inactive → Stars + Stripe + Crypto
- Crypto expired → Inactive → Stars + Stripe + Crypto
- While Stars active → Crypto + Stripe available
- While Crypto active → only Stripe available

- Cancel Stripe:
  - Premium stays active until period end
  - after expiration → Inactive

---

## 4.5 Stripe Migration UX Guarantee

If Stars or Crypto is active:
- Stripe **does not charge immediately**
- Stripe subscription starts after `premium_until`
- This is explicitly stated to the user

---

## 5. Post-Payment Behavior (All Methods)

EN:
> ✅ Premium is active until **{date}**

Invariants:
- Single message
- No upsells
- No follow-up instructions

---

## 6. What Must NOT Exist in UX

- Premium as a main menu item
- Automatic purchase reminders
- Duplicate payment buttons when subscription is active
- Different logic between RU and EN

---

## 7. UX Project Guideline

> Minimum promises.  
> Maximum clarity.  
> Scale only on market signal.

---

## 📅 Daily Plan Screen (P0)

The Daily Plan screen shows the **actual state of tasks**
relative to the **current calendar date**.

### Purpose

- give a clear picture of tasks **for today and ahead**;
- automatically reflect time flow without manual actions;
- require no background jobs or cron tasks.

---

### Column Structure (CANON)

Columns are shown **strictly in this order**:

1. ⏰ **Overdue**
2. ✅ **Today**
3. 📆 **This week**
4. 🗓 **Upcoming dates**
5. 📌 **No date**

---

### Recalculation UX Invariant (CRITICAL)

👉 **Every opening of the “📅 Daily plan” screen**:

- recalculates all columns;
- uses the current calendar date;
- does not rely on stored screen state;
- **requires no background jobs, timers, or crons**.

Task movement between columns
(e.g. Upcoming → This week → Today)
happens **automatically** via screen reopening.

---

### Date Parser Relation

- Daily Plan **does not interpret dates**.
- It uses parsed `due_at`
  according to `TODO_DATE_PARSER.md`.
- If `due_at = NULL`, task is always in **No date**.

---

### What Must NOT Exist in UX

- manual “refresh plan” button;
- persisted column state;
- RU/EN divergence;
- hidden or dynamic grouping rules.

---

## 📘 I18N KEYS v1 (CANONICAL)

### General

* `app.start.welcome`
* `app.error.generic`
* `app.error.try_again`
* `app.cancelled`

### Main menu

* `menu.tasks`
* `menu.purchases`
* `menu.plan`
* `menu.premium`
* `menu.language`
* `menu.language.ru`
* `menu.language.en`

### Tasks

**Intro / hints**

* `tasks.intro`
* `tasks.add.hint`
* `tasks.complete.hint`
* `tasks.delete.hint`

**Errors**

* `tasks.add.empty`
* `tasks.add.need_text`
* `tasks.add.bad_format`

**Results**

* `tasks.add.one_ok`
* `tasks.add.many_ok`
* `tasks.complete.ok_count`
* `tasks.delete.ok_count`
* `tasks.clear.confirm`

**Lists**

* `tasks.list.empty`
* `tasks.list.active`
* `tasks.list.done`

### Daily plan

* `plan.overdue`
* `plan.today`
* `plan.week`
* `plan.nodate`
* `plan.empty`

### Purchases

**Intro / hints**

* `purchases.intro`
* `purchases.add.hint`
* `purchases.mark.hint`
* `purchases.delete.hint`

**Errors**

* `purchases.ids.invalid`

**Results**

* `purchases.add.one_ok`
* `purchases.add.many_ok`
* `purchases.mark.ok`
* `purchases.delete.ok`
* `purchases.clear.ok`

**Lists / checkout**

* `purchases.list.empty`
* `purchases.list.title`
* `purchases.checkout.title`
* `purchases.checkout.marked`
* `purchases.checkout.unmarked`
* `purchases.checkout.total`

### Premium / payments

* `premium.title`
* `premium.status.active_until`
* `premium.status.inactive`
* `premium.choose_method`
* `premium.pay.stars`
* `premium.pay.stripe`
* `premium.pay.crypto`
* `premium.pay.open_link`
* `premium.stripe.unavailable`
* `premium.unavailable`
* `premium.crypto.error_prefix`
* `premium.activated.until`

### Trial / Gate

* `gate.trial.expired.title`
* `gate.trial.expired.text`
* `gate.trial.expired.cta`
* `gate.trial.expired.allowed_readonly`

### Reminders

* `reminder.title`
* `reminder.due`

---

### Status

This list is the **v1 canonical reference**.  
Any change requires updating `UX_ETALON.md` before code changes.

---

## I18N_KEYS v1.1 — Tasks Inline Buttons (CANONICAL)

### Purpose

Localization of **Tasks inline buttons** and clear confirmations.  
`callback_data` is **not localized**.

---

### 🔘 Tasks — inline buttons

| Key                 | RU              | EN           |
| ------------------- | --------------- | ------------ |
| `tasks.btn.show`    | 📄 Показать     | 📄 Show      |
| `tasks.btn.add`     | ➕ Добавить     | ➕ Add       |
| `tasks.btn.done`    | ✅ Завершить    | ✅ Complete  |
| `tasks.btn.delete`  | 🗑 Удалить      | 🗑 Delete    |
| `tasks.btn.plan`    | 📅 План на день | 📅 Day plan  |
| `tasks.btn.clear`   | 🔥 Удалить все  | 🔥 Clear all |
| `tasks.btn.premium` | 💎 Premium      | 💎 Premium   |

---

### ⚠️ Tasks — confirm clear

| Key               | RU                | EN                |
| ----------------- | ----------------- | ----------------- |
| `tasks.clear.yes` | ✅ Да, удалить всё | ✅ Yes, delete all |
| `tasks.clear.no`  | ✖️ Отмена         | ✖️ Cancel         |

---

### Invariants

- Emoji are part of text and must not change.
- Button order is defined by code, not canon.
- Any new button → fix here first, then in code.

---

## I18N_KEYS v1.2 — Purchases Inline Buttons (CANONICAL)

### Purpose

Localization of **Purchases inline buttons** and clear confirmations.  
`callback_data` is **not localized**.

---

### 🔘 Purchases — inline buttons

| Key                      | RU                  | EN                |
| ------------------------ | ------------------- | ----------------- |
| `purchases.btn.show`     | 📄 Показать покупки | 📄 Show purchases |
| `purchases.btn.add`      | ➕ Добавить          | ➕ Add             |
| `purchases.btn.mark`     | ✅ Приобретено       | ✅ Bought          |
| `purchases.btn.delete`   | 🗑 Удалить          | 🗑 Delete         |
| `purchases.btn.checkout` | 🧾 Касса            | 🧾 Checkout       |
| `purchases.btn.clear`    | 🔥 Удалить всё      | 🔥 Clear all      |
| `purchases.btn.premium`  | 💎 Premium          | 💎 Premium        |

---

### ⚠️ Purchases — confirm clear

| Key                   | RU                | EN                |
| --------------------- | ----------------- | ----------------- |
| `purchases.clear.yes` | ✅ Да, удалить всё | ✅ Yes, delete all |
| `purchases.clear.no`  | ✖️ Отмена         | ✖️ Cancel         |

---

### Invariants

- Emoji are part of text and must not change.
- Button order is defined by code, not canon.
- Any new button → fix here first, then in code.

---

## I18N_KEYS v1.3 — Purchases Texts (CANONICAL)

### Purpose

Localization of **all Purchases texts** (intro, hints, replies, lists, checkout).  
Inline buttons are covered by `I18N_KEYS v1.2`.

---

### 🛒 Purchases — core texts

| Key                     | RU                                                                                                  | EN                                                                                           |
| ----------------------- | --------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `purchases.intro`       | 🛒 **Покупки** — чек-лист, чтобы ничего не забыть.                                                  | 🛒 **Purchases** — a checklist so you don’t forget anything.                                 |
| `purchases.add.hint`    | ➕ Добавляй одну или несколько покупок (каждая с новой строки). Можно указывать цену: `хлеб — 2.50€` | ➕ Add one or multiple purchases (each on a new line). You can include price: `bread — 2.50€` |
| `purchases.mark.hint`   | ✅ Отправь номера купленного (например: `1, 3, 5`).                                                  | ✅ Send bought item numbers (e.g. `1, 3, 5`).                                                 |
| `purchases.delete.hint` | 🗑 Отправь номера для удаления (например: `2, 4`).                                                  | 🗑 Send numbers to delete (e.g. `2, 4`).                                                     |
| `purchases.ids.invalid` | ⚠️ Неверные номера. Сначала нажми «Показать покупки».                                               | ⚠️ Invalid numbers. Tap “Show purchases” first.                                              |
| `purchases.add.one_ok`  | ✅ Добавлено.                                                                                        | ✅ Added.                                                                                     |
| `purchases.add.many_ok` | ✅ Добавлено покупок: {count}                                                                        | ✅ Purchases added: {count}                                                                   |
| `purchases.mark.ok`     | ✅ Отмечено как купленное.                                                                           | ✅ Marked as bought.                                                                          |
| `purchases.delete.ok`   | 🗑 Удалено.                                                                                          | 🗑 Deleted.                                                                                   |
| `purchases.clear.ok`    | 🔥 Список покупок очищен.                                                                           | 🔥 Purchases list cleared.                                                                   |
| `purchases.list.empty`  | Список покупок пуст.                                                                                | Purchases list is empty.                                                                     |
| `purchases.list.title`  | 🛒 Твои покупки:                                                                                    | 🛒 Your purchases:                                                                           |

---

### 🧾 Purchases — checkout texts

| Key                           | RU                     | EN                     |
| ----------------------------- | ---------------------- | ---------------------- |
| `purchases.checkout.title`    | 🧾 Касса               | 🧾 Checkout            |
| `purchases.checkout.marked`   | ✅ Куплено: {count}     | ✅ Bought: {count}      |
| `purchases.checkout.unmarked` | ▫️ Не куплено: {count} | ▫️ Not bought: {count} |
| `purchases.checkout.total`    | Итого: {total}         | Total: {total}         |

| `purchases.checkout.note_priced_only` | _(Итого считает только позиции с ценой)_ | _(Total counts priced items only)_ |
