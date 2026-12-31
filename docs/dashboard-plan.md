# Step 7: Streamlit dashboard for Northwind Cloud

## Context
The project has a governed semantic layer and a verified set of answers, but no way to see the metrics without asking Claude. Step 7 adds a small Streamlit dashboard that reads live from Supabase and applies `docs/semantic-layer.md` exactly, so its numbers match the evaluated ones. It also provides the screenshot for `README.md`.

An earlier draft of `app.py` was deleted at the user's request. This plan starts fresh.

## Constraints
- `docs/semantic-layer.md` is the only source for metric definitions.
- The database is production: `SELECT` only, in a read-only transaction.
- Claude never opens `eval/golden.yaml` and never runs `eval/run_eval.py`, because its scorecard prints the gold answers. **The user runs the grader.**
- `schema.sql` stays closed, because it contains the eval answers.
- No credentials in code, git or chat.

## Files

| File | Purpose |
|---|---|
| `docs/dashboard-plan.md` | This plan, saved first |
| `metrics.py` | Connection, SQL and data checks. No Streamlit code, so the numbers can be tested without the UI |
| `app.py` | Streamlit page. Displays what `metrics.py` returns and defines no metrics |
| `scripts/export_dashboard_results.py` | Writes the dashboard's numbers in the grader's format |
| `requirements.txt` | `streamlit`, `psycopg[binary]`, `pandas`, `altair` |
| `README.md` | Short "Run the dashboard" section, with a place for the screenshot |

`.streamlit/secrets.toml` is created by the user and is already in `.gitignore`.

## Business rules and where they are enforced
All rules live in SQL in `metrics.py`, in shared CTEs that every query reuses.

| Rule | Implementation |
|---|---|
| Exclude internal accounts | Join `accounts`, `is_internal = false`, in the base CTE |
| Normalize annual contracts | `case billing_interval when 'monthly' then amount when 'annual' then amount / 12 end` |
| Trials are never revenue | MRR and paying customers count `active` and `past_due`, plus `cancelled` / `churned` only with an `ended_on` date |
| Month snapshot | Term is live on the last day of the month; `ended_on` is inclusive |
| Count customers, not terms | `count(distinct account_code)` |
| Cash collected | `sum(total_amount)` on `paid` invoices, by `invoice_date`, including tax |
| Revenue over time | Net paid revenue: `sum(total_amount - tax_amount)` on `paid` invoices |
| MRR and cash stay separate | Separate CTEs. Subscription amounts are never summed across an invoice join |
| Data coverage | January to March 2026 only, with March as the default |

## Page layout
1. Month selector.
2. Headline numbers: MRR, paying customers and accounts on trial for the chosen month; cash collected for Q1 2026.
3. Two single-axis charts: MRR by month, net paid revenue by month.
4. Two tables: MRR by customer for the chosen month, and all metrics by month.

A note under the revenue chart explains that annual invoices count in full in the month they are billed.

**Failing safely:** the page shows an error, never zeros, if the connection is missing or fails, or if `accounts` returns no rows (row-level security hides everything from a user without access). It warns if a currency, status or billing interval appears that the semantic layer does not define.

## Database connection
The project's MCP connection uses Claude's own login, which a Streamlit app cannot use. The app needs a Postgres connection string.

1. In Supabase, open project `final project`, click **Connect**, and copy the **Session pooler** string.
2. Create `.streamlit/secrets.toml` with `DATABASE_URL = "postgresql://..."`, including the password.

The app connects over SSL and opens a read-only transaction. That guards against mistakes in the app, but the default `postgres` login itself can still write. A dedicated read-only database user would be safer. Creating one changes the database, so it is optional and the user's to run.

## Steps
1. Save this plan to `docs/dashboard-plan.md`.
2. Write `metrics.py`. Run its exact SQL through the project's `supabase` MCP server and compare with the expected values below. Stop if any differ.
3. Write `app.py`, the export script and `requirements.txt`. The packages are already installed.
4. Test the page without credentials, using the live query results as input.
5. User adds `DATABASE_URL`. Run the app against the live database.
6. Export the dashboard's numbers. User runs the grader.
7. Add the README section and commit only the files above to the existing `dashboard` branch. `data-helpers-hook.log` is currently staged and stays out of the commit. No push.

If `DATABASE_URL` is not ready at step 5, the code can still be committed, with the live run reported as not yet tested.

## Verification

**Expected values**, from a live query today, matching `results.yaml`:

| Metric | Expected | Eval id |
|---|---|---|
| MRR, March 2026 | 1,394.00 | q1 |
| Vertex Logistics MRR, March 2026 | 800.00 (from `results.yaml`; to be queried in step 2) | q2 |
| Paying customers, March 2026 | 4 | q3 |
| Cash collected, Q1 2026 | 13,428.09 | q4 |
| Accounts on trial, March 2026 | 2 | q5 |

Monthly values to match:

| Month | MRR | Paying | Trials | Net paid revenue |
|---|---|---|---|---|
| January | 1,389.00 | 5 | 0 | 10,189.00 |
| February | 1,539.00 | 5 | 2 | 739.00 |
| March | 1,394.00 | 4 | 2 | 549.00 |

**Page tests** (Streamlit's `AppTest`): normal data, month switching, missing connection, failed connection, zero accounts, and an unknown currency or status. Also check a rendered screenshot for layout problems.

**Match against `golden.yaml`**, run by the user:
```powershell
python scripts\export_dashboard_results.py
cd eval
python run_eval.py ..\results-dashboard.yaml
```
Target: accuracy 5/5. The consistency check covers three phrasings of one question to Claude, which a dashboard does not have. The export leaves those out, so the grader shows `INCOMPLETE` for consistency, as expected. `results-dashboard.yaml` is not committed, and `results.yaml` is not changed.

## Running it
```powershell
python -m streamlit run app.py
```
Open http://localhost:8501, take the screenshot, and stop the app with Ctrl+C.
