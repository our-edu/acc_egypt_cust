"""Run: bench --site <site> run-tests --module <app>.financial_kpi.test_custom"""

import unittest

import frappe

from .custom import apply_figures, compute_custom_figures, custom_code, equation_inputs
from .definitions import EQUATION_TOTALS
from .equation import EquationError, evaluate, get_names, parse
from .layout import apply_layout, get_cards
from .ratios import Inputs, compute_ratios
from .test_ratios import period


def run(equation, x=None, p=None, annualize=True):
	return evaluate(parse(equation)[0], x or period(0), p, annualize)


def figure(**values):
	return frappe._dict(
		{"name": "abc", "figure_name": "Test", "group": "Other", "format": "Ratio", "equation": "revenue", "show": 1, **values}
	)


class TestEquation(unittest.TestCase):
	def test_arithmetic(self):
		self.assertEqual(run("1 + 2 * 3"), 7)
		self.assertEqual(run("-(1 + 2) * 3"), -9)
		self.assertEqual(run("max(1, 5, 3) - min(4, 2) + abs(-1)"), 4)
		self.assertEqual(run("6 ÷ 2 × 4 − 1"), 11)

	def test_matches_built_in_ratios(self):
		rows = {r["code"]: r["current"] for r in compute_ratios(period(0, days=181), period(1))}
		for code, equation in {
			"gross_margin": "(revenue - cogs) / revenue",
			"roa": "net_income * annual / total_assets",
			"dso": "receivables / revenue * days",
			"revenue_growth": "(revenue - prev_revenue) / abs(prev_revenue)",
			"working_capital": "Current_Assets\n- current_liabilities",
		}.items():
			with self.subTest(code=code):
				self.assertAlmostEqual(run(equation, period(0, days=181), period(1)), rows[code])

	def test_no_value(self):
		self.assertIsNone(run("revenue / 0"))
		self.assertIsNone(run("revenue / (cash - cash)"))
		self.assertIsNone(run("current_assets * 2", period(0, current_assets=None)))
		self.assertIsNone(run("prev_revenue"))
		self.assertIsNone(run("1e308 * 10"))
		self.assertIsNone(run("1e999 * 0"))

	def test_annual_follows_the_setting(self):
		self.assertEqual(run("annual", period(0, days=73)), 5)
		self.assertEqual(run("annual", period(0, days=73), annualize=False), 1)

	def test_rejected(self):
		for equation in (
			"", None, "   ", "revenue /", "(revenue", "revenu", "prev_unknown", "prev_annual", "prev_prev_revenue",
			"revenue ** 2", "revenue % 2", "revenue // 2", "revenue > 1", "1, 2", "'a' * 3", "True + 1", "1j",
			"__import__('os')", "revenue.real", "(lambda: 1)()", "[1][0]", "abs()", "abs(1, 2)", "min(1)",
			"max(*[1, 2])", "min(1, 2, key=abs)", "round(1)", "revenue if 1 else 2", "x := 1", "revenue; cash",
			"1 + " * 200 + "1",
		):
			with self.subTest(equation=equation), self.assertRaises(EquationError):
				parse(equation)

	def test_every_name_has_a_value(self):
		x = Inputs({name: 1 for name in get_names()})
		for name in get_names():
			self.assertIsNotNone(run(name, x), name)
		self.assertFalse(set(EQUATION_TOTALS) - set(period(0)) - {"free_cash_flow"})


class TestCustomFigures(unittest.TestCase):
	def compute(self, *figures, previous=None, before=None):
		return compute_custom_figures(period(0), previous, frappe._dict(custom_figures=figures, targets=[]), before)

	def test_row(self):
		row = self.compute(
			figure(equation="opex / revenue", format="Percent", direction="<=", target=0.2), previous=period(1)
		)[0]
		self.assertEqual(row["code"], "custom_abc")
		self.assertEqual(row["fmt"], "percent")
		self.assertAlmostEqual(row["current"], 29000 / 150000)
		self.assertAlmostEqual(row["change"], 29000 / 150000 - 26000 / 131000)
		self.assertEqual(row["status"], "good")

	def test_no_direction_means_no_status(self):
		row = self.compute(figure(target=5))[0]
		self.assertIsNone(row["target"])
		self.assertIsNone(row["status"])

	def test_growth_uses_the_period_before(self):
		growth = figure(equation="revenue - prev_revenue")
		row = self.compute(growth, previous=period(1))[0]
		self.assertEqual((row["current"], row["previous"]), (19000, None))
		row = self.compute(growth, previous=period(1), before=period(1, revenue=100000))[0]
		self.assertEqual(row["previous"], 31000)

	def test_period_without_data(self):
		row = self.compute(figure(equation="revenue - prev_revenue"), previous=period(1, has_data=False))[0]
		self.assertIsNone(row["current"])

	def test_broken_saved_equation_has_no_value(self):
		self.assertIsNone(self.compute(figure(equation="removed_name"))[0]["current"])

	def test_cards(self):
		settings = frappe._dict(
			targets=[], custom_figures=[figure(show_card=1, card_order=2), figure(name="off", show_card=0)]
		)
		self.assertEqual(get_cards(settings)[:3], ["current_ratio", "quick_ratio", "custom_abc"])
		self.assertNotIn("custom_off", get_cards(settings))


class TestFigureBuilder(unittest.TestCase):
	def setUp(self):
		self.doc = frappe.new_doc("Financial KPI Settings", company="_Test")
		self.doc.append("custom_figures", {"figure_name": "Old", "equation": "cash", "show": 1})
		self.doc.custom_figures[0].name = "old"

	def test_add_edit_and_delete(self):
		new = {"figure_name": "New", "equation": "revenue", "format": "Amount", "group": "Other"}
		apply_figures(self.doc, {"custom_new1": new, "custom_old": {**new, "figure_name": "Changed"}})
		self.assertEqual([r.figure_name for r in self.doc.custom_figures], ["Changed", "New"])
		self.assertEqual([custom_code(r) for r in self.doc.custom_figures], ["custom_old", "custom_new1"])
		apply_figures(self.doc, deleted=["custom_old"])
		self.assertEqual([r.figure_name for r in self.doc.custom_figures], ["New"])

	def test_new_figure_takes_part_in_the_layout(self):
		apply_layout(
			self.doc,
			{
				"figures": {"custom_new1": {"figure_name": "New", "equation": "revenue"}},
				"cards": ["custom_new1", "dso"],
				"targets": {"custom_new1": {"direction": ">=", "target": 5}},
			},
		)
		row = self.doc.custom_figures[1]
		self.assertEqual((row.show_card, row.card_order, row.target, row.show), (1, 1, 5, 1))

	def test_only_builder_fields_and_codes(self):
		apply_figures(self.doc, {"custom_old": {"figure_name": "X", "equation": "cash", "parent": "Other", "show": 0}})
		self.assertEqual((self.doc.custom_figures[0].show, self.doc.custom_figures[0].parent), (1, self.doc.name))
		with self.assertRaises(frappe.ValidationError):
			apply_figures(self.doc, {"custom_gone": {"figure_name": "X", "equation": "cash"}})

	def test_preview_matches_the_dashboard(self):
		from .api import preview_figure

		inputs = equation_inputs(period(0, days=181), period(1), period(1, has_data=False), {"annualize_ytd": 1})
		self.assertIsNone(inputs["before_previous"])
		fig = figure(equation="net_income * annual / total_assets - prev_cash * 0")
		row = preview_figure("custom_new1", frappe.as_json(fig), frappe.as_json(inputs))["row"]
		saved = compute_custom_figures(period(0, days=181), period(1), frappe._dict(custom_figures=[fig]))[0]
		self.assertEqual((row["current"], row["previous"]), (saved["current"], saved["previous"]))
		self.assertIn("revenu", preview_figure("custom_new1", '{"equation": "revenu"}', "{}")["error"])
