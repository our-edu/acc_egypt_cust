"""What the Financial KPIs dashboard shows for a company, read from and saved to Financial KPI Settings."""

import frappe
from frappe import _
from frappe.utils import cint, flt

from .custom import apply_figures, custom_code
from .definitions import RATIOS, SECTIONS, default_card
from .inputs import apply_inputs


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
		"default_cards": get_cards(),
		"sections": {section: bool(cint(settings.get(field, 1))) for section, field in SECTIONS.items()},
	}


def apply_draft(settings, draft):
	"""Custom inputs and figures of Customize mode that are not saved yet."""
	apply_inputs(settings, draft.get("inputs"), draft.get("deleted_inputs"))
	apply_figures(settings, draft.get("figures"), draft.get("deleted"))


def apply_layout(settings, layout):
	"""Put what the user arranged on the dashboard into a Financial KPI Settings document.

	layout: cards (all card codes, in order), table (code -> shown), sections (section -> shown)
	and targets (code -> {direction, target}, only the changed ones), and the
	inputs and figures of apply_draft().
	"""
	apply_draft(settings, layout)
	# every ratio needs a row: one without a row would fall back to its default card
	settings.load_default_targets()
	rows = {RATIOS[row.ratio]["code"]: row for row in settings.targets}
	rows.update({custom_code(row): row for row in settings.custom_figures})

	cards, table, targets = layout.get("cards") or [], layout.get("table") or {}, layout.get("targets") or {}
	unknown = {*cards, *table, *targets} - set(rows)
	if unknown:
		frappe.throw(_("Unknown figure {0}. Refresh the dashboard and try again.").format(", ".join(sorted(unknown))))

	order = {code: i for i, code in enumerate(cards, start=1)}
	for code, row in rows.items():
		row.show_card = int(code in order)
		row.card_order = order.get(code, 0)
		if code in table:
			row.show = cint(table[code])
	for code, target in targets.items():
		direction = target.get("direction") or ""
		if direction not in ("", ">=", "<="):
			frappe.throw(_("Unknown direction {0}").format(direction))
		rows[code].direction = direction
		if direction:
			rows[code].target = flt(target.get("target"))
	for section, shown in (layout.get("sections") or {}).items():
		if section in SECTIONS:
			settings.set(SECTIONS[section], cint(shown))
