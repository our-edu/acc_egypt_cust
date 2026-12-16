"""Monthly trend tests on the in-memory chart of test_lines (no GL data needed).

Run: bench --site <site> run-tests --module <app>.financial_kpi.test_trend
"""

import datetime
import unittest

import frappe

from .test_lines import make_engine
from .trend import MONTHS, monthly_totals, trend_period

D = datetime.date


def movements(**accounts):
	return {
		name.replace("_", " "): frappe._dict(movement=value, closing=0.0, opening=0.0)
		for name, value in accounts.items()
	}


class TestTrend(unittest.TestCase):
	def test_period_is_twelve_months(self):
		self.assertEqual(trend_period("2026-03-31", "2026-12-16"), (D(2025, 4, 1), D(2026, 3, 31)))
		self.assertEqual(trend_period("2024-02-29", "2026-12-16"), (D(2023, 3, 1), D(2024, 2, 29)))

	def test_period_stops_today(self):
		self.assertEqual(trend_period("2026-12-31", "2026-11-16"), (D(2025, 12, 1), D(2026, 11, 16)))

	def test_months(self):
		engine = make_engine(
			[("Other Income", "Interest Received", "1"), ("Interest Expense", "Bank Interest", "1")]
		)
		rows = monthly_totals(
			engine,
			{
				"2025-12": movements(Fees=-1000, Salaries=400, Depreciation=50),
				"2026-02": movements(Fees=-200, Salaries=300, Interest_Received=-30, Bank_Interest=60),
			},
			D(2025, 12, 1),
		)
		self.assertEqual(len(rows), MONTHS)
		self.assertEqual([r["month"] for r in rows][:2] + [rows[-1]["month"]], ["2025-12", "2026-01", "2026-11"])
		self.assertEqual((rows[0]["revenue"], rows[0]["net_income"]), (1000, 550))
		self.assertEqual((rows[1]["revenue"], rows[1]["net_income"]), (0, 0))
		# other income is in net income, not in revenue
		self.assertEqual((rows[2]["revenue"], rows[2]["net_income"]), (200, -130))
