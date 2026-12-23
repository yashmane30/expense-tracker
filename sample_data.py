"""Load clearly-labelled demo data so anyone can try the tracker instantly.

Run:  python3 sample_data.py
Then: python3 expense_tracker.py   (or python3 dashboard.py)

All demo descriptions start with "Demo:" so they are easy to spot and delete.
"""

from expense_tracker import connect, load_demo_data, print_summary
from datetime import date


def main():
    conn = connect()
    count = load_demo_data(conn)
    print(f"Loaded {count} demo entries (descriptions start with 'Demo:').")
    today = date.today()
    print_summary(conn, today.year, today.month)
    conn.close()


if __name__ == "__main__":
    main()
