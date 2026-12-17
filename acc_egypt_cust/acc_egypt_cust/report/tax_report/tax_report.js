// Copyright (c) 2026, Custom
// License: GNU General Public License v3. See license.txt

// Statuses come from the active Purchase Invoice workflow, whose definition is loaded with the
// doctype before this script runs. Without a workflow the document statuses are offered.
function get_tax_report_statuses() {
	const doctype = "Purchase Invoice";
	let states = [];
	if (frappe.get_meta(doctype) && frappe.workflow.get_state_fieldname(doctype)) {
		states = frappe.workflow.workflows[doctype].states || [];
	}
	if (!states.length) {
		return { options: ["All", "Draft", "Submitted", "Cancelled"], default: "Submitted" };
	}

	const unique = (rows) => [...new Set(rows.map((row) => row.state))];
	const submitted = unique(states.filter((row) => cint(row.doc_status) === 1));
	// The default must cover every submitted invoice, so it is a workflow state only if there is just one
	if (submitted.length === 1) {
		return { options: ["All", ...unique(states)], default: submitted[0] };
	}
	return { options: [...new Set(["All", "Submitted", ...unique(states)])], default: "Submitted" };
}

frappe.query_reports["Tax Report"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.quarter_start(),
			reqd: 1,
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.quarter_end(),
			reqd: 1,
		},
		{
			fieldname: "supplier",
			label: __("Supplier"),
			fieldtype: "Link",
			options: "Supplier",
		},
		{
			fieldname: "tax_account",
			label: __("Tax Account"),
			fieldtype: "Link",
			options: "Account",
			get_query: () => ({
				filters: { company: frappe.query_report.get_filter_value("company"), is_group: 0 },
			}),
		},
		{
			fieldname: "tax_rate",
			label: __("Tax Rate"),
			fieldtype: "Float",
		},
		{
			fieldname: "invoice_type",
			label: __("Invoice Type"),
			fieldtype: "Select",
			options: ["", "Invoice", "Return"],
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "MultiSelectList",
			options: get_tax_report_statuses().options.map((status) => ({
				value: status,
				label: __(status),
				description: "",
			})),
			// Shown when nothing is selected: the report then lists submitted invoices
			placeholder: __("Submitted"),
		},
	],

	// A MultiSelectList ignores "default", so the default status is selected here, unless the
	// report was opened with a status. Options are loaded first for the translated labels.
	async onload(report) {
		const status = report.get_filter("status");
		await status.set_options();
		const selected = status.get_value();
		await status.set_value(selected.length ? selected : [get_tax_report_statuses().default]);
		// Let the change event pass while refreshing is still off, or the report would load twice
		await frappe.timeout(0);
	},

	formatter(value, row, column, data, default_formatter) {
		if (data && data.is_total_row) {
			if (column.fieldname === "purchase_invoice") {
				return `<b>${frappe.utils.escape_html(value || "")}</b>`;
			}
			// No rate on the total row: leave it blank rather than 0%
			if (column.fieldname === "tax_rate") return "";
			return `<b>${default_formatter(value, row, column, data)}</b>`;
		}
		return default_formatter(value, row, column, data);
	},
};
