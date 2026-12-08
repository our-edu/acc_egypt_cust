import frappe
from frappe import _

from .lines import get_inputs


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
