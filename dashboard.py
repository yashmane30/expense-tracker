"""Web dashboard for the Expense Tracker.

Uses only http.server from the Python standard library — no Flask,
no external CSS/JS libraries. Charts are inline SVG drawn by Python.

Run:  python3 dashboard.py
Then open http://localhost:8000 in your browser.
"""

import html
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer

from expense_tracker import (
    budget_status,
    connect,
    format_money,
    list_entries,
    monthly_summary,
)

PORT = 8000


def category_chart_svg(breakdown, width=520, bar_height=26, gap=10):
    """Build a simple horizontal SVG bar chart of spending by category."""
    if not breakdown:
        return "<p>No expenses this month yet.</p>"
    max_total = max(item["total"] for item in breakdown)
    label_width = 130
    chart_width = width - label_width - 110
    height = len(breakdown) * (bar_height + gap)
    parts = [f'<svg width="{width}" height="{height}" '
             f'viewBox="0 0 {width} {height}" role="img">']
    for index, item in enumerate(breakdown):
        y = index * (bar_height + gap)
        bar_width = int(chart_width * item["total"] / max_total) if max_total else 0
        category = html.escape(item["category"])
        parts.append(
            f'<text x="0" y="{y + bar_height - 8}" font-size="14">{category}</text>'
        )
        parts.append(
            f'<rect x="{label_width}" y="{y}" width="{bar_width}" '
            f'height="{bar_height}" rx="4" fill="#0f766e"></rect>'
        )
        parts.append(
            f'<text x="{label_width + bar_width + 8}" y="{y + bar_height - 8}" '
            f'font-size="14">{format_money(item["total"])} '
            f'({item["percent"]}%)</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def budget_bar_html(status):
    """Progress bar showing how much of the monthly budget is used."""
    if status["budget"] is None:
        return "<p>No monthly budget set yet. Set one in the CLI (option 7).</p>"
    percent = min(status["percent_used"], 100)
    colour = "#dc2626" if status["percent_used"] >= 80 else "#0f766e"
    warning = f'<p class="warning">{html.escape(status["warning"])}</p>' \
        if status["warning"] else ""
    return f"""
    <p>Spent {format_money(status['spent'])} of {format_money(status['budget'])}
       ({status['percent_used']}%) &middot;
       Remaining: {format_money(status['remaining'])}</p>
    <div class="progress">
      <div class="progress-fill" style="width:{percent}%;background:{colour}"></div>
    </div>
    {warning}
    """


def entries_table_html(entries):
    if not entries:
        return "<p>No entries yet. Add some in the CLI, or run with --demo.</p>"
    rows = []
    for entry in entries:
        sign = "+" if entry["type"] == "income" else "-"
        rows.append(
            "<tr>"
            f"<td>{entry['date']}</td>"
            f"<td>{html.escape(entry['type'])}</td>"
            f"<td>{html.escape(entry['category'])}</td>"
            f"<td>{html.escape(entry['description'])}</td>"
            f"<td class='amount'>{sign}{format_money(entry['amount'])}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>Date</th><th>Type</th><th>Category</th>"
        "<th>Description</th><th class='amount'>Amount</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def render_page():
    """Build the full HTML page from the current month's data."""
    today = date.today()
    conn = connect()
    try:
        summary = monthly_summary(conn, today.year, today.month)
        status = budget_status(conn, today.year, today.month)
        entries = list_entries(conn, limit=10)
    finally:
        conn.close()

    month_name = today.strftime("%B %Y")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Expense Tracker Dashboard</title>
<style>
  body {{ font-family: Arial, sans-serif; margin: 0; background: #f4f6f8; color: #1f2937; }}
  .wrap {{ max-width: 760px; margin: 0 auto; padding: 24px 16px 48px; }}
  h1 {{ color: #0f2a43; }}
  .cards {{ display: flex; gap: 12px; flex-wrap: wrap; }}
  .card {{ background: #fff; border-radius: 12px; padding: 16px; flex: 1; min-width: 180px;
           box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
  .card .label {{ color: #6b7280; font-size: 14px; }}
  .card .value {{ font-size: 26px; font-weight: bold; margin-top: 6px; }}
  .income {{ color: #15803d; }} .expense {{ color: #dc2626; }}
  section {{ background: #fff; border-radius: 12px; padding: 16px 20px; margin-top: 16px;
             box-shadow: 0 2px 8px rgba(0,0,0,0.08); overflow-x: auto; }}
  .progress {{ background: #e5e7eb; border-radius: 999px; height: 18px; overflow: hidden; }}
  .progress-fill {{ height: 100%; }}
  .warning {{ color: #dc2626; font-weight: bold; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ text-align: left; padding: 8px; border-bottom: 1px solid #e5e7eb; }}
  .amount {{ text-align: right; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Expense Tracker</h1>
  <p>{month_name} summary</p>
  <div class="cards">
    <div class="card"><div class="label">Income</div>
      <div class="value income">{format_money(summary['total_income'])}</div></div>
    <div class="card"><div class="label">Expenses</div>
      <div class="value expense">{format_money(summary['total_expenses'])}</div></div>
    <div class="card"><div class="label">Balance</div>
      <div class="value">{format_money(summary['balance'])}</div></div>
  </div>
  <section>
    <h2>Monthly budget</h2>
    {budget_bar_html(status)}
  </section>
  <section>
    <h2>Spending by category</h2>
    {category_chart_svg(summary['breakdown'])}
  </section>
  <section>
    <h2>Recent entries</h2>
    {entries_table_html(entries)}
  </section>
</div>
</body>
</html>"""


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path not in ("/", "/index.html"):
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b"Not found")
            return
        page = render_page().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def log_message(self, format, *args):
        pass  # keep the terminal quiet


def main():
    server = HTTPServer(("localhost", PORT), DashboardHandler)
    print(f"Dashboard running at http://localhost:{PORT}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")


if __name__ == "__main__":
    main()
