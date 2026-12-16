"""Custom figures of Financial KPI Settings, as rows like the ones of compute_ratios()."""

import re

import frappe
from frappe import _

from .equation import EquationError, evaluate, get_names, parse
from .ratios import annualization_factor, status


def custom_code(row):
	"""Built-in codes never start with custom_, so the two cannot clash."""
	return row.get("draft_code") or f"custom_{row.name}"


# what the dashboard's figure builder can change; the target is part of the layout
FIGURE_FIELDS = ("figure_name", "figure_name_ar", "group", "format", "equation", "description")
NEW_CODE = re.compile(r"custom_new\d+")  # a figure of the builder that is not saved yet


def apply_figures(settings, figures=None, deleted=None):
	"""Put the builder's unsaved work into a Financial KPI Settings document.

	figures: code -> values of new and changed figures, deleted: codes of removed ones.
	"""
	rows = {custom_code(row): row for row in settings.custom_figures}
	for code, values in (figures or {}).items():
		values = {field: values.get(field) for field in FIGURE_FIELDS}
		if code in rows:
			rows[code].update(values)
		elif NEW_CODE.fullmatch(code):
			# draft_code is not a field, it only links the row to the layout until it is saved
			settings.append("custom_figures", {**values, "draft_code": code, "show": 1, "show_card": 0})
		else:
			frappe.throw(_("Unknown figure {0}. Refresh the dashboard and try again.").format(code))
	for code in deleted or []:
		if code in rows:
			settings.remove(rows[code])


def equation_inputs(current, previous, before_previous, settings):
	"""Everything an equation can use, so the builder's preview needs no ledger queries."""

	names = get_names(settings)

	def values(x):
		x = with_data(x)
		return x and {name: x.get(name) for name in names if name != "annual"}

	return {
		"current": values(current),
		"previous": values(previous),
		"before_previous": values(before_previous),
		"annualize": int(bool((settings or {}).get("annualize_ytd", 1))),
		# the preview has no settings to read the codes from
		"custom": [row.code for row in (settings or {}).get("custom_inputs") or []],
	}


def with_data(inputs):
	"""A period before the books start has no figures, not zero figures."""
	return None if inputs is None or inputs.get("has_data") is False else inputs


def compute_custom_figures(current, previous=None, settings=None, before_previous=None):
	settings = settings or {}
	annualize = bool(settings.get("annualize_ytd", 1))
	previous, before_previous = with_data(previous), with_data(before_previous)
	known = get_names(settings)
	rows = []
	for row in settings.get("custom_figures") or []:
		try:
			expression, names = parse(row.equation, known)
		except EquationError:
			# saved before a name was removed: show the figure without a value, not a broken dashboard
			expression, names = None, set()
		cur = prev = None
		if expression is not None:
			cur = evaluate(expression, current, previous, annualize)
			if previous is not None:
				prev = evaluate(expression, previous, before_previous, annualize)
		direction = row.direction or ""
		target = row.target if direction else None
		rows.append(
			{
				"code": custom_code(row),
				"custom": True,
				"label": row.figure_name,
				"label_ar": row.figure_name_ar or row.figure_name,
				"group": row.group,
				"fmt": (row.format or "Ratio").lower(),
				"annualized": "annual" in names and annualization_factor(current.days, annualize) != 1.0,
				"current": cur,
				"previous": prev,
				"change": cur - prev if cur is not None and prev is not None else None,
				"target": target,
				"direction": direction,
				"status": status(cur, target, direction),
				"show": row.show,
				"formula_ar": row.equation,
				"explain_ar": row.description or "",
			}
		)
	return rows
