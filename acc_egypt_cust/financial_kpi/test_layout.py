"""Run: bench --site <site> run-tests --module <app>.financial_kpi.test_layout"""

import unittest

import frappe

from .definitions import DEFAULT_CARDS, RATIOS, SECTIONS
from .layout import apply_layout, get_cards, get_layout

DEFAULT_CODES = [RATIOS[label]["code"] for label in DEFAULT_CARDS]


def settings(*rows, **fields):
	return frappe._dict(targets=[frappe._dict(zip(("ratio", "show_card", "card_order"), r)) for r in rows], **fields)


class TestLayout(unittest.TestCase):
	def test_defaults_without_settings(self):
		self.assertEqual(get_cards(), DEFAULT_CODES)
		self.assertEqual(get_cards(settings()), DEFAULT_CODES)
		self.assertTrue(all(get_layout()["sections"].values()))

	def test_hide_card(self):
		self.assertEqual(get_cards(settings(("Quick Ratio", 0, 2))), [c for c in DEFAULT_CODES if c != "quick_ratio"])

	def test_order(self):
		cards = get_cards(settings(*[(label, 1, 12 - i) for i, label in enumerate(DEFAULT_CARDS)]))
		self.assertEqual(cards, DEFAULT_CODES[::-1])

	def test_card_without_order_is_last(self):
		self.assertEqual(get_cards(settings(("Cash Ratio", 1, 0))), [*DEFAULT_CODES, "cash_ratio"])

	def test_equal_orders_follow_ratio_order(self):
		self.assertEqual(get_cards(settings(("Quick Ratio", 1, 1)))[:2], ["current_ratio", "quick_ratio"])

	def test_all_cards_hidden(self):
		self.assertEqual(get_cards(settings(*[(label, 0, 0) for label in RATIOS])), [])

	def test_hidden_sections(self):
		sections = get_layout(settings(show_inputs=0, show_cycle_chart=0))["sections"]
		self.assertEqual({k for k, shown in sections.items() if not shown}, {"inputs", "cycle"})

	def test_section_fields_exist(self):
		meta = frappe.get_meta("Financial KPI Settings")
		for field in SECTIONS.values():
			self.assertTrue(meta.has_field(field), field)


class TestApplyLayout(unittest.TestCase):
	def setUp(self):
		self.doc = frappe.new_doc("Financial KPI Settings", company="_Test")
		self.doc.append("custom_figures", {"figure_name": "Mine", "equation": "cash", "show": 1, "show_card": 1})
		self.doc.custom_figures[0].name = "mine"

	def apply(self, **layout):
		apply_layout(self.doc, layout)
		return {RATIOS[row.ratio]["code"]: row for row in self.doc.targets}

	def test_cards_are_saved_in_order(self):
		cards = ["cash_ratio", "custom_mine", "dso"]
		self.assertEqual(len(self.apply(cards=cards)), len(RATIOS))
		self.assertEqual(get_cards(self.doc), cards)
		self.apply(cards=cards[::-1])
		self.assertEqual(get_cards(self.doc), cards[::-1])

	def test_no_cards(self):
		self.apply(cards=[])
		self.assertEqual(get_cards(self.doc), [])

	def test_table_and_sections(self):
		rows = self.apply(table={"dso": False, "custom_mine": False}, sections={"inputs": False})
		self.assertEqual((rows["dso"].show, rows["dio"].show, self.doc.custom_figures[0].show), (0, 1, 0))
		self.assertFalse(get_layout(self.doc)["sections"]["inputs"])
		self.assertTrue(get_layout(self.doc)["sections"]["cycle"])

	def test_targets(self):
		rows = self.apply(
			targets={"gross_margin": {"direction": ">=", "target": 0.4}, "dso": {"direction": "", "target": None}}
		)
		self.assertEqual((rows["gross_margin"].target, rows["gross_margin"].direction), (0.4, ">="))
		self.assertEqual(rows["dso"].direction, "")
		self.assertEqual(rows["dio"].target, 75)

	def test_rejects_unknown_values(self):
		with self.assertRaises(frappe.ValidationError):
			self.apply(cards=["custom_deleted"])
		with self.assertRaises(frappe.ValidationError):
			self.apply(targets={"dso": {"direction": "=="}})
