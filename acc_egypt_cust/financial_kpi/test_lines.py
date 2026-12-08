"""Line resolution tests on an in-memory chart (no GL data needed).

Run: bench --site <site> run-tests --module <app>.financial_kpi.test_lines
"""

import unittest

import frappe

from .lines import LineEngine

D = frappe._dict

# name, lft, rgt, is_group, root_type, account_type
CHART = [
	("Assets", 1, 20, 1, "Asset", ""),
	("Current Assets", 2, 13, 1, "Asset", ""),
	("Cash Group", 3, 6, 1, "Asset", ""),
	("Bank", 4, 5, 0, "Asset", "Bank"),
	("Debtors", 7, 8, 0, "Asset", "Receivable"),
	("Partner Drawings", 9, 10, 0, "Asset", ""),
	("Employee Advance", 11, 12, 0, "Asset", "Payable"),  # wrong type on purpose
	("Fixed Assets", 14, 19, 1, "Asset", ""),
	("Buildings", 15, 16, 0, "Asset", "Fixed Asset"),
	("Acc Dep", 17, 18, 0, "Asset", "Accumulated Depreciation"),
	("Liabilities", 21, 26, 1, "Liability", ""),
	("Creditors", 22, 23, 0, "Liability", "Payable"),
	("Bank Loan", 24, 25, 0, "Liability", ""),
	("Income", 27, 32, 1, "Income", ""),
	("Fees", 28, 29, 0, "Income", "Income Account"),
	("Interest Received", 30, 31, 0, "Income", ""),
	("Expenses", 33, 40, 1, "Expense", ""),
	("Salaries", 34, 35, 0, "Expense", ""),
	("Depreciation", 36, 37, 0, "Expense", "Depreciation"),
	("Bank Interest", 38, 39, 0, "Expense", ""),
]

# account -> (closing dr-cr, period debit, period credit)
GL = {
	"Bank": (1000, 700, 200),
	"Debtors": (300, 300, 0),
	"Partner Drawings": (50, 50, 0),
	"Employee Advance": (20, 20, 0),
	"Buildings": (5000, 0, 0),
	"Acc Dep": (-800, 0, 100),
	"Creditors": (-400, 100, 300),
	"Bank Loan": (-2000, 500, 0),
	"Fees": (-1500, 0, 1500),
	"Interest Received": (-30, 0, 30),
	"Salaries": (900, 900, 0),
	"Depreciation": (100, 100, 0),
	"Bank Interest": (60, 60, 0),
}


def make_engine(account_map):
	engine = LineEngine.__new__(LineEngine)
	engine.company = "_Test"
	engine.settings = D(account_map=[D(line=l, account=a, sign=s) for l, a, s in account_map], targets=[])
	engine.accounts = [
		D(name=n, lft=l, rgt=r, is_group=g, root_type=rt, account_type=at) for n, l, r, g, rt, at in CHART
	]
	engine.leaves = [a for a in engine.accounts if not a.is_group]
	engine.by_name = {a.name: a for a in engine.accounts}
	engine.balances = {
		n: D(closing=c, debit=dr, credit=cr, movement=dr - cr, opening=c - (dr - cr)) for n, (c, dr, cr) in GL.items()
	}
	return engine


class TestLines(unittest.TestCase):
	def test_defaults_without_mapping(self):
		lines = make_engine([]).compute()
		self.assertEqual(lines["cash"].value, 1000)
		self.assertEqual(lines["cash"].source, "default")
		self.assertEqual(lines["receivables"].value, 300)
		# Payable-typed account under Assets must not count as a payable
		self.assertEqual(lines["payables"].value, 400)
		self.assertEqual(lines["fixed_assets"].value, 4200)
		self.assertIsNone(lines["current_assets"].value)
		self.assertEqual(lines["current_assets"].source, "unmapped")
		self.assertEqual(lines["lt_debt"].value, 0)
		# revenue = all income when other income is unmapped; opex = all expenses
		self.assertEqual(lines["revenue"].value, 1530)
		self.assertEqual(lines["opex"].value, 1060)
		self.assertEqual(lines["depreciation"].value, 100)

	def test_group_mapping_with_exclusion(self):
		lines = make_engine(
			[
				("Total Current Assets", "Current Assets", "+1"),
				("Total Current Assets", "Partner Drawings", "-1"),
				("Cash and Cash Equivalents", "Cash Group", "+1"),
			]
		).compute()
		self.assertEqual(lines["current_assets"].value, 1000 + 300 + 20)
		self.assertEqual(lines["current_assets"].opening, 500 + 0 + 0)
		self.assertEqual(lines["current_assets"].source, "mapped")
		self.assertEqual(lines["cash"].value, 1000)

	def test_credit_natured_lines_are_positive(self):
		lines = make_engine(
			[
				("Long-term Debt", "Bank Loan", "+1"),
				("Other Income", "Interest Received", "+1"),
				("Interest Expense", "Bank Interest", "+1"),
			]
		).compute()
		self.assertEqual(lines["lt_debt"].value, 2000)
		self.assertEqual(lines["lt_debt"].opening, 2500)
		self.assertEqual(lines["other_income"].value, 30)
		# revenue excludes other income, opex excludes interest
		self.assertEqual(lines["revenue"].value, 1500)
		self.assertEqual(lines["opex"].value, 1000)
		self.assertEqual(lines["interest"].value, 60)
