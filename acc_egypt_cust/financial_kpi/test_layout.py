"""Run: bench --site <site> run-tests --module <app>.financial_kpi.test_layout"""

import unittest

import frappe

from .definitions import DEFAULT_CARDS, RATIOS, SECTIONS
from .layout import get_cards, get_layout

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
