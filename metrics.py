"""Northwind Cloud metrics, as defined in docs/semantic-layer.md.

This is the only place in the dashboard where a metric is calculated.
"""

import os
import tomllib
from pathlib import Path

import psycopg

SECRETS = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"

# One statement, so every number comes from the same snapshot of the data.
# Months stop at March 2026: later ones have no invoices or usage behind them
# (semantic layer, "Data coverage").
METRICS_SQL = """
with months as (
  select d::date as month_start,
         (d + interval '1 month' - interval '1 day')::date as month_end
  from generate_series(date '2026-01-01', date '2026-03-01', interval '1 month') d
),
terms as (  -- no internal accounts; annual amounts normalized to one month
  select s.subscription_code, s.account_code, a.company_name, s.status,
         s.started_on, s.ended_on,
         case s.billing_interval
           when 'monthly' then s.amount
           when 'annual'  then s.amount / 12
         end as monthly_value,
         (s.status in ('active', 'past_due')
          or (s.status in ('cancelled', 'churned') and s.ended_on is not null)) as is_paid
  from subscriptions s
  join accounts a on a.account_code = s.account_code
  where a.is_internal = false
),
live as (  -- terms live on the last day of each month
  select m.month_start, t.*
  from months m
  join terms t on t.started_on <= m.month_end
              and (t.ended_on is null or t.ended_on >= m.month_end)
),
recurring as (
  select month_start,
         round(sum(monthly_value) filter (where is_paid), 2) as mrr,
         count(distinct account_code) filter (where is_paid) as paying_customers,
         count(distinct account_code) filter (where status = 'trial') as trial_accounts
  from live
  group by month_start
),
billing as (
  select m.month_start,
         sum(i.total_amount) as cash_collected,
         sum(i.total_amount - i.tax_amount) as net_paid_revenue
  from months m
  join invoices i on i.invoice_date between m.month_start and m.month_end
  join terms t on t.subscription_code = i.subscription_code
  where i.payment_status = 'paid'
  group by m.month_start
),
monthly as (
  select m.month_start,
         coalesce(r.mrr, 0) as mrr,
         coalesce(r.paying_customers, 0) as paying_customers,
         coalesce(r.trial_accounts, 0) as trial_accounts,
         coalesce(b.cash_collected, 0) as cash_collected,
         coalesce(b.net_paid_revenue, 0) as net_paid_revenue
  from months m
  left join recurring r using (month_start)
  left join billing b using (month_start)
),
customers as (
  select month_start, company_name, round(sum(monthly_value), 2) as mrr
  from live
  where is_paid
  group by month_start, account_code, company_name
)
select (select json_agg(x order by x.month_start) from monthly x) as monthly,
       (select json_agg(x order by x.month_start, x.mrr desc) from customers x) as customers,
       (select count(*) from accounts) as account_rows,
       (select count(*) from subscriptions
        where currency is distinct from 'USD'
           or billing_interval is null or billing_interval not in ('monthly', 'annual')
           or status is null
           or status not in ('active', 'past_due', 'trial', 'cancelled', 'churned'))
         + (select count(*) from invoices
            where currency is distinct from 'USD'
               or payment_status is null
               or payment_status not in ('paid', 'open', 'refunded', 'void'))
         as undefined_rows
"""


class MetricsError(Exception):
    """The metrics could not be read. The message is safe to show to users."""


def database_url():
    """Return DATABASE_URL from the environment or .streamlit/secrets.toml, or None."""
    url = os.environ.get("DATABASE_URL")
    if not url and SECRETS.exists():
        try:
            url = tomllib.loads(SECRETS.read_text(encoding="utf-8-sig")).get("DATABASE_URL")
        except tomllib.TOMLDecodeError:
            raise MetricsError(".streamlit/secrets.toml is not valid TOML.") from None
    return url or None


def load_metrics(url):
    """Return monthly, customers, account_rows and undefined_rows."""
    try:
        # prepare_threshold=None also works through Supabase's transaction pooler.
        with psycopg.connect(
            url, sslmode="require", connect_timeout=10, prepare_threshold=None,
            row_factory=psycopg.rows.dict_row,
        ) as connection:
            connection.read_only = True
            result = connection.execute(METRICS_SQL).fetchone()
    except psycopg.Error as error:
        # The driver's message can include connection details, so leave it out.
        raise MetricsError(
            f"Could not read from the database ({type(error).__name__}). Check DATABASE_URL."
        ) from None
    if not result["account_rows"]:
        raise MetricsError(
            "The database returned no accounts. Row-level security is probably hiding "
            "every row from this database user."
        )
    return result
