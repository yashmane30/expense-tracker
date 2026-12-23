"""Expense Tracker — track income, expenses and a monthly budget.

Pure Python standard library: sqlite3 for storage, csv for export.
Run it with:  python3 expense_tracker.py
Load demo data first with:  python3 expense_tracker.py --demo
"""

import csv
import os
import sqlite3
import sys
from datetime import date, datetime

# The database file lives next to this script and is created at runtime.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "expenses.db")

CATEGORIES = [
    "Food", "Travel", "Shopping", "Bills",
    "Education", "Entertainment", "Health", "Other",
]

ENTRY_TYPES = ("income", "expense")


# ---------------------------------------------------------------------------
# Database setup
# ---------------------------------------------------------------------------

def connect(db_path=DB_PATH):
    """Open the SQLite database and make sure the tables exist."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row  # lets us read columns by name
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL CHECK (type IN ('income', 'expense')),
            amount REAL NOT NULL CHECK (amount > 0),
            category TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            date TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Core logic (kept separate from the menu so it is easy to test)
# ---------------------------------------------------------------------------

def validate_date(date_text):
    """Return the date string if it is a real YYYY-MM-DD date, else raise."""
    try:
        datetime.strptime(date_text, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Date must be in YYYY-MM-DD format, e.g. 2026-12-23")
    return date_text


def add_entry(conn, entry_type, amount, category, description="", entry_date=None):
    """Add one income/expense entry and return its new ID."""
    entry_type = entry_type.strip().lower()
    if entry_type not in ENTRY_TYPES:
        raise ValueError("Type must be 'income' or 'expense'")
    amount = float(amount)
    if amount <= 0:
        raise ValueError("Amount must be greater than zero")
    category = category.strip()
    if not category:
        raise ValueError("Category cannot be empty")
    if entry_date is None or entry_date == "":
        entry_date = date.today().isoformat()
    validate_date(entry_date)

    cursor = conn.execute(
        "INSERT INTO entries (type, amount, category, description, date) "
        "VALUES (?, ?, ?, ?, ?)",
        (entry_type, amount, category, description.strip(), entry_date),
    )
    conn.commit()
    return cursor.lastrowid


def list_entries(conn, limit=20):
    """Return the most recent entries, newest first."""
    rows = conn.execute(
        "SELECT * FROM entries ORDER BY date DESC, id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(row) for row in rows]


def delete_entry(conn, entry_id):
    """Delete an entry by ID. Returns True if a row was deleted."""
    cursor = conn.execute("DELETE FROM entries WHERE id = ?", (entry_id,))
    conn.commit()
    return cursor.rowcount > 0


def search_entries(conn, keyword):
    """Search descriptions and categories (case-insensitive)."""
    pattern = f"%{keyword.strip()}%"
    rows = conn.execute(
        "SELECT * FROM entries WHERE description LIKE ? OR category LIKE ? "
        "ORDER BY date DESC, id DESC",
        (pattern, pattern),
    ).fetchall()
    return [dict(row) for row in rows]


def monthly_summary(conn, year, month):
    """Totals for one month: income, expenses, balance, category breakdown."""
    month_prefix = f"{year:04d}-{month:02d}"
    rows = conn.execute(
        "SELECT type, category, SUM(amount) AS total FROM entries "
        "WHERE substr(date, 1, 7) = ? GROUP BY type, category",
        (month_prefix,),
    ).fetchall()

    total_income = 0.0
    total_expenses = 0.0
    by_category = {}
    for row in rows:
        if row["type"] == "income":
            total_income += row["total"]
        else:
            total_expenses += row["total"]
            by_category[row["category"]] = row["total"]

    # Category breakdown sorted biggest-first, with percentage of spending.
    breakdown = []
    for category, total in sorted(by_category.items(), key=lambda item: -item[1]):
        percent = (total / total_expenses * 100) if total_expenses else 0.0
        breakdown.append(
            {"category": category, "total": total, "percent": round(percent, 1)}
        )

    return {
        "year": year,
        "month": month,
        "total_income": total_income,
        "total_expenses": total_expenses,
        "balance": total_income - total_expenses,
        "top_category": breakdown[0]["category"] if breakdown else None,
        "breakdown": breakdown,
    }


def set_budget(conn, amount):
    """Save the monthly budget (in rupees)."""
    amount = float(amount)
    if amount <= 0:
        raise ValueError("Budget must be greater than zero")
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('monthly_budget', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (str(amount),),
    )
    conn.commit()


def get_budget(conn):
    """Return the saved monthly budget, or None if not set."""
    row = conn.execute(
        "SELECT value FROM settings WHERE key = 'monthly_budget'"
    ).fetchone()
    return float(row["value"]) if row else None


def budget_status(conn, year, month):
    """Compare this month's spending with the budget."""
    budget = get_budget(conn)
    spent = monthly_summary(conn, year, month)["total_expenses"]
    if budget is None:
        return {"budget": None, "spent": spent, "remaining": None,
                "percent_used": None, "warning": None}
    percent_used = spent / budget * 100
    if spent > budget:
        warning = "Over budget!"
    elif percent_used >= 80:
        warning = "Warning: over 80% of budget used."
    else:
        warning = None
    return {
        "budget": budget,
        "spent": spent,
        "remaining": budget - spent,
        "percent_used": round(percent_used, 1),
        "warning": warning,
    }


def export_csv(conn, file_path):
    """Export every entry to a CSV file. Returns how many rows were written."""
    rows = conn.execute(
        "SELECT id, date, type, category, description, amount "
        "FROM entries ORDER BY date, id"
    ).fetchall()
    with open(file_path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["id", "date", "type", "category", "description", "amount"])
        for row in rows:
            writer.writerow([row["id"], row["date"], row["type"],
                             row["category"], row["description"], row["amount"]])
    return len(rows)


def load_demo_data(conn):
    """Insert clearly-labelled sample entries for the current month."""
    today = date.today()
    month = f"{today.year:04d}-{today.month:02d}"
    demo_entries = [
        ("income", 15000, "Other", "Demo: monthly internship stipend", f"{month}-01"),
        ("expense", 450, "Food", "Demo: groceries", f"{month}-02"),
        ("expense", 200, "Travel", "Demo: bus pass top-up", f"{month}-03"),
        ("expense", 899, "Shopping", "Demo: t-shirt", f"{month}-05"),
        ("expense", 499, "Bills", "Demo: mobile recharge", f"{month}-06"),
        ("expense", 350, "Education", "Demo: online course", f"{month}-08"),
        ("expense", 250, "Entertainment", "Demo: movie with friends", f"{month}-10"),
        ("expense", 180, "Food", "Demo: lunch outside", f"{month}-12"),
    ]
    for entry_type, amount, category, description, entry_date in demo_entries:
        add_entry(conn, entry_type, amount, category, description, entry_date)
    if get_budget(conn) is None:
        set_budget(conn, 15000)
    return len(demo_entries)


# ---------------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------------

def format_money(amount):
    """Format rupees Indian-style, e.g. 15000 -> ₹15,000.00"""
    return f"₹{amount:,.2f}"


def print_entries(entries):
    if not entries:
        print("No entries found.")
        return
    print(f"{'ID':<5}{'Date':<12}{'Type':<9}{'Category':<15}{'Amount':>12}  Description")
    for entry in entries:
        sign = "+" if entry["type"] == "income" else "-"
        print(
            f"{entry['id']:<5}{entry['date']:<12}{entry['type']:<9}"
            f"{entry['category']:<15}{sign}{format_money(entry['amount']):>11}  "
            f"{entry['description']}"
        )


def print_summary(conn, year, month):
    summary = monthly_summary(conn, year, month)
    print(f"\nSummary for {year:04d}-{month:02d}")
    print(f"  Total income:   {format_money(summary['total_income'])}")
    print(f"  Total expenses: {format_money(summary['total_expenses'])}")
    print(f"  Balance:        {format_money(summary['balance'])}")
    if summary["top_category"]:
        print(f"  Top spending category: {summary['top_category']}")
    if summary["breakdown"]:
        print("  Spending by category:")
        for item in summary["breakdown"]:
            print(f"    {item['category']:<15} {format_money(item['total']):>12}"
                  f"  ({item['percent']}%)")

    status = budget_status(conn, year, month)
    if status["budget"] is not None:
        print(f"  Budget: {format_money(status['budget'])} | "
              f"Spent: {format_money(status['spent'])} "
              f"({status['percent_used']}%) | "
              f"Remaining: {format_money(status['remaining'])}")
        if status["warning"]:
            print(f"  {status['warning']}")


# ---------------------------------------------------------------------------
# Command-line menu
# ---------------------------------------------------------------------------

def choose_category():
    print("Categories:")
    for index, category in enumerate(CATEGORIES, start=1):
        print(f"  {index}. {category}")
    print(f"  {len(CATEGORIES) + 1}. Custom category")
    choice = input("Choose category number: ").strip()
    if choice.isdigit() and 1 <= int(choice) <= len(CATEGORIES):
        return CATEGORIES[int(choice) - 1]
    return input("Enter custom category: ").strip()


def add_entry_from_menu(conn, entry_type):
    try:
        amount = float(input(f"Amount (₹): ").strip())
        category = choose_category()
        description = input("Description: ").strip()
        entry_date = input("Date (YYYY-MM-DD, blank = today): ").strip()
        entry_id = add_entry(conn, entry_type, amount, category,
                             description, entry_date or None)
        print(f"Added {entry_type} entry #{entry_id}: "
              f"{format_money(amount)} ({category})")
    except ValueError as error:
        print(f"Could not add entry: {error}")


def main():
    conn = connect()

    if "--demo" in sys.argv:
        count = load_demo_data(conn)
        print(f"Loaded {count} demo entries for this month.")
        today = date.today()
        print_summary(conn, today.year, today.month)
        return

    print("=== Expense Tracker ===")
    while True:
        print("\n1. Add income")
        print("2. Add expense")
        print("3. List recent entries")
        print("4. Delete entry")
        print("5. Search entries")
        print("6. Monthly summary")
        print("7. Set monthly budget")
        print("8. Export to CSV")
        print("9. Exit")
        choice = input("Choose an option (1-9): ").strip()

        if choice == "1":
            add_entry_from_menu(conn, "income")
        elif choice == "2":
            add_entry_from_menu(conn, "expense")
        elif choice == "3":
            print_entries(list_entries(conn))
        elif choice == "4":
            entry_id = input("Entry ID to delete: ").strip()
            if entry_id.isdigit() and delete_entry(conn, int(entry_id)):
                print(f"Deleted entry #{entry_id}.")
            else:
                print("No entry with that ID.")
        elif choice == "5":
            keyword = input("Search keyword or category: ").strip()
            print_entries(search_entries(conn, keyword))
        elif choice == "6":
            today = date.today()
            year_text = input(f"Year (blank = {today.year}): ").strip()
            month_text = input(f"Month 1-12 (blank = {today.month}): ").strip()
            try:
                year = int(year_text) if year_text else today.year
                month = int(month_text) if month_text else today.month
                if not 1 <= month <= 12:
                    raise ValueError
                print_summary(conn, year, month)
            except ValueError:
                print("Please enter a valid year and month.")
        elif choice == "7":
            try:
                amount = float(input("Monthly budget (₹): ").strip())
                set_budget(conn, amount)
                print(f"Monthly budget set to {format_money(amount)}.")
            except ValueError as error:
                print(f"Could not set budget: {error}")
        elif choice == "8":
            file_path = os.path.join(BASE_DIR, "expenses_export.csv")
            count = export_csv(conn, file_path)
            print(f"Exported {count} entries to {file_path}")
        elif choice == "9":
            print("Goodbye!")
            break
        else:
            print("Invalid choice, please pick 1-9.")

    conn.close()


if __name__ == "__main__":
    main()
