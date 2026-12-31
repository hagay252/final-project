1.
# Northwind Cloud – Agentic Data Platform

An automated, documented, and governed data platform built on top of Northwind Cloud's production database using Claude Code, Supabase MCP, and Streamlit.

## Security & MCP Permissions (`.claude/settings.json`)
Because the agent connects directly to a live production database, permissions were configured intentionally following the principle of least privilege:

* **Allow (`allow`):** Read-only metadata and inspection tools (`list_tables`, `list_extensions`, `list_migrations`, `get_project`, `get_advisors`, `get_logs`) are pre-approved so the agent can explore the database structure without friction.
* **Ask (`ask`):** `execute_sql` requires explicit human approval before execution because it can run both read-only queries (`SELECT`) and data-modifying queries (`UPDATE`, `DELETE`, `INSERT`).
* **Deny (`deny`):** Destructive infrastructure and schema management tools (`apply_migration`, `create_project`, `pause_project`, `restore_project`) are completely blocked to prevent accidental data loss or downtime. Access to `eval/golden.yaml` is also denied to preserve evaluation integrity.

## Run the dashboard

`app.py` shows MRR, paying customers, trials, cash collected and revenue by month, read live from Supabase. The metrics are calculated in `metrics.py`, following `docs/semantic-layer.md`.

1. Install the packages: `python -m pip install -r requirements.txt`
2. In Supabase, open the project, click **Connect**, and copy the **Session pooler** connection string.
3. Create `.streamlit/secrets.toml` (ignored by git) with one line, using your database password. Percent-encode special characters in the password, for example `@` as `%40`:

   ```toml
   DATABASE_URL = "postgresql://..."
   ```

4. Start the app and open http://localhost:8501:

   ```
   python -m streamlit run app.py
   ```

To check the dashboard's numbers against the answer key:

```
python scripts/export_dashboard_results.py
cd eval
python run_eval.py ../results-dashboard.yaml
```

Consistency shows `INCOMPLETE`, because those questions test how Claude handles rephrasing and do not apply to a dashboard.

<!-- Dashboard screenshot goes here: ![Dashboard](docs/dashboard.png) -->
