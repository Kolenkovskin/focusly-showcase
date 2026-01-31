# 📄 CONTRACT_PURCHASES.md

**PRODUCTIVETODOBOT — PURCHASES MODULE CONTRACT v2025.12.20-01**

---

## 1. Module Purpose

The **purchases** module manages the user’s shopping list:

- adding items,
- displaying items,
- marking items as bought,
- deleting items,
- checkout calculation.

The module is **strictly isolated** from tasks and payments.

---

## 2. Inputs

### 2.1 Callback Buttons

- `purchases:show`
- `purchases:add`
- `purchases:mark`
- `purchases:delete`
- `purchases:checkout`
- `purchases:clear`

### 2.2 Text Input

When input is awaited (`await_input`):

- **one line** → one purchase
- **multiple lines** → multiple purchases  
  (each line = a separate purchase)

---

## 3. Outputs

### 3.1 User Messages

- action confirmations
- purchase lists
- instructions while waiting for input
- checkout result

### 3.2 Menus

- After **each successful action**, the **Purchases menu** is shown
- One action → **one menu**

---

## 4. Behavior

### 4.1 Adding Purchases

- Each line is processed **independently**
- Price:
  - optional
  - extracted from the text
  - stored in EUR
- Purchases:
  - **never** appear in tasks
- Response:
  - 1 purchase → “✅ Purchase added.”
  - N purchases → “✅ Purchases added: N.”

---

### 4.2 Showing Purchases

The list shows:

- unmarked items:
  - numbered
- marked items:
  - with ✓ checkmark
  - without numbers

---

### 4.3 Marking Purchases

- The user enters item numbers
- Purchases are marked as `bought = TRUE`
- Response: “✅ Marked.”

---

### 4.4 Deleting Purchases

- Only selected purchases are deleted
- **🔥 Clear all**:
  - deletes all user purchases
  - requires an explicit button press

---

### 4.5 Checkout

The **🧾 Checkout** button outputs **3 lines**:

- total of marked items with prices
- total of unmarked items with prices
- total of all priced purchases

If no prices exist → `0.00€`.

---

## 5. State

Used states:

- `mode = purchases`
- `await_input ∈ { add, mark, delete, None }`

When exiting the module:

- `await_input` is **reset**

---

## 6. Restrictions and Prohibitions

- ❌ Creating tasks from purchases
- ❌ Processing text intended for another module
- ❌ Multiple menus for a single action
- ❌ Changing Premium state
- ❌ Silent errors (no user response)

---

## 7. Failure Conditions

The module is considered broken if:

- multiple lines are stored as **one** purchase
- a purchase appears in tasks
- checkout totals are incorrect
- no menu is shown after an action

---

# ✅ End of CONTRACT_PURCHASES.md
