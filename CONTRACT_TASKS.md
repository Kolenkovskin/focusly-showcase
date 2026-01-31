# 📄 CONTRACT_TASKS.md

**PRODUCTIVETODOBOT — TASKS MODULE CONTRACT v2025.12.20-01**

---

## 1. Module Purpose

The **tasks** module manages user tasks:

- creation,
- display,
- completion,
- deletion.

The module **does not interact** with purchases or payments.

---

## 2. Inputs

### 2.1 Callback Buttons

- `tasks:show`
- `tasks:add`
- `tasks:complete`
- `tasks:delete`

### 2.2 Text Input

When input is awaited (`await_input`):

- **one line** → one task
- **multiple lines** → multiple tasks  
  (each line = a separate task)

---

## 3. Outputs

### 3.1 User Messages

- action confirmations (added / completed / deleted)
- task lists
- instructions while waiting for input

### 3.2 Menus

- After **each successful action**, the **Tasks menu** is shown
- One action → **one menu**

---

## 4. Behavior

### 4.1 Adding Tasks

- Each line is processed **independently**
- Allowed formats:
  - with date and time
  - with date only
  - without date
- Task text is stored **without merging lines**
- Response:
  - 1 task → “✅ Task added.”
  - N tasks → “✅ Tasks added: N.”

---

### 4.2 Showing Tasks

The list contains **two blocks**:

1. 🕒 Active tasks (`done = FALSE`)
2. ✅ Completed tasks (`done = TRUE`)

Completed tasks:

- are **not deleted**
- are shown as a separate block
- are not selectable for repeated completion

---

### 4.3 Completing Tasks

- The user enters numbers of active tasks
- Tasks are marked as `done = TRUE`
- Response: “✅ Tasks completed.”

---

### 4.4 Deleting Tasks

- Only selected tasks are deleted
- Completed tasks can be deleted **only explicitly**

---

## 5. State

Used states:

- `mode = tasks`
- `await_input ∈ { add, complete, delete, None }`

When exiting the module:

- `await_input` is **reset**

---

## 6. Restrictions and Prohibitions

- ❌ Creating tasks from the Purchases menu
- ❌ Processing text intended for another module
- ❌ Automatic deletion of completed tasks
- ❌ Multiple menus for a single action
- ❌ Changing Premium state

---

## 7. Failure Conditions

The module is considered broken if:

- multiple lines are stored as **one** task
- completed tasks disappear from the list
- no Tasks menu is shown after an action
- tasks are created without an explicit user action

---
