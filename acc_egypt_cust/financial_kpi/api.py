import frappe
from frappe import _
from frappe.utils import add_days, add_years, date_diff, getdate

from .custom import compute_custom_figures, equation_inputs, with_data
from .definitions import EQUATION_TOTALS, LINES
from .equation import PREVIOUS, EquationError, evaluate, get_names, parse
from .inputs import ACCOUNTS, EQUATION, InputError, check_input, input_accounts
from .layout import apply_draft, apply_layout, get_layout
from .lines import get_inputs, get_settings
from .ratios import Inputs, compute_ratios, flatten
from .trend import get_monthly_trend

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
def get_ratios(company, from_date, to_date, compare="last_year", draft=None):
	"""Ratios for a period vs its comparison period, plus the inputs behind them."""
	_check_permission(company)
	if compare not in COMPARE_MODES:
		frappe.throw(_("Unknown comparison {0}").format(compare))
	if getdate(from_date) > getdate(to_date):
		frappe.throw(_("From Date must be before To Date"))

	settings = get_settings(company)
	modified = str(settings.get("modified") or "")
	if draft:
		# figures being built in Customize mode, not saved yet
		draft = frappe.parse_json(draft)
		settings = _editable(settings, company)
		apply_draft(settings, draft)
	current, previous, before_previous = _get_periods(company, from_date, to_date, compare, settings)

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
	for row, before in zip(current.custom_inputs, previous.custom_inputs):
		lines.append(
			{
				"code": row.code,
				"label": row.label,
				"label_ar": row.label_ar,
				"source": "custom",
				"current": row.value,
				"previous": before.value if has_previous else None,
				"accounts": _net_included_accounts(row.accounts),
			}
		)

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
		"settings_modified": modified,
		"equation_names": _equation_names(settings),
		"equation_inputs": equation_inputs(periods[0], periods[1], periods[3], settings),
	}


@frappe.whitelist()
def get_trend(company, to_date):
	"""Revenue and net income of the 12 months up to to_date."""
	_check_permission(company)
	return get_monthly_trend(company, to_date, get_settings(company))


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
	settings = _editable(settings, company)
	apply_layout(settings, frappe._dict(frappe.parse_json(layout)))
	settings.save()


def _get_periods(company, from_date, to_date, compare, settings):
	"""Inputs of the period, the one it is compared with, and the one before that."""
	previous = comparison_period(from_date, to_date, compare)
	before_previous = comparison_period(*previous, compare)
	return [get_inputs(company, *dates, settings) for dates in ((from_date, to_date), previous, before_previous)]


def _editable(settings, company):
	return settings if settings.get("name") else frappe.new_doc("Financial KPI Settings", company=company)


@frappe.whitelist()
def preview_figure(code, figure, inputs):
	"""Dashboard row of a figure being built. inputs: equation_inputs of the dashboard's data."""
	if not frappe.has_permission("Financial KPI Settings", "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	figure = frappe._dict(frappe.parse_json(figure), draft_code=code, show=1)
	inputs = frappe.parse_json(inputs)
	settings = frappe._dict(
		custom_figures=[figure],
		custom_inputs=[frappe._dict(code=code, input_name=code) for code in inputs.get("custom") or []],
		annualize_ytd=inputs.get("annualize"),
	)
	try:
		parse(figure.equation, get_names(settings))
	except EquationError as e:
		return {"error": str(e)}
	current, previous, before_previous = (
		Inputs(inputs[period]) if inputs.get(period) else None
		for period in ("current", "previous", "before_previous")
	)
	return {"row": compute_custom_figures(current or Inputs(), previous, settings, before_previous)[0]}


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
def preview_input(company, code, draft, from_date, to_date, compare="last_year"):
	"""Value of a custom input being built. draft: the dashboard's draft with this input in it."""
	_check_permission(company)
	if compare not in COMPARE_MODES:
		frappe.throw(_("Unknown comparison {0}").format(compare))
	settings = _editable(get_settings(company), company)
	apply_draft(settings, frappe.parse_json(draft))
	row = next(row for row in settings.custom_inputs if row.code == code)
	try:
		check_input(settings, row)
	except InputError as e:
		return {"error": str(e)}
	current, previous = (
		next(i.value for i in period.custom_inputs if i.code == code) if period.has_data else None
		for period in _get_periods(company, from_date, to_date, compare, settings)[:2]
	)
	return {"current": current, "previous": previous}


@frappe.whitelist()
def get_accounts(company):
	"""Chart of accounts, parents before children, for choosing the accounts of an input."""
	_check_permission(company)
	return [
		{
			"name": a.name,
			"label": f"{a.account_number} - {a.account_name}" if a.account_number else a.account_name,
			"parent": a.parent_account,
			"is_group": a.is_group,
			"root_type": a.root_type,
		}
		for a in frappe.get_all(
			"Account",
			filters={"company": company},
			fields=["name", "account_name", "account_number", "parent_account", "is_group", "root_type"],
			order_by="lft",
		)
	]


@frappe.whitelist()
def get_equation_names(company=None):
	"""Names a custom figure's equation can use, for the help list in the settings."""
	if not company:
		return _equation_names()
	_check_permission(company)
	return _equation_names(get_settings(company))


def _equation_names(settings=None):
	settings = settings or {}
	custom = {row.code: row for row in settings.get("custom_inputs") or []}
	lines = {d["code"] for d in LINES.values()}
	names = [
		{
			"name": name,
			"label": label if name in custom else _(label),
			"label_ar": label_ar,
			"kind": "custom" if name in custom else "input" if name in lines else "total" if name in EQUATION_TOTALS else "other",
		}
		for name, (label, label_ar) in get_names(settings).items()
	]
	for n in names:
		if row := custom.get(n["name"]):
			n["input"] = {
				"input_name": row.input_name,
				"input_name_ar": row.input_name_ar or "",
				"method": row.method or ACCOUNTS,
				"measure": row.measure,
				"equation": row.equation or "",
				"accounts": []
				if row.method == EQUATION
				else [{"account": r.account, "sign": r.sign} for r in input_accounts(settings, row.code)],
			}
	return names


@frappe.whitelist()
def test_equation(company, equation, from_date, to_date):
	"""Value of an equation for one period, with the inputs it used. Saves nothing."""
	_check_permission(company)
	if getdate(from_date) > getdate(to_date):
		frappe.throw(_("From Date must be before To Date"))
	settings = get_settings(company)
	labels = get_names(settings)
	try:
		expression, used = parse(equation, labels)
	except EquationError as e:
		frappe.throw(str(e), title=_("Equation"))

	annualize = bool(settings.get("annualize_ytd", 1))
	current = flatten(get_inputs(company, from_date, to_date, settings))
	# the dashboard's default comparison
	previous = with_data(flatten(get_inputs(company, *comparison_period(from_date, to_date), settings)))
	inputs = []
	for name in sorted(used):
		base = name.removeprefix(PREVIOUS)
		label = _(labels[base][0])
		inputs.append(
			{
				"name": name,
				"label": label if base == name else _("{0} (same period last year)").format(label),
				"value": evaluate(parse(name, labels)[0], current, previous, annualize),
			}
		)
	return {
		"value": evaluate(expression, current, previous, annualize),
		"inputs": inputs,
		"currency": frappe.get_cached_value("Company", company, "default_currency"),
	}
