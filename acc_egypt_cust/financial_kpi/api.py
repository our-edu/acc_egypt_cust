import frappe
from frappe import _
from frappe.utils import add_days, add_years, date_diff, getdate

from .custom import compute_custom_figures, with_data
from .equation import PREVIOUS, EquationError, evaluate, get_names, parse
from .layout import apply_layout, get_layout
from .lines import get_inputs, get_settings
from .ratios import compute_ratios, flatten

COMPARE_MODES = ("last_year", "previous_period")


def _net_included_accounts(signed_accounts):
	"""Accounts that count in a line after -1 exclusions cancel their +1 group row,
	so a General Ledger on them adds up to the line's value."""
	net = {}
	for name, sign in signed_accounts:
		net[name] = net.get(name, 0) + sign
	return [name for name, sign in net.items() if sign > 0]


def comparison_period(from_date, to_date, compare="last_year"):
	"""The period the current one is compared with: same dates a year earlier,
	or the period of the same length just before it."""
	from_date, to_date = getdate(from_date), getdate(to_date)
	if compare == "previous_period":
		length = date_diff(to_date, from_date) + 1
		return add_days(from_date, -length), add_days(from_date, -1)
	return add_years(from_date, -1), add_years(to_date, -1)


@frappe.whitelist()
def get_ratios(company, from_date, to_date, compare="last_year"):
	"""Ratios for a period vs its comparison period, plus the inputs behind them."""
	_check_permission(company)
	if compare not in COMPARE_MODES:
		frappe.throw(_("Unknown comparison {0}").format(compare))
	if getdate(from_date) > getdate(to_date):
		frappe.throw(_("From Date must be before To Date"))

	settings = get_settings(company)
	prev_from, prev_to = comparison_period(from_date, to_date, compare)
	before_from, before_to = comparison_period(prev_from, prev_to, compare)

	current = get_inputs(company, from_date, to_date, settings)
	previous = get_inputs(company, prev_from, prev_to, settings)
	before_previous = get_inputs(company, before_from, before_to, settings)

	has_previous = previous.has_data
	periods = (flatten(current), flatten(previous), settings, flatten(before_previous))
	lines = [
		{
			"code": code,
			"label": _(line.label),
			"label_ar": line.label_ar,
			"kind": line.kind,
			"source": line.source,
			"current": line.value,
			"previous": previous.lines[code].value if has_previous else None,
			"accounts": _net_included_accounts(line.accounts),
		}
		for code, line in current.lines.items()
	]

	return {
		"company": company,
		"currency": frappe.get_cached_value("Company", company, "default_currency"),
		"periods": {
			"current": [current.from_date, current.to_date],
			"previous": [previous.from_date, previous.to_date],
		},
		"has_previous": has_previous,
		"ratios": compute_ratios(*periods) + compute_custom_figures(*periods),
		"lines": lines,
		"totals": {"current": current.totals, "previous": previous.totals if has_previous else None},
		"warnings": current.warnings,
		"layout": get_layout(settings),
		"settings_exists": bool(frappe.db.exists("Financial KPI Settings", {"company": company})),
		"settings_modified": str(settings.get("modified") or ""),
	}


@frappe.whitelist(methods=["POST"])
def save_layout(company, layout, modified=None):
	"""Save the dashboard's Customize mode. modified: settings_modified of the data it started from."""
	_check_permission(company)
	settings = get_settings(company)
	if str(settings.get("modified") or "") != (modified or ""):
		frappe.throw(
			_("Someone else changed the dashboard settings in the meantime. Cancel and customize again."),
			title=_("Not Saved"),
		)
	if not settings.get("name"):
		settings = frappe.new_doc("Financial KPI Settings", company=company)
	apply_layout(settings, frappe._dict(frappe.parse_json(layout)))
	settings.save()


def _check_permission(company):
	if not frappe.has_permission("Financial KPI Settings", "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if not frappe.has_permission("Company", "read", company):
		frappe.throw(_("Not permitted for company {0}").format(company), frappe.PermissionError)


@frappe.whitelist()
def preview_lines(company, from_date, to_date):
	"""Line values with the accounts behind them, for checking the Account Map."""
	_check_permission(company)
	inputs = get_inputs(company, from_date, to_date)
	account_names = {
		a.name: a.account_name
		for a in frappe.get_all("Account", filters={"company": company}, fields=["name", "account_name"])
	}
	lines = []
	for line in inputs.lines.values():
		lines.append(
			{
				"code": line.code,
				"label": _(line.label),
				"label_ar": line.label_ar,
				"kind": line.kind,
				"value": line.value,
				"opening": line.opening,
				"source": line.source,
				"accounts": [
					{"account": name, "account_name": account_names.get(name, name), "sign": sign}
					for name, sign in line.accounts
				],
			}
		)
	return {
		"from_date": inputs.from_date,
		"to_date": inputs.to_date,
		"lines": lines,
		"totals": inputs.totals,
		"warnings": inputs.warnings,
	}


@frappe.whitelist()
def get_equation_names():
	"""Names a custom figure's equation can use, for the help list in the settings."""
	return [{"name": name, "label": _(label), "label_ar": label_ar} for name, (label, label_ar) in get_names().items()]


@frappe.whitelist()
def test_equation(company, equation, from_date, to_date):
	"""Value of an equation for one period, with the inputs it used. Saves nothing."""
	_check_permission(company)
	if getdate(from_date) > getdate(to_date):
		frappe.throw(_("From Date must be before To Date"))
	try:
		expression, used = parse(equation)
	except EquationError as e:
		frappe.throw(str(e), title=_("Equation"))

	settings = get_settings(company)
	annualize = bool(settings.get("annualize_ytd", 1))
	current = flatten(get_inputs(company, from_date, to_date, settings))
	# the dashboard's default comparison
	previous = with_data(flatten(get_inputs(company, *comparison_period(from_date, to_date), settings)))
	labels = get_names()
	inputs = []
	for name in sorted(used):
		base = name.removeprefix(PREVIOUS)
		label = _(labels[base][0])
		inputs.append(
			{
				"name": name,
				"label": label if base == name else _("{0} (same period last year)").format(label),
				"value": evaluate(parse(name)[0], current, previous, annualize),
			}
		)
	return {
		"value": evaluate(expression, current, previous, annualize),
		"inputs": inputs,
		"currency": frappe.get_cached_value("Company", company, "default_currency"),
	}
