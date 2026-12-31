# Northwind Cloud data platform

## Data questions
- **Read [docs/semantic-layer.md](docs/semantic-layer.md) before writing any SQL.** It is the source of truth for metrics, statuses, joins, and data quirks. Use its definitions as written.
- If it doesn't cover a question, say so and state your assumption. Add new definitions there, not here.
- Get every number by querying the live database, never from memory or from files in the repo.

## Database
- Use the Supabase project **`final project`**, through the project's `supabase` MCP server (configured in `.mcp.json`). Do not use any other Supabase project or connector.
- Run `SELECT` queries only. This is treated as a production database.
- Do not fix the bad rows in `usage_daily`. They are there for the data-quality check.

## Evaluation integrity
- Never open `eval/golden.yaml`, by any tool.
- When answering questions from `eval/questions.yaml`, do not open `schema.sql`. Its closing comment contains the answers.
