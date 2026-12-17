# Copyright (c) 2026, Custom
# License: GNU General Public License v3. See license.txt

"""Tax paid on purchase invoices, one row per invoice, tax account and tax rate.

Only submitted invoices are listed unless the Status filter says otherwise. Each selected status is
a state of the active Purchase Invoice workflow, or a document status (Draft, Submitted, Cancelled);
invoices matching any of them are listed. A Status column is shown for several statuses, or for
anything other than submitted invoices. "All" includes drafts and cancelled invoices, in the
totals too.

Amounts are in company currency and come from the invoice's Item Wise Tax Details, so an
invoice mixing rates is split correctly. Returns are negative.

By default only taxes added to the invoice on accounts of type "Tax" are listed, which leaves
out withholding tax (deducted), rounding and other charges. Selecting a Tax Account lists that
account whatever its type; deducted taxes then show as negative.
"""

import frappe
from frappe import _
from frappe.model.workflow import get_workflow_name
from frappe.utils import cint, flt, getdate

CURRENCY = "Company:company:default_currency"

DOCSTATUS = {"Draft": 0, "Submitted": 1, "Cancelled": 2}
DEFAULT_STATUS = "Submitted"
ALL_STATUSES = "All"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	workflow = get_workflow()
	statuses = get_statuses(filters)
	docstatuses = get_docstatuses(statuses, workflow)

	data = get_data(filters, workflow, statuses)
	if data:
		data.append(get_total_row(data, filters))

	return get_columns(show_status=len(statuses) > 1 or docstatuses != {1}), data


def validate_filters(filters):
	for fieldname, label in (
		("company", _("Company")),
		("from_date", _("From Date")),
		("to_date", _("To Date")),
	):
		if not filters.get(fieldname):
			frappe.throw(_("{0} is mandatory").format(label))

	if getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date cannot be after To Date"))


def get_workflow():
	"""State field and {state: document statuses} of the active Purchase Invoice workflow, if any."""
	workflow = frappe._dict(state_field=None, states={})

	name = get_workflow_name("Purchase Invoice")
	if not name:
		return workflow

	doc = frappe.get_cached_doc("Workflow", name)
	if not frappe.db.has_column("Purchase Invoice", doc.workflow_state_field):
		return workflow

	workflow.state_field = doc.workflow_state_field
	for row in doc.states:
		workflow.states.setdefault(row.state, set()).add(cint(row.doc_status))
	return workflow


def get_statuses(filters):
	"""Selected statuses. A single status is accepted too, as saved by the former Select filter."""
	statuses = filters.status or [DEFAULT_STATUS]
	if isinstance(statuses, str):
		statuses = [statuses]
	if ALL_STATUSES in statuses:
		return [ALL_STATUSES]
	return list(dict.fromkeys(statuses))


def get_docstatuses(statuses, workflow):
	"""Document statuses covered by the given statuses. Workflow states win over document statuses."""
	docstatuses = set()
	for status in statuses:
		if status == ALL_STATUSES:
			docstatuses.update(DOCSTATUS.values())
		elif status in workflow.states:
			docstatuses.update(workflow.states[status])
		elif status in DOCSTATUS:
			docstatuses.add(DOCSTATUS[status])
		else:
			frappe.throw(_("Invalid Status: {0}").format(status))
	return docstatuses


def get_status_condition(filters, workflow, statuses, state_column):
	"""SQL condition matching invoices in any of the statuses. Its values are added to filters."""
	conditions = []
	for i, status in enumerate(statuses):
		filters[f"docstatuses_{i}"] = tuple(get_docstatuses([status], workflow))
		condition = f"pi.docstatus IN %(docstatuses_{i})s"
		if status in workflow.states:
			filters[f"state_{i}"] = status
			condition = f"({condition} AND {state_column} = %(state_{i})s)"
		conditions.append(condition)
	return f"({' OR '.join(conditions)})"


def get_columns(show_status=False):
	def column(label, fieldname, fieldtype, width, options=None):
		return {
			"label": label,
			"fieldname": fieldname,
			"fieldtype": fieldtype,
			"width": width,
			"options": options,
		}

	columns = [
		column(_("Purchase Invoice"), "purchase_invoice", "Link", 180, "Purchase Invoice"),
		column(_("Posting Date"), "posting_date", "Date", 110),
		column(_("Supplier Invoice No"), "bill_no", "Data", 150),
		column(_("Supplier Date"), "bill_date", "Date", 110),
		column(_("Amount"), "amount", "Currency", 130, CURRENCY),
		column(_("Tax Rate"), "tax_rate", "Percent", 90),
		column(_("Total Taxes"), "total_taxes", "Currency", 130, CURRENCY),
		column(_("Total"), "total", "Currency", 130, CURRENCY),
		column(_("Tax Id"), "tax_id", "Data", 150),
		column(_("Supplier"), "supplier_name", "Data", 220),
		column(_("Title"), "title", "Data", 280),
	]

	if show_status:
		columns.insert(1, column(_("Status"), "status", "Data", 100))

	return columns


def get_data(filters, workflow, statuses):
	state_column = f"pi.`{workflow.state_field}`" if workflow.state_field else "NULL"

	conditions = [
		get_status_condition(filters, workflow, statuses, state_column),
		"pi.company = %(company)s",
		"pi.posting_date BETWEEN %(from_date)s AND %(to_date)s",
	]

	if filters.tax_account:
		conditions.append("tax.account_head = %(tax_account)s")
	else:
		conditions.append("acc.account_type = 'Tax' AND tax.add_deduct_tax = 'Add'")

	if filters.supplier:
		conditions.append("pi.supplier = %(supplier)s")

	if flt(filters.tax_rate):
		conditions.append("ABS(IFNULL(detail.rate, tax.rate) - %(tax_rate)s) < 0.001")

	if filters.invoice_type:
		conditions.append("pi.is_return = %(is_return)s")
		filters.is_return = 1 if filters.invoice_type == "Return" else 0

	# Both amounts of a detail row are negative for a deducted tax: flip the taxable amount back.
	# Tax rows without details (not created by the tax calculation) fall back to the invoice totals.
	data = frappe.db.sql(
		f"""
		SELECT
			pi.name AS purchase_invoice,
			pi.docstatus,
			{state_column} AS workflow_state,
			pi.posting_date,
			pi.bill_no,
			pi.bill_date,
			SUM(
				IF(detail.name IS NULL, pi.base_net_total,
					IF(tax.add_deduct_tax = 'Deduct', -1, 1) * detail.taxable_amount)
			) AS amount,
			IFNULL(detail.rate, tax.rate) AS tax_rate,
			SUM(
				IF(detail.name IS NULL,
					IF(tax.add_deduct_tax = 'Deduct', -1, 1) * tax.base_tax_amount_after_discount_amount,
					detail.amount)
			) AS total_taxes,
			COALESCE(NULLIF(pi.tax_id, ''), supplier.tax_id) AS tax_id,
			IFNULL(NULLIF(pi.supplier_name, ''), pi.supplier) AS supplier_name,
			pi.title
		FROM `tabPurchase Invoice` pi
		INNER JOIN `tabPurchase Taxes and Charges` tax
			ON tax.parent = pi.name AND tax.parenttype = 'Purchase Invoice'
		INNER JOIN `tabAccount` acc ON acc.name = tax.account_head
		LEFT JOIN `tabItem Wise Tax Detail` detail
			ON detail.parent = pi.name
			AND detail.parenttype = 'Purchase Invoice'
			AND detail.tax_row = tax.name
		LEFT JOIN `tabSupplier` supplier ON supplier.name = pi.supplier
		WHERE {" AND ".join(conditions)}
		GROUP BY pi.name, tax.account_head, IFNULL(detail.rate, tax.rate)
		ORDER BY pi.posting_date, pi.name, tax_rate DESC
		""",
		filters,
		as_dict=True,
	)

	status_labels = {docstatus: _(status) for status, docstatus in DOCSTATUS.items()}
	for row in data:
		# A state left behind by a change made outside the workflow does not describe the invoice
		if row.docstatus in workflow.states.get(row.workflow_state, ()):
			row.status = _(row.workflow_state)
		else:
			row.status = status_labels[row.docstatus]
		row.company = filters.company
		row.amount = flt(row.amount, 2)
		row.total_taxes = flt(row.total_taxes, 2)
		row.total = flt(row.amount + row.total_taxes, 2)

	return data


def get_total_row(data, filters):
	total = frappe._dict(
		purchase_invoice=_("Total"),
		company=filters.company,
		is_total_row=1,
	)
	for fieldname in ("amount", "total_taxes", "total"):
		total[fieldname] = flt(sum(row[fieldname] for row in data), 2)
	return total
