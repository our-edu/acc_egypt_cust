"""Custom figures of Financial KPI Settings, as rows like the ones of compute_ratios()."""

from .equation import EquationError, evaluate, parse
from .ratios import annualization_factor, status


def custom_code(row):
	"""Built-in codes never start with custom_, so the two cannot clash."""
	return f"custom_{row.name}"


def with_data(inputs):
	"""A period before the books start has no figures, not zero figures."""
	return None if inputs is None or inputs.get("has_data") is False else inputs


def compute_custom_figures(current, previous=None, settings=None, before_previous=None):
	settings = settings or {}
	annualize = bool(settings.get("annualize_ytd", 1))
	previous, before_previous = with_data(previous), with_data(before_previous)
	rows = []
	for row in settings.get("custom_figures") or []:
		try:
			expression, names = parse(row.equation)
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
