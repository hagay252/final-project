"""Streamlit dashboard for Northwind Cloud. Metrics are calculated in metrics.py.

Run with: python -m streamlit run app.py
"""

import altair as alt
import pandas as pd
import streamlit as st

import metrics

BLUE = "#257de0"


@st.cache_data(ttl=600, show_spinner="Querying Supabase...")
def load(_url):  # the underscore keeps the credential out of Streamlit's cache key
    return metrics.load_metrics(_url)


def month_chart(data, column, title, mark):
    base = alt.Chart(data).encode(
        x=alt.X("month:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{column}:Q", title=None, axis=alt.Axis(format="$,.0f", tickCount=5)),
        tooltip=[
            alt.Tooltip("month:N", title="Month"),
            alt.Tooltip(f"{column}:Q", title=title, format="$,.2f"),
        ],
    )
    if mark == "line":
        marks = base.mark_line(
            color=BLUE, strokeWidth=2, point=alt.OverlayMarkDef(size=80, color=BLUE)
        )
    else:
        marks = base.mark_bar(
            color=BLUE, size=24, cornerRadiusTopLeft=4, cornerRadiusTopRight=4
        )
    # Below the line's points, but above the bars.
    labels = base.mark_text(dy=18 if mark == "line" else -12, fontSize=12, color="gray").encode(
        text=alt.Text(f"{column}:Q", format="$,.0f")
    )
    return (marks + labels).properties(height=280)


def with_dollars(table, columns):
    """Format money in Python, so the $ does not move with the browser's locale."""
    return table.style.format("${:,.2f}", subset=columns)


st.set_page_config(page_title="Northwind Cloud metrics", page_icon="📊", layout="wide")
st.title("Northwind Cloud: business metrics")

try:
    url = metrics.database_url()
    if url is None:
        st.error("No database connection is configured. Add DATABASE_URL to "
                 ".streamlit/secrets.toml, then reload this page.")
        st.stop()
    data = load(url)
except metrics.MetricsError as error:
    st.error(str(error))
    st.stop()

if data["undefined_rows"]:
    st.warning(
        f"{data['undefined_rows']} row(s) have a currency, status or billing interval that "
        "docs/semantic-layer.md does not define. The numbers below may be wrong."
    )

monthly = pd.DataFrame(data["monthly"])
monthly["month"] = pd.to_datetime(monthly["month_start"]).dt.strftime("%b %Y")
customers = pd.DataFrame(data["customers"], columns=["month_start", "company_name", "mrr"])

month = st.selectbox("Month", monthly["month"], index=len(monthly) - 1, width=200)
position = int(monthly.index[monthly["month"] == month][0])
now = monthly.loc[position]


def change(column, template):
    """Change since the previous month, or None if there is none to show."""
    if position == 0:
        return None
    difference = now[column] - monthly.loc[position - 1, column]
    return template.format(difference) if difference else None


mrr, paying, trials, cash = st.columns(4)
mrr.metric(
    "MRR", f"${now['mrr']:,.2f}", change("mrr", "{:+,.2f}"),
    help="Paid terms live on the last day of the month, before tax. "
         "Annual contracts are divided by 12.",
)
paying.metric(
    "Paying customers", f"{now['paying_customers']}", change("paying_customers", "{:+d}"),
    help="Accounts with at least one live paid term. Trials do not count.",
)
trials.metric(
    "Accounts on trial", f"{now['trial_accounts']}", change("trial_accounts", "{:+d}"),
    delta_color="off",
)
cash.metric(
    "Cash collected, Q1 2026", f"${monthly['cash_collected'].sum():,.2f}",
    help="Paid invoices from January to March, including tax. "
         "This does not change with the selected month.",
)
st.caption("Changes are against the previous month. Internal accounts are excluded everywhere.")

left, right = st.columns(2)
with left:
    st.subheader("MRR by month")
    st.altair_chart(month_chart(monthly, "mrr", "MRR", "line"), width="stretch")
with right:
    st.subheader("Net paid revenue by month")
    st.altair_chart(
        month_chart(monthly, "net_paid_revenue", "Net paid revenue", "bar"), width="stretch"
    )
    st.caption("Paid invoices before tax, by invoice date. "
               "Annual invoices count in full in the month they are billed.")

left, right = st.columns(2)
with left:
    st.subheader(f"MRR by customer, {month}")
    st.dataframe(
        with_dollars(
            customers.loc[customers["month_start"] == now["month_start"],
                          ["company_name", "mrr"]],
            ["mrr"],
        ),
        hide_index=True,
        column_config={"company_name": "Customer", "mrr": "MRR"},
    )
with right:
    st.subheader("All months")
    st.dataframe(
        with_dollars(
            monthly[["month", "mrr", "paying_customers", "trial_accounts",
                     "cash_collected", "net_paid_revenue"]],
            ["mrr", "cash_collected", "net_paid_revenue"],
        ),
        hide_index=True,
        column_config={
            "month": "Month",
            "mrr": "MRR",
            "paying_customers": "Paying",
            "trial_accounts": "Trials",
            "cash_collected": "Cash (incl. tax)",
            "net_paid_revenue": "Net revenue",
        },
    )

st.caption("Data covers January to March 2026. Definitions: docs/semantic-layer.md.")
