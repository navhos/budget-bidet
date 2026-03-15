# Budget Bidet — Project Document

## What It Is

A personal finance dashboard built with Streamlit. Parses bank and credit card
statements (CSV/TXT exports), auto-categorises transactions, and shows
spending breakdowns via interactive Plotly charts.

Currently supports: **Amex, Bilt, BOA (Bank of America), Chase, Citi, Discover.**

---

## Current State (v1 — March 2026)

### Architecture

```
budget-bidet/
├── app.py              # Streamlit dashboard (tabs, filters, charts)
├── parsers.py          # Auto-detect format + 6 parsers + Transaction dataclass
├── categorizer.py      # Regex keyword rules → spending categories
├── requirements.txt    # streamlit, pandas, plotly
└── statements/
    ├── v1/             # Original test statements (partial date ranges)
    └── v2/             # Extended statements (fuller date coverage)
```

### What Works

- **6 statement parsers** with header-based auto-detection
- **24 spending categories** via regex rules (first match wins)
- **Double-counting prevention**: CC payments excluded from BOA; payment
  credits excluded from each card
- **Rent inference from BOA**: Bilt rent captured via 3 BOA descriptor
  patterns (BILTCRDCRD, BPPYMT, BILT HOUSING, COLUMN*BILT TECH) since
  Bilt statements are incomplete
- **Savings/investment transfer exclusion**: Wealthfront and internal savings
  transfers skipped (not real expenses)
- **Tax refund detection**: IRS and NY State refunds categorised as Income
- **Smart date defaults**: "Common period" starts from the most-recently-
  started statement so all sources have data
- **Date presets**: Common period, All time, Last month/3m/6m, Last year,
  2025, Custom
- **Statement versioning**: Save uploaded file sets as named sets in session
  state; switch between v1/v2
- **3 dashboard tabs**: Overview (metrics + charts), Transactions (searchable
  table), By Source (per-card drill-down)

### Known Limitations / Shortcuts

1. **Bilt rent is inferred from BOA** — fragile; depends on BOA descriptor
   patterns. Bilt changed their payment mechanism 3 times (BILTCRDCRD →
   BPPYMT → BILT CARD DES:PMT → COLUMN*BILT → BILT CARD DES:HOUSING).
   Each change requires a new regex. The correct fix is matching CC payments
   on BOA against the CC statement to derive rent.
2. **Category rules are hardcoded** — adding a new rule (e.g. "Wealthfront =
   savings") requires editing categorizer.py. Users should be able to add
   rules from the UI.
3. **No persistence** — saved sets live in Streamlit session state and are
   lost on page refresh. No database.
4. **No recurring transaction / subscription detection.**
5. **No savings or investment account tracking** — only tracks checking +
   credit card spend.
6. **No tests.**
7. **No AI-generated advice or summary.**

---

## Roadmap

### Phase 1 — Robustness & Correctness (Current Priority)

> Goal: Stop using hacks; make the system handle real data cleanly.

**1.1 — Automatic CC payment reconciliation**

Instead of hardcoding BOA exclusion keywords and inferring rent from BOA
patterns, implement proper reconciliation:

- For each CC payment line in BOA (e.g. "WELLS FARGO CARD DES:BPPYMT $2893"),
  find the corresponding payment credit in that card's statement.
- Match by: amount (exact or within $0.01), date (within 3 days), and source.
- If matched → exclude from BOA (it's a CC payment). If unmatched → flag for
  user review.
- Rent then naturally appears as a charge on the Bilt card statement, not as
  a BOA pattern.

This eliminates all the `BOA_CC_KEYWORDS` and Bilt-specific hacks.

**1.2 — User-configurable rules (modular rule engine)**

Replace hardcoded `categorizer.py` with a rule engine:

```
rules.json (or SQLite table):
[
  {"pattern": "wealthfront", "action": "exclude", "reason": "savings transfer"},
  {"pattern": "bilt.*housing", "category": "Housing/Rent"},
  {"pattern": "blackrock.*payroll", "category": "Income"},
  ...
]
```

- Ship with sensible defaults (current regex rules).
- Users add/edit/delete rules from a Settings tab in the UI.
- Rules stored in a JSON file or DB (see Phase 2).
- Support actions: `categorize`, `exclude`, `mark_as_income`.
- Priority ordering: user rules override defaults.

**1.3 — Recurring transaction & subscription detection**

Detect recurring charges automatically:

- Group transactions by normalised merchant name.
- Find clusters with regular intervals (weekly, monthly, quarterly, annual).
- Flag as "recurring" with computed interval and average amount.
- Show in a dedicated section: merchant, frequency, average amount, last
  charge date, annual cost projection.
- Let users confirm/dismiss detected subscriptions.

### Phase 2 — Persistence & Accounts

> Goal: Users don't re-upload files every session.

**2.1 — Database layer**

Add SQLite for local use (or Supabase/Postgres for hosted):

- Tables: `users`, `transactions`, `category_rules`, `user_overrides`,
  `accounts`.
- On upload: parse → deduplicate (by date + description + amount + source) →
  store.
- Overrides table: `(transaction_id, field, original_value, new_value)` —
  lets users correct categories, amounts, or descriptions without losing the
  original parse.
- Re-uploading the same statement doesn't create duplicates.

**2.2 — Simple user accounts**

For sharing with friends:

- Start with invite-code-based access (no full auth system).
- Each user sees only their own data.
- Local mode (just you): no login needed, single-user SQLite.
- Hosted mode (share with friend): Supabase + simple auth.

**2.3 — Editable transaction grid**

- Inline category editing in the Transactions tab (click category → dropdown).
- Saves to `user_overrides` table.
- "Reset to auto-detected" option per transaction.

### Phase 3 — Full Financial Picture

> Goal: Track net worth, not just spending.

**3.1 — Savings & investment account support**

New account types beyond checking/credit:

- **High-yield savings** (e.g. BOA savings, Marcus)
- **Brokerage / investment** (e.g. Wealthfront, Fidelity)
- **Retirement** (401k, IRA — manual balance entry or CSV import)

Data model:

- Monthly balance snapshots (auto-parsed or manually entered).
- Transfers between own accounts shown as flows, not income/expense.
- Investment gains tracked separately from earned income.

**3.2 — Net Worth tab**

New dashboard tab:

- Line chart: net worth over time (all accounts summed).
- Stacked area chart: breakdown by account type.
- Month-over-month change: how much came from income vs. investment gains.

**3.3 — Savings rate (real)**

Current savings rate = `(income - expenses) / income`. This is correct for
spending analysis. But the "real" savings rate should account for actual money
saved:

- Real savings rate = `Σ(transfers to savings/investment) / income`
- Show both metrics side by side.

### Phase 4 — AI-Powered Insights

> Goal: Turn data into actionable advice.

**4.1 — Dashboard summary generation**

Generate a structured summary of the dashboard state at different levels:

- **Level 1 — Headline** (1 paragraph): "You earned $X, spent $Y, saved Z%.
  Biggest categories: Dining ($A), Rent ($B). vs. last month: spending up/down
  N%."
- **Level 2 — Category deep-dive** (1 page): per-category trends, anomalies,
  month-over-month changes, recurring charge updates.
- **Level 3 — Full data export** (structured JSON): all transactions,
  category totals, monthly time series — suitable for an AI agent to analyse.

**4.2 — Monthly advice agent**

Feed the Level 2/3 summary to Claude and ask for:

- Top 3 areas to cut spending.
- Subscription audit (unused or duplicated services).
- Savings rate trajectory and goal tracking.
- Anomaly detection (unusual charges, missed payments).

Prompt engineering matters here — the agent should be specific and
actionable, not generic "spend less on dining" advice.

---

## Should We Stay on Streamlit?

**Yes, for now.** Here's the tradeoff analysis:

### Streamlit Strengths (for this project)

- **Speed of iteration**: We went from zero to working dashboard in one
  session. Adding tabs, charts, filters is trivial.
- **Free hosting**: Streamlit Community Cloud deploys from GitHub in minutes.
- **No frontend code**: No React/Vue/JS build tooling, no API layer.
- **Data-native**: Built for pandas DataFrames and Plotly charts.
- **Good enough for 2 users**: You and your friend.

### When to consider migrating

| Trigger | Alternative |
|---------|------------|
| Need real auth (more than 2 users) | Add FastAPI backend + simple React frontend |
| Need persistent DB with complex queries | Keep Streamlit but add SQLAlchemy + Postgres |
| Need mobile-friendly responsive UI | React/Next.js frontend |
| Want offline/desktop app | Electron or Tauri with a Python backend |
| Performance issues (>100k transactions) | Move computation to backend, paginate |

### Recommendation

- **Phases 1–3**: Stay on Streamlit. Add SQLite for persistence. Use
  `st.data_editor` for inline editing. Keep deploying to Community Cloud.
- **Phase 4**: Still Streamlit — just add a Claude API call behind a button.
- **Only migrate if**: You want to share this with more than ~5 people, or
  you want a mobile-friendly experience.

The biggest risk with Streamlit is the re-run model (entire script re-executes
on every interaction). This is fine for <10k transactions but can feel sluggish
with large datasets. Caching (`@st.cache_data`) and session state mitigate
this.

---

## Implementation Order (Suggested)

```
Now     → Phase 1.2 (modular rules — quick win, high impact)
        → Phase 1.3 (recurring/subscription detection)
Next    → Phase 1.1 (CC reconciliation — correctness)
        → Phase 2.1 (SQLite persistence)
Then    → Phase 2.3 (editable grid)
        → Phase 3.1 (savings/investment accounts)
        → Phase 3.2 (net worth tab)
Later   → Phase 4.1 (summary generation)
        → Phase 4.2 (advice agent)
        → Phase 2.2 (user accounts — only if sharing broadly)
```

---

## Tech Stack

| Component | Current | Future |
|-----------|---------|--------|
| UI | Streamlit | Streamlit (migrate only if needed) |
| Charts | Plotly | Plotly |
| Data | pandas DataFrames (in-memory) | pandas + SQLite/Supabase |
| Parsing | Custom Python parsers | Same (no good library for bank CSVs) |
| Categorisation | Regex rules (hardcoded) | Configurable rule engine (JSON/DB) |
| AI | None | Claude Sonnet 4.6 via API |
| Hosting | Local | Streamlit Community Cloud |
| Auth | None | Invite codes → Supabase Auth (if needed) |
