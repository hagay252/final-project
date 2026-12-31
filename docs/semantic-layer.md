# Northwind Cloud: semantic layer

The source of truth for what the data means and how each metric is calculated.
Northwind Cloud is a B2B SaaS business that sells seat-based subscriptions.
The database is Supabase Postgres, schema `public`, with five tables.

Where a rule is marked **[convention]**, neither the schema nor the data settles it. It is a choice made in this document so that everyone gets the same answer.

## Rules that apply to every query

1. **Exclude internal accounts.** Join to `accounts` and filter `is_internal = false`, for every business metric.
2. **MRR comes from `subscriptions`, cash comes from `invoices`.** Never calculate one from the other.
3. **Divide annual amounts by 12** before adding them to monthly amounts.
4. **Trials are not paying.** They never count toward MRR, ARR, or paying customers.
5. **Count accounts, not subscriptions,** when asked about customers: `count(distinct account_code)`.
6. **Give one headline number** with its unit and period. Mention alternatives only if asked.

## Tables and their grain

| Table | One row is | Notes |
|---|---|---|
| `accounts` | One customer organization | Includes internal demo/test tenants, flagged by `is_internal` |
| `plans` | One plan in the catalog | `list_price_monthly` is the rack rate, not what customers pay |
| `subscriptions` | One subscription **term** (one account on one plan for one period) | An account can have several, one after another (upgrade) or at the same time |
| `invoices` | One billing document for one subscription term | Not one payment, and not one line item |
| `usage_daily` | Intended: one account on one day | Not enforced, and contains invalid rows (see Gotchas) |

### Key columns

**`accounts`**: `account_code`, `company_name`, `signup_date`, `region` (`US`, `DE`), `is_internal`.

**`plans`**: `plan_code` (`STARTER`, `BUSINESS`, `ENTERPRISE`), `plan_name`, `list_price_monthly`, `included_seats`.

| Plan | List price per month | Included seats |
|---|---|---|
| `STARTER` | 49.00 | 5 |
| `BUSINESS` | 199.00 | 25 |
| `ENTERPRISE` | 899.00 | 250 |

**`subscriptions`**
- `amount`: contracted price for **one billing interval**, before tax. For an annual term this is the full year.
- `billing_interval`: `monthly` or `annual`.
- `started_on`: first day of the term.
- `ended_on`: last day of the term, **inclusive**. `NULL` means the term is still open.
- `status`: the term's **current** status, not its history.

**`invoices`**
- `total_amount`: amount billed, **including** tax.
- `tax_amount`: the tax part of `total_amount`. The pre-tax amount is `total_amount - tax_amount`.
- `invoice_date`: date billed. There is no payment date.
- `payment_status`: see Status vocabulary.

**`usage_daily`**: `account_code`, `usage_date` (nullable), `active_seats` (nullable).

## Join keys

Tables join on the text `*_code` columns. The numeric `*_id` columns are primary keys only, and no table references them.

| Table | Primary key | Unique business key |
|---|---|---|
| `accounts` | `account_id` | `account_code` |
| `plans` | `plan_id` | `plan_code` |
| `subscriptions` | `subscription_id` | `subscription_code` |
| `invoices` | `invoice_id` | `invoice_code` |
| `usage_daily` | `usage_id` | none |

| From | To | Enforced foreign key? |
|---|---|---|
| `subscriptions.account_code` | `accounts.account_code` | Yes |
| `subscriptions.plan_code` | `plans.plan_code` | Yes |
| `invoices.subscription_code` | `subscriptions.subscription_code` | Yes |
| `usage_daily.account_code` | `accounts.account_code` | **No**, unknown codes exist |

- `invoices` has no `account_code`. Reach the account through `subscriptions`.
- Do not join `subscriptions` to `invoices` and then sum `subscriptions.amount`. Each term repeats once per invoice.
- Do not join `usage_daily` to `subscriptions` without aggregating first. Accounts with several terms repeat.

## Status vocabulary

These are all the values present in the database. The columns are free text with no check constraint, so report any new value instead of guessing its meaning.

### `subscriptions.status`

| Status | Meaning | Counts toward MRR and paying customers? |
|---|---|---|
| `active` | Live, paying contract | **Yes**, while live |
| `past_due` | Payment is failing, but the contract is still live | **Yes**, while live |
| `trial` | Evaluating, not paying yet. `amount` is the future price | **No**, never |
| `cancelled` | Term closed. In the data, this is a plan change where a new term follows | Only for months before it ended |
| `churned` | Term closed and the customer left | Only for months before it ended |

There is no `paused` status.

### `invoices.payment_status`

| Status | Meaning | Counts as cash collected? |
|---|---|---|
| `paid` | Paid | **Yes** |
| `open` | Billed, not yet paid | No, it is a receivable |
| `refunded` | Money returned to the customer | No |
| `void` | Invoice cancelled, never owed | No, ignore it everywhere |

## Metric definitions

### When a term is live in a month

A month is measured as of its **last day** (`month_end`) **[convention]**. A term is live when:

```sql
started_on <= month_end and (ended_on is null or ended_on >= month_end)
```

The last-day snapshot avoids counting both the old and the new term in an upgrade month. There is no proration: a term live on the last day counts for its full monthly value.

### MRR (monthly recurring revenue)

**Synonyms:** "monthly recurring revenue", "recurring revenue", "recurring revenue we were running at", "run rate" when quoted per month.

**Definition:** the sum of each paid term's monthly value, for terms live on the last day of the month, excluding trials and internal accounts. It is in USD and before tax.

Monthly value of a term:
- `monthly` → `amount`
- `annual` → `amount / 12`

```sql
-- Change the date to the first day of the month you want.
with params as (
  select (date '2026-03-01' + interval '1 month' - interval '1 day')::date as month_end
)
select round(sum(case s.billing_interval
                   when 'monthly' then s.amount
                   when 'annual'  then s.amount / 12
                 end), 2) as mrr_usd
from subscriptions s
join accounts a on a.account_code = s.account_code
cross join params p
where a.is_internal = false
  and s.started_on <= p.month_end
  and (s.ended_on is null or s.ended_on >= p.month_end)
  and (s.status in ('active', 'past_due')
       or (s.status in ('cancelled', 'churned') and s.ended_on is not null));
```

- **One customer's MRR:** add `and a.company_name = '...'`. Sum all of that customer's live terms.
- **Why the last condition includes ended statuses:** `status` holds only today's value. A term that was paying in January and churned in February now reads `churned`, so filtering on `active` and `past_due` alone would understate January. The date condition removes these terms from later months.

**Worked example (invented numbers):**

| Term | Status | Interval | Amount | Live on last day? | Internal? | Monthly value |
|---|---|---|---|---|---|---|
| A | `active` | annual | 1,200 | Yes | No | 100 |
| B | `past_due` | monthly | 50 | Yes | No | 50 |
| C | `trial` | monthly | 199 | Yes | No | excluded |
| D | `active` | annual | 6,000 | Yes | Yes | excluded |
| E | `churned` | monthly | 80 | No, ended mid-month | No | excluded |
| | | | | | **MRR** | **150** |

### ARR (annual recurring revenue)

`ARR = MRR × 12`, for the same month. Do not sum only the annual contracts.

### Paying customers

The number of distinct accounts with at least one term that counts toward MRR. Use the MRR query with this select list:

```sql
select count(distinct s.account_code) as paying_customers
```

### ARPA (average revenue per account)

`MRR / paying customers`, for the same month.

### Accounts on trial

Distinct non-internal accounts with a `trial` term live on the last day of the month.

```sql
with params as (
  select (date '2026-03-01' + interval '1 month' - interval '1 day')::date as month_end
)
select count(distinct s.account_code) as accounts_on_trial
from subscriptions s
join accounts a on a.account_code = s.account_code
cross join params p
where a.is_internal = false
  and s.status = 'trial'
  and s.started_on <= p.month_end
  and (s.ended_on is null or s.ended_on >= p.month_end);
```

### Cash collected

**Synonyms:** "cash", "collected", "money received", "actually collected".

**Definition:** the sum of `total_amount` (**including tax**) on `paid` invoices, excluding internal accounts, placed in a period by `invoice_date`.

```sql
select sum(i.total_amount) as cash_collected_usd
from invoices i
join subscriptions s on s.subscription_code = i.subscription_code
join accounts a on a.account_code = s.account_code
where a.is_internal = false
  and i.payment_status = 'paid'
  and i.invoice_date >= date '2026-01-01'   -- period start
  and i.invoice_date <  date '2026-04-01';  -- day after period end
```

An annual invoice counts in full on its invoice date, so cash is uneven from month to month. `invoice_date` stands in for the payment date, which is not recorded.

### Revenue

"Revenue" alone is ambiguous. State which one you used:

| The question says | Use |
|---|---|
| Recurring, monthly, run rate | MRR |
| Collected, cash, received | Cash collected (includes tax) |
| Just "revenue" for a period | **Net paid revenue** **[convention]**: the cash query with `sum(i.total_amount - i.tax_amount)` |
| Billed, invoiced | `sum(total_amount)` where `payment_status <> 'void'` **[convention]**; refunded invoices are included because they were billed |
| Outstanding, unpaid, receivable | `sum(total_amount)` where `payment_status = 'open'` |

All of these exclude internal accounts. The database does not support recognized (accrual) revenue directly.

### Churn

A **churned customer** is a paying account whose last paid term ended, with no other paid term live the next day. The churn month is the month of `ended_on`. A plan change is not churn.

```sql
with params as (
  select date '2026-02-01' as month_start,
         (date '2026-02-01' + interval '1 month' - interval '1 day')::date as month_end
),
paid as (
  select s.*,
         case s.billing_interval
           when 'monthly' then s.amount
           when 'annual'  then s.amount / 12
         end as monthly_value
  from subscriptions s
  join accounts a on a.account_code = s.account_code
  where a.is_internal = false
    and (s.status in ('active', 'past_due')
         or (s.status in ('cancelled', 'churned') and s.ended_on is not null))
)
select count(distinct t.account_code)      as churned_customers,
       coalesce(sum(t.monthly_value), 0)   as churned_mrr_usd
from paid t
cross join params p
where t.ended_on between p.month_start and p.month_end
  and not exists (
    select 1 from paid n
    where n.account_code = t.account_code
      and n.started_on <= t.ended_on + 1
      and (n.ended_on is null or n.ended_on > t.ended_on)
  );
```

- **Customer churn rate** = churned customers ÷ paying customers at the end of the **previous** month **[convention]**.
- **MRR churn rate** = churned MRR ÷ MRR at the end of the **previous** month **[convention]**.
- **Timing:** a term that ends on the last day of a month still counts in that month's MRR. The churn belongs to that month, but MRR drops the month after.

### Usage

Use valid rows only: the date and seat count are present, seats are not negative, and the account exists and is not internal.

```sql
select u.account_code, a.company_name,
       round(avg(u.active_seats), 1) as avg_daily_active_seats,
       max(u.active_seats)           as peak_active_seats
from usage_daily u
join accounts a on a.account_code = u.account_code
where a.is_internal = false
  and u.usage_date is not null
  and u.active_seats >= 0            -- also removes NULL
  and u.usage_date >= date '2026-03-01'
  and u.usage_date <  date '2026-04-01'
group by u.account_code, a.company_name;
```

- `active_seats` is a daily level. **Never sum it across days.** Summing across accounts for one day is fine.
- **Seat utilization** = active seats ÷ total `included_seats` across the account's live terms on that day. Trial terms count here **[convention]**, because trial accounts use seats too.
- Accounts on trial appear in usage. Exclude them if the question is about paying customers.

## Gotchas and edge cases

### Money
- **Amounts are dollars, not cents.** They are stored as `numeric(12,2)`. Do not divide by 100.
- **All rows are USD today,** including the German customer. If another currency appears, report it separately, because there is no exchange-rate table.
- **Tax:** `subscriptions.amount` excludes it and `invoices.total_amount` includes it. Every current invoice is taxed at 17% of the pre-tax amount, but use `tax_amount` instead of assuming a rate.
- **Contract price differs from list price.** Many customers negotiated a discount, so never use `list_price_monthly` for MRR.

### Accounts and subscriptions
- **The internal account is large.** `ACC-9900` (Northwind Demo) has an `active` annual Enterprise term and a `paid` invoice. Leaving it in badly inflates MRR and cash. Filter on `is_internal`, not on the code or name.
- **One account can hold several live terms.** `ACC-1002` has Business and Starter terms open together. Both count toward MRR, as one customer.
- **An upgrade closes one term and opens another.** `ACC-1004` moved from Starter (`SUB-7004`, `cancelled`, ended 2026-02-14) to Business (`SUB-7005`, started 2026-02-15). This is not churn.
- **Status is not historical.** When a trial converts or a term ends, its earlier status is lost. A trial that ended without converting could look like an ended paid term, so check it for `paid` invoices.
- **`signup_date` is not the start of paying.** Use `subscriptions.started_on`.

### Invoices
- **An invoice can differ from the contract.** `INV-3016` is an odd-amount `void` invoice on an annual term. Ignore it.
- **Refunds have no separate row.** The original invoice changes to `refunded`, with no refund date and no partial amount.
- **Billing dates vary.** Terms bill on their own anniversary day, not always the 1st.

### Data coverage
- **Subscriptions start on 2026-01-01,** although accounts signed up from 2025. MRR before January 2026 cannot be calculated, and January's customers are not all new.
- **Invoices run from 2026-01-01 to 2026-03-20,** and dated usage covers only 2026-03-01 to 2026-03-05.
- **Later months are unreliable.** Open terms still return an MRR after March 2026, but no invoices or usage support it. For "current" or "latest" questions, use March 2026 and say so.
- **Usage is sparse.** Many days are missing, and some accounts have no rows. A missing row means unknown, not zero.

### Known bad rows in `usage_daily`

These are left in on purpose, for the scheduled data-quality check to find. **Filter them out of metrics, but do not fix or delete them.**

| Problem | Row |
|---|---|
| Negative seat count | `ACC-1002`, 2026-03-04 |
| Missing date | `ACC-1003`, no date |
| Missing seat count | `ACC-1004`, 2026-03-05 |
| Account not in `accounts` | `ACC-9999`, 2026-03-05 |

### Access
- **Row-level security is on for all five tables, with no policies.** A client using the publishable (anon) key gets zero rows and no error. The project's MCP connection can read the data and is read-only.

## Business glossary

| Term | Meaning at Northwind Cloud |
|---|---|
| **Account** | A customer organization, not a person |
| **Internal account** | A Northwind demo or test tenant, never part of reporting |
| **Paying customer** | A non-internal account with at least one live paid term, including `past_due` |
| **Subscription term** | One continuous period of one account on one plan at one price |
| **Live term** | A term that has started and has not ended on the date measured |
| **Trial** | An unpaid evaluation period |
| **Plan** | The product tier: Starter, Business, or Enterprise |
| **List price (rack rate)** | The catalog price before negotiation |
| **Contracted amount** | The negotiated price for one billing interval, before tax |
| **Billing interval** | How often the customer is billed: monthly or annual |
| **Normalization** | Converting an annual amount to a monthly value by dividing by 12 |
| **Past due** | Payment is failing, but the contract is still live |
| **Plan change** | One term closes and another opens for the same account; not churn |
| **Churn** | A paying account leaves with no replacement term |
| **Active seats** | Seats in use by an account on one day |
| **Included seats** | Seats that come with a plan |
| **Quarter** | Calendar quarter **[convention]**: Q1 is January to March |
