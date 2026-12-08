// Copyright (c) 2026, OurEdu and contributors
// For license information, please see license.txt

const KPI_METHOD = "acc_egypt_cust.acc_egypt_cust.doctype.financial_kpi_settings.financial_kpi_settings";

frappe.ui.form.on("Financial KPI Settings", {
	onload(frm) {
		frappe.call(`${KPI_METHOD}.get_line_root_types`).then((r) => {
			frm.__line_root_types = r.message || {};
		});
	},

	setup(frm) {
		frm.set_query("account", "account_map", (doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			const filters = { company: doc.company };
			const roots = (frm.__line_root_types || {})[row.line];
			if (roots) filters.root_type = ["in", roots];
			return { filters };
		});
	},

	refresh(frm) {
		frm.add_custom_button(__("Load Default Targets"), () => {
			frm.call("load_default_targets").then(() => frm.dirty());
		});
	},

	company(frm) {
		if ((frm.doc.account_map || []).length) {
			frappe.msgprint(__("The company changed: review the Account Map, its accounts must belong to the new company."));
		}
	},
});

frappe.ui.form.on("Financial KPI Account Map", {
	line(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.account) frappe.model.set_value(cdt, cdn, "account", "");
	},
});
