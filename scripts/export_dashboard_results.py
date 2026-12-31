"""Write the dashboard's numbers to results-dashboard.yaml for eval/run_eval.py.

Only q1-q5 are written. c1-c3 test how Claude handles rephrased questions, which
does not apply to a dashboard, so the grader reports consistency as INCOMPLETE.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import metrics  # noqa: E402


def main():
    try:
        url = metrics.database_url()
        if url is None:
            sys.exit("DATABASE_URL is not configured. See the README.")
        data = metrics.load_metrics(url)
    except metrics.MetricsError as error:
        sys.exit(str(error))

    march = next(m for m in data["monthly"] if m["month_start"] == "2026-03-01")
    vertex = sum(
        c["mrr"] for c in data["customers"]
        if c["month_start"] == "2026-03-01" and c["company_name"] == "Vertex Logistics"
    )
    results = {
        "q1": f"{march['mrr']:.2f}",
        "q2": f"{vertex:.2f}",
        "q3": march["paying_customers"],
        "q4": f"{sum(m['cash_collected'] for m in data['monthly']):.2f}",
        "q5": march["trial_accounts"],
    }
    text = "".join(f"{key}: {value}\n" for key, value in results.items())
    (ROOT / "results-dashboard.yaml").write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
