"""What the Financial KPIs dashboard shows for a company, from Financial KPI Settings."""

from frappe.utils import cint

from .custom import custom_code
from .definitions import RATIOS, SECTIONS, default_card


def get_cards(settings=None):
	"""Codes of the ratios and custom figures shown as cards, in display order.

	Ratios without a settings row keep their default card. Cards without an order
	come last; equal orders follow the order of the ratios table,
	with custom figures after the built-in ratios.
	"""
	cards = {label: default_card(label) for label in RATIOS}
	for row in (settings or {}).get("targets") or []:
		if row.ratio in cards:
			cards[row.ratio] = (cint(row.get("show_card")), cint(row.get("card_order")))
	shown = [(order, RATIOS[label]["code"]) for label, (show, order) in cards.items() if show]
	for row in (settings or {}).get("custom_figures") or []:
		if cint(row.get("show_card")):
			shown.append((cint(row.get("card_order")), custom_code(row)))
	# sort() is stable, so ties keep the order above
	shown.sort(key=lambda card: card[0] or float("inf"))
	return [code for _order, code in shown]


def get_layout(settings=None):
	settings = settings or {}
	return {
		"cards": get_cards(settings),
		"sections": {section: bool(cint(settings.get(field, 1))) for section, field in SECTIONS.items()},
	}
