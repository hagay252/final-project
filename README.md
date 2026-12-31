# Northwind Cloud – Agentic Data Platform

## What This Is
Raw SaaS databases store technical events—rows, foreign keys, and timestamps—not business answers, causing analysts to produce conflicting numbers when they forget to normalize annual contracts into monthly recurring revenue (MRR), exclude trial users, or filter out internal test accounts. **Northwind Cloud's Agentic Data Platform** connects **Claude Code** and a live **Streamlit** dashboard to Supabase on top of a governed semantic layer, giving analysts reliable self-service answers, automated data-quality monitoring, and hard guardrails against accidental production damage.

![Northwind Cloud Dashboard](docs/dashboard.png)

---

## Architecture

```text
+-------------------------------------------------------------------+

|                        Analyst / Engineer                         |
+-------------------+-------------------------------+---------------+

                    |                               |
          Natural Language / CLI             Live Browser UI
                    v                               v
+-----------------------------------+   +---------------------------+

|            Claude Code            |   |    Streamlit Dashboard    |
|  - CLAUDE.md & Semantic Layer     |   |    (app.py / metrics.py)  |
|  - Custom Skill (.claude/skills)  |   +-------------+-------------+
|  - Headless Monitor (claude -p)   |                 |
+-----------------+-----------------+                 |

                  |                                   |
                  v                                   |
+-----------------------------------+                 |

|     PreToolUse Guard Hook         |                 |
|  Blocks DROP/DELETE/UPDATE/ALTER  |                 |
+-----------------+-----------------+                 |

                  | (Read-Only SQL)                   | (Read-Only SQL)
                  v                                   v
+-------------------------------------------------------------------+

|                    Supabase (Production Postgres)                 |
|        accounts  |  subscriptions  |  invoices  |  usage_daily    |
+-------------------------------------------------------------------+
```

---

## How to Run It

1. **Clone the repository:**
   ```bash
   git clone <YOUR_REPO_URL>
   cd <YOUR_REPO_FOLDER>
   ```
2. **Install dependencies:**
   ```bash
   python -m pip install -r requirements.txt
   ```
3. **Connect to Supabase:**
   In Supabase, open the project, click **Connect**, and copy the connection string. Create `.streamlit/secrets.toml` (ignored by git) with your database password (percent-encode special characters like `@` as `%40`):
   ```toml
   DATABASE_URL = "postgresql://..."
   ```
4. **Run the verification checks:**
   * **Semantic layer evaluation (`5/5 PASS`):**
     ```bash
     cd eval && python run_eval.py ../results.yaml
     ```
   * **Unattended data-quality check (`usage_daily`):**
     ```bash
     python scripts/check_usage_daily.py
     ```
5. **Start the live dashboard** (opens at `http://localhost:8501`):
   ```bash
   python -m streamlit run app.py
   ```
   *(Optional)* Verify dashboard numbers directly against the evaluation key:
   ```bash
   python scripts/export_dashboard_results.py
   cd eval && python run_eval.py ../results-dashboard.yaml
   ```

---

## Components & Why They Exist

* **Semantic Layer (`docs/semantic-layer.md` & `CLAUDE.md`):** Defines table grains, join paths, and business logic (annual-to-monthly MRR normalization, trial exclusion, internal account filtering). **Without it:** Every query risks double-counting rows or inflating revenue with non-paying accounts.
* **Least-Privilege MCP Permissions (`.claude/settings.json`):** Pre-approves metadata inspection, gates `execute_sql` behind explicit approval, and hard-denies schema/project mutations (`apply_migration`, `pause_project`, etc.). **Without it:** An overly eager agent could alter production tables or modify infrastructure.
* **Deterministic `PreToolUse` Guard Hook (`.claude/hooks/block_destructive_sql.py`):** Intercepts every SQL tool call before execution and blocks `DROP`, `DELETE`, `TRUNCATE`, `ALTER`, `UPDATE`, `INSERT`, `GRANT`, and `REVOKE` with exit code `2`. **Without it:** Prompt instructions alone can be bypassed or forgotten during complex multi-step tasks, risking irreversible data loss.
  * *Verified in a fresh session:* Attempting to delete a row triggered `BLOCKED: Destructive SQL queries are forbidden by PreToolUse hook.` before reaching Supabase.
* **Reusable Skill (`.claude/skills/`):** Encapsulates repeatable metric verification against `docs/semantic-layer.md` into a single command. **Without it:** Analysts have to manually re-explain audit rules every time they sanity-check a number.
* **Scheduled Headless Monitor (`scripts/check_usage_daily.py`):** Runs `claude -p` with strict guardrails (read-only tool allowlist, turn cap, timeout, low-cost model, structured JSON output, and `exit 1` on anomalies). **Without it:** Silent upstream pipeline bugs corrupt executive dashboards before anyone notices.
  * *Verified unattended run:* Executed via OS scheduler on `2026-12-31T14:07:18+02:00`, audited 16 rows in `usage_daily`, exited with `exit_code: 1`, and caught 4 anomalies (`negative_seats: -5` on `ACC-1002`, `missing_date` on `ACC-1003`, `missing_seats` on `ACC-1004`, and `unknown_account` `ACC-9999`). The scheduled OS task was unregistered immediately afterward (`schtasks /query` verified clean) to prevent ongoing API costs.
* **Live Dashboard (`app.py` & `metrics.py`):** Reads live Supabase data using the exact semantic rules (planned upfront in `docs/dashboard-plan.md`). **Without it:** Stakeholders rely on static exports that go stale immediately.

---

## Limitations & What I Would Build Next

* **Cold-Start Cross-Session Evals:** The current `5/5` evaluation tested MRR rephrasing within a single session. Next, I would run each phrasing in an isolated subprocess to test true zero-context consistency.
* **Mid-Month Proration & Churn Edge Cases:** Current metrics evaluate clean monthly/quarterly snapshots; production billing requires handling mid-month upgrades, downgrades, refunds, and partial-month proration.
* **Alert Routing on Non-Zero Exit Codes:** Connect `scripts/check_usage_daily.py` to a CI/CD runner (e.g., GitHub Actions) that posts structured JSON findings directly to a Slack webhook whenever `exit_code == 1`.
* **Negative / Out-of-Scope Testing:** Expand `eval/questions.yaml` with unanswerable questions (e.g., CAC or ad spend) to verify the agent explicitly declines rather than hallucinating proxies.