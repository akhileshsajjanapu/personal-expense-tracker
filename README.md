# Personal Expense Tracker

A lightweight, deployment-ready Personal Expense Tracker web application built with **FastAPI**, **SQLite** (raw parameterized SQL), and **Vanilla HTML/CSS/JavaScript**. It helps users log daily expenses in Indian Rupees (`₹`), categorize spending, track progress against a configurable monthly budget, filter transactions, and export visible records to CSV.

---

## Live Demo

- **URL:** `https://personal-expense-tracker-yluo.onrender.com `
- **Hosting Note:** Render's free tier spins down after periods of inactivity (causing a brief cold-start delay on the next request) and uses an ephemeral filesystem, which means local SQLite storage (`expenses.db`) resets whenever the container restarts or redeploys.

---

## Tech Stack & Rationale

| Technology | Role | Why It Was Chosen |
| --- | --- | --- |
| **Python + FastAPI** | Backend REST API & static file server | Clean async/sync routing, automatic OpenAPI docs, and strict request validation via Pydantic v2. |
| **SQLite (`sqlite3`)** | Embedded relational database | Zero-configuration persistence with raw parameterized SQL queries (`SUM()`, `COUNT()`, `GROUP BY`) and database-level constraints (`CHECK (amount_paise > 0)`). |
| **Pydantic + `Decimal`** | Schema validation & currency math | Rejects invalid inputs early and converts rupee inputs into exact integer paise (`1 INR = 100 paise`) to eliminate IEEE 754 floating-point drift. |
| **Vanilla HTML/CSS/JS** | Responsive single-page frontend | Zero build tooling or framework overhead, fast page loads, native `Intl.NumberFormat('en-IN')` currency formatting, and clean DOM-based XSS-safe rendering. |
| **Pytest + HTTPX** | Automated API & logic testing | Runs isolated end-to-end integration tests against temporary SQLite databases via FastAPI's `TestClient`. |

---

## Local Setup & Run Instructions

### 1. Create and activate a virtual environment
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Run the application
```bash
uvicorn app.main:app --reload
```
Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser. Interactive API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

### 4. Run the automated test suite
```bash
pytest -v
```

---

## Assumptions, Features Completed & Known Limitations

### Assumptions
- Single-user local or personal deployment without user authentication/accounts.
- Primary currency is Indian Rupees (`INR` / `₹`), stored internally in integer paise (`amount_paise`).
- Monthly budget applies across the tracked ledger (defaulting to `₹5,000.00`) and can be updated at any time.

### Features Completed
- Full CRUD REST API (`/api/expenses`, `/api/summary`, `/api/budget`) backed by raw parameterized SQL.
- Summary cards for **Total Spent**, **Remaining Budget**, **Total Expenses**, and **Top Category**, plus a live **Category Breakdown** with percentages.
- Add/Edit expense workflow with inline validation, cancel-edit support, and a confirmation modal before deletion.
- Live filters for case-insensitive title search, category selection, and start/end date range, with a Reset button and contextual empty states.
- Red over-budget warning banner displaying exact overage in `₹`.
- Client-side **Export CSV** button exporting currently filtered/visible expenses.

### Known Limitations
- **Ephemeral SQLite on free PaaS:** On platforms like Render Free Tier, `expenses.db` is wiped when the container restarts. For durable multi-month cloud history, migrating to a managed PostgreSQL database or persistent disk is recommended.
- **Global budget scope:** Budget is tracked as a single overall monthly target rather than per-calendar-month historical budget snapshots.
- **No multi-user auth:** Anyone with access to the deployed URL shares the same ledger.

---

## Independent Thinking Answers

### 1. What assumptions did you make while designing the tracker?
I assumed a single-user personal workflow operating in a single currency (`INR`) where simplicity, zero setup friction, and accurate arithmetic matter more than multi-tenant authentication or multi-currency conversion. I also assumed users want immediate feedback on their current budget status against all recorded expenses in the ledger, with `₹5,000.00` as a sensible default budget that can be adjusted at any time.

### 2. How would you handle a user entering the same expense twice?
Users can intentionally record multiple legitimate expenses with the same title, amount, and date (for example, two separate `₹50` auto rides on the same day), so the backend assigns a unique auto-incrementing `id` to each row rather than blocking identical values. To prevent **accidental duplicate submissions and edit duplication**, the frontend disables the Submit button while a request is in flight, tracks `editingId` explicitly so edits send `PUT /api/expenses/{id}` (`WHERE id = ?`) instead of `POST /api/expenses`, and could be extended further with a brief confirmation prompt if an identical `(title, amount, category, expense_date)` entry was submitted within the last few seconds.

### 3. What should happen when the monthly budget is reduced below the amount already spent?
The backend permits reducing the monthly budget as long as the new budget is strictly greater than `₹0.00`. In `get_summary()`, `remaining_budget_paise` (`monthly_budget_paise - total_spent_paise`) cleanly becomes negative, `is_over_budget` flips to `True`, and `over_budget_paise` reflects the exact excess (`total_spent_paise - monthly_budget_paise`). On the next UI refresh, the Remaining Budget card highlights in red with the negative balance and the red Over Monthly Budget Warning banner appears immediately—no existing expense records are altered or deleted.

### 4. If you had 2 more days to improve this project, what would you add?
1. **Month-by-month selector & historical budget snapshots:** Partition summaries by `YYYY-MM` while keeping a ledger view, plus per-category budget caps.
2. **PostgreSQL support + automated backups:** Allow seamless switching between SQLite locally and PostgreSQL in production via environment configuration.
3. **Interactive charts & recurring expenses:** Add lightweight SVG/Canvas trend charts and scheduled/recurring expense templates (e.g., monthly rent or internet bills).
4. **Authentication & import:** Add optional user login and CSV import with preview/validation.

### 5. What was the most challenging part of the assignment, and how did you resolve it?
The most challenging part was ensuring **exact monetary arithmetic without floating-point drift** across JavaScript, JSON, Python, and SQLite (`0.1 + 0.2 === 0.30000000000000004` in IEEE 754 floats), alongside keeping the summary cards, category breakdown, and filtered table in sync after every mutation. I resolved this end-to-end as follows:
- **Validation & parsing:** Pydantic's `mode="before"` validator parses incoming amounts via Python's `decimal.Decimal` (converting floats via `Decimal(str(value))` before arithmetic), enforces `> 0` and at most 2 decimal places, and multiplies by `100` to obtain exact integer paise.
- **Storage & SQL aggregation:** SQLite stores `amount_paise` and `monthly_budget_paise` as `INTEGER`, so `SUM(amount_paise)` performs exact integer arithmetic with zero drift.
- **Presentation:** Totals are converted back via `Decimal(paise) / Decimal("100")` and formatted with `Intl.NumberFormat("en-IN")` in the browser, while every create, edit, delete, and budget update refreshes both `/api/expenses` and `/api/summary` together.

---

## Documented Test Scenarios

| # | Scenario | Input / Action | Expected Result | Actual Result | Pass/Fail |
| --- | --- | --- | --- | --- | --- |
| 1 | Default budget & empty state | Open app / `GET /api/summary` on fresh DB | Budget seeded at `₹5,000.00`, `0` expenses, empty-state message shown | Verified via pytest and browser UI (`₹5,000.00` remaining, `0` expenses, empty state rendered) | Pass |
| 2 | Reject invalid inputs | Submit blank/whitespace title, `0` or `-5` amount, `>2` decimals, or `2026-02-30` | HTTP `422` & inline validation error shown; no DB row inserted | Verified 18 parameterized validation cases in pytest (`422`) and inline UI alerts in browser | Pass |
| 3 | Decimal precision check | Add `₹0.10` and `₹0.20` expenses | `total_spent_paise == 30`, `total_spent_formatted == "0.30"`, remaining `₹4,999.70` | Verified exact paise (`30`) and `0.30` total in pytest with zero floating-point drift | Pass |
| 4 | ₹5,000 budget workflow | Add Lunch `₹250`, Bus Pass `₹800`, Movie `₹350`, Groceries `₹1,200`, Internet `₹700` | Total `₹3,300.00`, Remaining `₹1,700.00`, Count `5`, Top Category `Food` | Verified in pytest and browser UI (`₹3,300.00` spent, `₹1,700.00` remaining, `Food` top) | Pass |
| 5 | Edit without duplicating | Edit Lunch from `₹250` to `₹300` via Edit button (`PUT`) | Count stays `5`, Lunch updates to `₹300.00`, Total `₹3,350.00` | Verified in pytest and browser UI (count remained `5`, total updated to `₹3,350.00`) | Pass |
| 6 | Delete with confirmation | Click Delete on Movie (`₹350`), confirm in modal (`DELETE`) | Count drops to `4`, Movie removed, Total `₹3,000.00`, Remaining `₹2,000.00` | Verified modal confirmation and row removal in browser UI & pytest (`4` items, `₹3,000.00` spent) | Pass |
| 7 | Over-budget warning & filters | Add `₹3,000` expense; filter by title/category/date; reset | Red warning banner shows `₹1,000.00` over budget; filters & reset update table accurately | Verified red banner (`₹6,000.00` spent, `₹1,000.00` over) and live filter/reset behavior in browser & pytest | Pass |

---

## Screenshots

### 1. Dashboard Overview & Budget Tracking
![Dashboard Overview](screenshots/01-dashboard.png)

### 2. Edit Mode & Live Category Filtering
![Edit Mode and Live Filtering](screenshots/02-edit-and-filter.png)

### 3. Over-Budget Warning Banner
![Over Monthly Budget Warning](screenshots/03-over-budget-warning.png)

---

## AI Tools Usage Disclosure

AI coding assistance was used to scaffold the FastAPI backend, SQLite schema/service queries, Vanilla HTML/CSS/JS frontend, pytest suite, and deployment documentation, followed by automated test execution and live browser verification of every workflow.
