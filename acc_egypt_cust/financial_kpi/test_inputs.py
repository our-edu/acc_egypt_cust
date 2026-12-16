"""Run: bench --site <site> run-tests --module <app>.financial_kpi.test_inputs"""

import unittest
from unittest.mock import patch

import frappe

from .custom import compute_custom_figures
from .inputs import InputError, apply_inputs, check_input, compute_custom_inputs
from .ratios import Inputs
from .test_lines import CHART, make_engine

D = frappe._dict


def accounts(*rows):
	return [{"account": account, "sign": sign} for account, sign in rows]


def from_accounts(measure, *rows):
	return {"input_name": "Test", "method": "Accounts", "measure": measure, "accounts": accounts(*rows)}


class TestCustomInputs(unittest.TestCase):
	def setUp(self):
		self.doc = frappe.new_doc("Financial KPI Settings", company="_Test")

	def value(self, values):
		apply_inputs(self.doc, {"input_x": values})
		return compute_custom_inputs(make_engine([]), Inputs(revenue=1000, days=10), self.doc)[-1].value

	def test_measures(self):
		for measure, expected in {
			"Balance at period end": 1000,
			"Balance at period start": 500,
			"Movement in period": 500,
			"Total debits in period": 700,
			"Total credits in period": 200,
		}.items():
			with self.subTest(measure=measure):
				self.assertEqual(self.value(from_accounts(measure, ("Bank", "+1"))), expected)

	def test_credit_accounts_read_positive(self):
		self.assertEqual(self.value(from_accounts("Balance at period end", ("Creditors", "+1"))), 400)
		self.assertEqual(self.value(from_accounts("Total debits in period", ("Creditors", "+1"))), 100)

	def test_group_without_some_accounts(self):
		rows = (("Current Assets", "+1"), ("Cash Group", "-1"), ("Debtors", "-1"))
		self.assertEqual(self.value(from_accounts("Balance at period end", *rows)), 70)

	def test_equation(self):
		apply_inputs(self.doc, {"input_bank": from_accounts("Balance at period end", ("Bank", "+1"))})
		self.assertEqual(self.value({"input_name": "E", "method": "Equation", "equation": "revenue + input_bank * 2"}), 3000)
		self.assertEqual(self.value({"input_name": "E", "method": "Equation", "equation": "250"}), 250)
		self.assertIsNone(self.value({"input_name": "E", "method": "Equation", "equation": "cash"}))

	def test_figures_can_use_inputs(self):
		apply_inputs(self.doc, {"input_x": from_accounts("Balance at period end", ("Bank", "+1"))})
		figure = D(name="f", figure_name="F", equation="input_x / 2 - prev_input_x", group="Other", format="Ratio")
		settings = D(custom_inputs=self.doc.custom_inputs, custom_figures=[figure])
		row = compute_custom_figures(Inputs(input_x=1000), Inputs(input_x=100), settings)[0]
		self.assertEqual(row["current"], 400)

	def test_edit_replaces_accounts_and_delete_removes_them(self):
		self.value(from_accounts("Balance at period end", ("Bank", "+1"), ("Debtors", "+1")))
		self.value(from_accounts("Balance at period end", ("Debtors", "+1")))
		self.assertEqual([r.account for r in self.doc.custom_input_accounts], ["Debtors"])
		self.assertEqual(len(self.doc.custom_inputs), 1)
		apply_inputs(self.doc, deleted=["input_x"])
		self.assertEqual((self.doc.custom_inputs, self.doc.custom_input_accounts), ([], []))

	def check(self, values, code="input_x"):
		apply_inputs(self.doc, {code: values})
		chart = [D(name=n, lft=lft, rgt=rgt, company="_Test") for n, lft, rgt, *_rest in CHART]
		with patch("frappe.get_all", return_value=chart):
			check_input(self.doc, self.doc.custom_inputs[-1])

	def test_accepted(self):
		end = "Balance at period end"
		self.check(from_accounts(end, ("Assets", "+1"), ("Current Assets", "-1"), ("Bank", "+1")))
		self.check({"input_name": "E", "method": "Equation", "equation": "cash / days"})

	def test_rejected(self):
		end = "Balance at period end"
		equation = lambda text: {"input_name": "E", "method": "Equation", "equation": text}  # noqa: E731
		apply_inputs(self.doc, {"input_other": equation("cash")})
		for values in (
			from_accounts(end),
			from_accounts("", ("Bank", "+1")),
			from_accounts(end, ("Bank", "-1")),
			from_accounts(end, ("Cash Group", "+1"), ("Bank", "+1")),
			from_accounts(end, ("Bank", "+1"), ("Bank", "+1")),
			from_accounts(end, ("Not an account", "+1")),
			equation(""), equation("prev_cash"), equation("annual"), equation("input_x"), equation("input_other"),
		):
			with self.subTest(values=values), self.assertRaises(InputError):
				self.check(values)
		with self.assertRaises(InputError):
			self.check(equation("cash"), code="cash")
