1.
# Northwind Cloud – Agentic Data Platform

An automated, documented, and governed data platform built on top of Northwind Cloud's production database using Claude Code, Supabase MCP, and Streamlit.

## Security & MCP Permissions (`.claude/settings.json`)
Because the agent connects directly to a live production database, permissions were configured intentionally following the principle of least privilege:

* **Allow (`allow`):** Read-only metadata and inspection tools (`list_tables`, `list_extensions`, `list_migrations`, `get_project`, `get_advisors`, `get_logs`) are pre-approved so the agent can explore the database structure without friction.
* **Ask (`ask`):** `execute_sql` requires explicit human approval before execution because it can run both read-only queries (`SELECT`) and data-modifying queries (`UPDATE`, `DELETE`, `INSERT`).
* **Deny (`deny`):** Destructive infrastructure and schema management tools (`apply_migration`, `create_project`, `pause_project`, `restore_project`) are completely blocked to prevent accidental data loss or downtime. Access to `eval/golden.yaml` is also denied to preserve evaluation integrity.