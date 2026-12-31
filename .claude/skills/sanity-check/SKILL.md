---
name: sanity-check
description: Independently verify a Northwind Cloud business metric or number (MRR, ARR, ARPA, paying customers, trials, cash collected, revenue, churn, usage) by computing it two different ways against the live Supabase database, auditing edge cases, and giving a verdict on whether it can be trusted. Use when the user runs /sanity-check or asks to verify, double-check, or validate a figure.
argument-hint: "<metric> <period> [claimed value]"
---

# Sanity check

Verify this metric or number: **$ARGUMENTS**

If the metric or period is missing and the conversation doesn't make it clear, ask for it. If a value was claimed (for example `MRR March 2026 = 1500`), test that value. If not, verify the figure you compute.

## Ground rules

- Run `SELECT` queries only, through the project's `supabase` MCP server (`mcp__supabase__execute_sql`). Never change data, including known bad rows.
- Every number must come from a query run during this check. Never reuse numbers from memory, earlier in the conversation, or repo files such as `results.yaml`.
- Never open `eval/golden.yaml` or `schema.sql`.
- Do not adjust a method to make the numbers agree. A disagreement is a finding.

## Step 1: Read the definition

Read `docs/semantic-layer.md` in full. Note the metric's definition, unit, period rule, exclusions, and any gotchas that apply. If the metric is not defined there, say so and state the assumption you are using.

## Step 2: Compute the figure two independent ways

**Method A** is the semantic layer's own SQL, with only the period or customer changed.

**Method B** must reach the same metric by a different route, so that a mistake in A would not automatically repeat in B. Reformatting A's query, or wrapping it in a CTE, is not independent. Apply the same business definition, but change the logic:

| Metric | Method B |
|---|---|
| MRR, ARR | Roll-forward: add the monthly value of every paid term started by month end, then subtract those that ended before month end |
| ARPA | Roll-forward MRR ÷ Method B paying customers |
| Paying customers, trials | Start from `accounts` and test each one with `exists`, instead of joining and using `count(distinct)` |
| Cash collected, revenue | Total all invoices in the period, then subtract internal, open, refunded, and void amounts. For net revenue, also subtract tax |
| Churn | Compare the sets of paying accounts live at consecutive dates, instead of looking for ended terms |
| Usage | Aggregate per account and day first, then roll up |

**Never calculate MRR from invoices, or cash from subscriptions.** The semantic layer forbids it, and the two measure different things. The other table is useful as **supporting evidence** instead:

- For MRR, check that each counted term's latest non-void invoice, before tax, equals its contracted `amount`.
- For cash, check that each paid invoice belongs to a real, non-internal term and falls within its dates.

Report this as a reconciliation, not as a third value for the metric.

If both methods read the same table, say so: they can catch logic errors, but not wrong source data.

## Step 3: Audit the edge cases

Run queries for each check. Report the number of rows found and the effect on the metric, not just "checked".

1. **Duplicates:** does any join repeat rows? Compare `count(*)` with `count(distinct <business key>)` after joining. Also look for overlapping terms on the same account and plan.
2. **NULLs:** count NULLs in every column the metric uses. A NULL `ended_on` is normal and means the term is open.
3. **Statuses:** list the rows and amounts by status, and confirm that trial, cancelled, churned, refunded, open, and void rows are treated as the semantic layer says. Flag any status or billing interval it doesn't list.
4. **Internal accounts:** show how much they would have added.
5. **Date boundaries:** list rows that start, end, or are billed on or next to the period's first and last days. Confirm the inclusive or exclusive rule, and that the period is inside the documented data coverage.

Mark a check "not applicable" with a reason if it doesn't fit the metric.

## Step 4: Report

Reply in the user's language, and keep it short:

1. **Verdict first**, in one line:
   - ✅ **Can be trusted:** the methods agree to the cent (or exactly, for counts), any claimed value matches, and no edge case is unresolved.
   - ⚠️ **Trust with caution:** the methods agree, but there is an unresolved issue. Name it.
   - ❌ **Cannot be trusted:** the methods disagree, the claimed value is wrong, or a check could not be completed.
2. **Numbers:** a table with Method A, Method B, the difference, and any claimed value, including units and period.
3. **Edge cases:** a table with each check, what was found, and its effect.
4. **Limits:** what this check could not prove.

If the numbers disagree, find the specific rows responsible and list them. If a query fails or is denied, say which one, and do not give a ✅ verdict.
