"""Unit tests for the Expense Tracker core logic.

Run:  python3 -m unittest test_expense_tracker -v
Each test uses a fresh temporary database, so real data is never touched.
"""

import os
import tempfile
import unittest

from expense_tracker import (
    add_entry,
    budget_status,
    connect,
    delete_entry,
    export_csv,
    list_entries,
    monthly_summary,
    search_entries,
    set_budget,
)


class ExpenseTrackerTest(unittest.TestCase):
    def setUp(self):
        # A brand-new temporary database file for every test.
        handle, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(handle)
        self.conn = connect(self.db_path)

    def tearDown(self):
        self.conn.close()
        os.remove(self.db_path)

    def test_add_entry(self):
        entry_id = add_entry(self.conn, "expense", 250, "Food",
                             "Lunch", "2026-12-10")
        self.assertGreater(entry_id, 0)
        entries = list_entries(self.conn)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["category"], "Food")
        self.assertEqual(entries[0]["amount"], 250)

    def test_add_entry_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            add_entry(self.conn, "expense", -50, "Food")          # negative
        with self.assertRaises(ValueError):
            add_entry(self.conn, "gift", 100, "Food")             # bad type
        with self.assertRaises(ValueError):
            add_entry(self.conn, "expense", 100, "Food", "", "10-12-2026")

    def test_monthly_summary_maths(self):
        add_entry(self.conn, "income", 15000, "Other", "Stipend", "2026-12-01")
        add_entry(self.conn, "expense", 1000, "Food", "Groceries", "2026-12-02")
        add_entry(self.conn, "expense", 500, "Food", "Lunch", "2026-12-03")
        add_entry(self.conn, "expense", 500, "Travel", "Bus", "2026-12-04")
        add_entry(self.conn, "expense", 999, "Food", "Last month", "2026-11-30")

        summary = monthly_summary(self.conn, 2026, 12)
        self.assertEqual(summary["total_income"], 15000)
        self.assertEqual(summary["total_expenses"], 2000)
        self.assertEqual(summary["balance"], 13000)
        self.assertEqual(summary["top_category"], "Food")
        food = summary["breakdown"][0]
        self.assertEqual(food["total"], 1500)
        self.assertEqual(food["percent"], 75.0)

    def test_budget_calculation_and_warnings(self):
        set_budget(self.conn, 1000)
        add_entry(self.conn, "expense", 500, "Food", "Half", "2026-12-05")
        status = budget_status(self.conn, 2026, 12)
        self.assertEqual(status["remaining"], 500)
        self.assertEqual(status["percent_used"], 50.0)
        self.assertIsNone(status["warning"])

        add_entry(self.conn, "expense", 350, "Travel", "Trip", "2026-12-06")
        status = budget_status(self.conn, 2026, 12)
        self.assertIn("80%", status["warning"])

        add_entry(self.conn, "expense", 300, "Shopping", "Shoes", "2026-12-07")
        status = budget_status(self.conn, 2026, 12)
        self.assertEqual(status["warning"], "Over budget!")
        self.assertLess(status["remaining"], 0)

    def test_delete_entry(self):
        entry_id = add_entry(self.conn, "expense", 100, "Bills",
                             "Recharge", "2026-12-08")
        self.assertTrue(delete_entry(self.conn, entry_id))
        self.assertEqual(list_entries(self.conn), [])
        self.assertFalse(delete_entry(self.conn, entry_id))  # already gone

    def test_search_entries(self):
        add_entry(self.conn, "expense", 450, "Food", "Groceries", "2026-12-02")
        add_entry(self.conn, "expense", 200, "Travel", "Bus pass", "2026-12-03")
        self.assertEqual(len(search_entries(self.conn, "grocer")), 1)
        self.assertEqual(len(search_entries(self.conn, "travel")), 1)
        self.assertEqual(len(search_entries(self.conn, "nothing")), 0)

    def test_export_csv(self):
        add_entry(self.conn, "income", 15000, "Other", "Stipend", "2026-12-01")
        handle, csv_path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        try:
            count = export_csv(self.conn, csv_path)
            self.assertEqual(count, 1)
            with open(csv_path, encoding="utf-8") as csv_file:
                content = csv_file.read()
            self.assertIn("Stipend", content)
            self.assertIn("15000", content)
        finally:
            os.remove(csv_path)


if __name__ == "__main__":
    unittest.main()
