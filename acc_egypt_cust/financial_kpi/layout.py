"""What the Financial KPIs dashboard shows for a company, from Financial KPI Settings."""

from frappe.utils import cint

from .definitions import RATIOS, SECTIONS, default_card


def get_cards(settings=None):
	"""Codes of the ratios shown as cards, in display order.

	Ratios without a settings row keep their default card. Cards without an order
	come last; equal orders follow the order of the ratios table.
	"""
	cards = {label: default_card(label) for label in RATIOS}
	for row in (settings or {}).get("targets") or []:
		if row.ratio in cards:
			cards[row.ratio] = (cint(row.get("show_card")), cint(row.get("card_order")))
	shown = [(order or float("inf"), label) for label, (show, order) in cards.items() if show]
	# sort() is stable, so ties keep the order of RATIOS
	shown.sort(key=lambda card: card[0])
	return [RATIOS[label]["code"] for _order, label in shown]


def get_layout(settings=None):
	settings = settings or {}
	return {
		"cards": get_cards(settings),
		"sections": {section: bool(cint(settings.get(field, 1))) for section, field in SECTIONS.items()},
	}
