// Copyright (c) 2026, OurEdu and contributors
// For license information, please see license.txt

const KPI_METHOD = "acc_egypt_cust.acc_egypt_cust.doctype.financial_kpi_settings.financial_kpi_settings";

frappe.ui.form.on("Financial KPI Settings", {
	onload(frm) {
		frappe.call(`${KPI_METHOD}.get_line_root_types`).then((r) => {
			frm.__line_root_types = r.message || {};
		});
		frappe.call(`${KPI_METHOD}.get_ratio_defaults`).then((r) => {
			frm.__ratio_defaults = r.message || {};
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
		if (!frm.is_new()) {
			frm.add_custom_button(__("Preview Lines"), () => {
				if (frm.is_dirty()) {
					frappe.msgprint(__("Save the settings first, the preview uses the saved Account Map."));
					return;
				}
				show_lines_preview(frm.doc.company);
			});
		}
	},

	company(frm) {
		if ((frm.doc.account_map || []).length) {
			frappe.msgprint(__("The company changed: review the Account Map, its accounts must belong to the new company."));
		}
	},
});

function default_period() {
	const today = frappe.datetime.get_today();
	try {
		const fy = erpnext.utils.get_fiscal_year(today, true);
		if (fy && fy[1]) return [fy[1], today];
	} catch (e) {
		// no fiscal year for today: fall back to the calendar year
	}
	return [`${today.slice(0, 4)}-01-01`, today];
}

function show_lines_preview(company) {
	const [from_date, to_date] = default_period();
	const d = new frappe.ui.Dialog({
		title: __("Line Preview: {0}", [company]),
		size: "extra-large",
		fields: [
			{ fieldname: "from_date", fieldtype: "Date", label: __("From Date"), default: from_date, reqd: 1 },
			{ fieldtype: "Column Break" },
			{ fieldname: "to_date", fieldtype: "Date", label: __("To Date"), default: to_date, reqd: 1 },
			{ fieldtype: "Section Break" },
			{ fieldname: "result", fieldtype: "HTML" },
		],
		primary_action_label: __("Refresh"),
		primary_action: () => load(),
	});

	const fmt = (v) => (v === null || v === undefined ? "—" : format_currency(v));
	const source_badge = {
		mapped: `<span class="indicator-pill green">${__("Mapped")}</span>`,
		default: `<span class="indicator-pill blue">${__("Default")}</span>`,
		unmapped: `<span class="indicator-pill orange">${__("Unmapped")}</span>`,
	};

	function render(data) {
		const warnings = (data.warnings || [])
			.map((w) => `<div class="alert alert-warning" style="margin-bottom:6px">${frappe.utils.escape_html(w)}</div>`)
			.join("");
		const rows = data.lines
			.map((l) => {
				const accounts = l.accounts.length
					? `<details><summary>${__("{0} accounts", [l.accounts.length])}</summary><ul style="margin:4px 0 0 0">${l.accounts
							.map(
								(a) =>
									`<li>${a.sign < 0 ? "<b>−</b> " : ""}<a href="/app/account/${encodeURIComponent(a.account)}" target="_blank">${frappe.utils.escape_html(a.account)}</a></li>`
							)
							.join("")}</ul></details>`
					: `<span class="text-muted">${l.source === "default" && ["revenue", "opex"].includes(l.code) ? __("Root total minus other lines") : "—"}</span>`;
				return `<tr>
					<td><b>${frappe.utils.escape_html(l.label)}</b><div class="text-muted small">${frappe.utils.escape_html(l.label_ar)}</div></td>
					<td>${source_badge[l.source] || ""}</td>
					<td class="text-muted small">${l.kind === "Balance Sheet" ? __("Closing") : __("Period")}</td>
					<td class="text-right">${l.kind === "Balance Sheet" ? fmt(l.opening) : ""}</td>
					<td class="text-right"><b>${fmt(l.value)}</b></td>
					<td>${accounts}</td>
				</tr>`;
			})
			.join("");
		const t = data.totals;
		const totals = [
			[__("Total Assets"), t.total_assets],
			[__("Total Liabilities"), t.total_liabilities],
			[__("Total Equity (incl. unclosed profit)"), t.total_equity],
			[__("Gross Profit"), t.gross_profit],
			["EBIT", t.ebit],
			["EBITDA", t.ebitda],
			[__("Net Income"), t.net_income],
			[__("Operating Cash Flow"), t.operating_cash_flow],
			[__("Capex"), t.capex],
			[__("Principal Repayments"), t.principal_repayments],
			[__("Free Cash Flow"), t.free_cash_flow],
			[__("Balance Check (should be 0)"), t.balance_check],
		]
			.map(([l, v]) => `<tr><td>${l}</td><td class="text-right">${fmt(v)}</td></tr>`)
			.join("");

		d.fields_dict.result.$wrapper.html(`
			${warnings}
			<table class="table table-bordered table-sm">
				<thead><tr><th>${__("Line")}</th><th>${__("Source")}</th><th>${__("Basis")}</th>
					<th class="text-right">${__("Opening")}</th><th class="text-right">${__("Amount")}</th><th>${__("Accounts")}</th></tr></thead>
				<tbody>${rows}</tbody>
			</table>
			<h6>${__("Totals and derived figures")}</h6>
			<table class="table table-bordered table-sm" style="max-width:520px"><tbody>${totals}</tbody></table>`);
	}

	function load() {
		const v = d.get_values();
		if (!v) return;
		d.fields_dict.result.$wrapper.html(`<div class="text-muted">${__("Loading...")}</div>`);
		frappe
			.call({
				method: "acc_egypt_cust.financial_kpi.api.preview_lines",
				args: { company, from_date: v.from_date, to_date: v.to_date },
			})
			.then((r) => render(r.message));
	}

	d.show();
	load();
}

frappe.ui.form.on("Financial KPI Account Map", {
	line(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.account) frappe.model.set_value(cdt, cdn, "account", "");
	},
});

frappe.ui.form.on("Financial KPI Target", {
	// Start from the ratio's defaults, so adding a row to change one thing keeps the rest
	ratio(frm, cdt, cdn) {
		const defaults = (frm.__ratio_defaults || {})[locals[cdt][cdn].ratio];
		if (defaults) frappe.model.set_value(cdt, cdn, defaults);
	},
});

frappe.ui.form.on("Financial KPI Custom Figure", {
	test_equation(frm, cdt, cdn) {
		if (!frm.doc.company) {
			frappe.msgprint(__("Select the company first."));
			return;
		}
		show_equation_test(frm.doc.company, locals[cdt][cdn]);
	},
});

function show_equation_test(company, row) {
	const esc = frappe.utils.escape_html;
	const [from_date, to_date] = default_period();
	const d = new frappe.ui.Dialog({
		title: __("Test Equation: {0}", [esc(row.figure_name || __("New Figure"))]),
		size: "large",
		fields: [
			{ fieldname: "equation", fieldtype: "Small Text", label: __("Equation"), default: row.equation, reqd: 1 },
			{ fieldtype: "Section Break" },
			{ fieldname: "from_date", fieldtype: "Date", label: __("From Date"), default: from_date, reqd: 1 },
			{ fieldtype: "Column Break" },
			{ fieldname: "to_date", fieldtype: "Date", label: __("To Date"), default: to_date, reqd: 1 },
			{ fieldtype: "Section Break" },
			{ fieldname: "result", fieldtype: "HTML" },
			{ fieldname: "names", fieldtype: "HTML" },
		],
		primary_action_label: __("Test"),
		primary_action: (v) => {
			const $result = d.fields_dict.result.$wrapper.empty();
			frappe
				.call({
					method: "acc_egypt_cust.financial_kpi.api.test_equation",
					args: { company, equation: v.equation, from_date: v.from_date, to_date: v.to_date },
					freeze: true,
				})
				.then((r) => $result.html(render_result(r.message)));
		},
		secondary_action_label: __("Use This Equation"),
		secondary_action: () => {
			frappe.model.set_value(row.doctype, row.name, "equation", d.get_value("equation"));
			d.hide();
		},
	});

	function render_result(data) {
		const number = (v) => (v === null || v === undefined ? "—" : format_number(v, null, 2));
		const formats = {
			Percent: (v) => `${format_number(v * 100, null, 1)}%`,
			Days: (v) => __("{0} days", [format_number(v, null, 0)]),
			Amount: (v) => format_currency(v, data.currency, 0),
		};
		const value =
			data.value === null
				? `— <span class="text-muted small">${__("An input has no value, or the equation divides by zero.")}</span>`
				: (formats[row.format] || number)(data.value);
		const inputs = data.inputs
			.map((i) => `<tr><td><code>${esc(i.name)}</code></td><td>${esc(i.label)}</td><td class="text-right">${number(i.value)}</td></tr>`)
			.join("");
		return `<h4>${__("Result")}: ${value}</h4>
			${inputs ? `<table class="table table-bordered table-sm"><tbody>${inputs}</tbody></table>` : ""}
			<p class="text-muted small">${__("Uses the saved Account Map. prev_ names use the same period last year here; the dashboard uses its selected comparison.")}</p>`;
	}

	frappe.call("acc_egypt_cust.financial_kpi.api.get_equation_names", { company }).then((r) => {
		const ar = (frappe.boot.lang || "").startsWith("ar");
		const rows = r.message
			.map((n) => `<tr><td><a data-name="${esc(n.name)}"><code>${esc(n.name)}</code></a></td><td>${esc(ar ? n.label_ar : n.label)}</td></tr>`)
			.join("");
		d.fields_dict.names.$wrapper
			.html(`<details ${row.equation ? "" : "open"}><summary>${__("Available names (click to add)")}</summary>
				<table class="table table-bordered table-sm"><tbody>${rows}</tbody></table></details>`)
			.on("click", "[data-name]", (e) => {
				const equation = d.get_value("equation") || "";
				d.set_value("equation", `${equation}${equation && !/[\s(]$/.test(equation) ? " " : ""}${e.currentTarget.dataset.name}`);
			});
	});

	d.show();
}
