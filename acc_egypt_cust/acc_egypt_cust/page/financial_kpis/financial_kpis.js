// Copyright (c) 2026, OurEdu and contributors
// For license information, please see license.txt
//
// Financial KPIs: the CFO workbook dashboard ("لوحة المدير") on live ledger data.
// Data comes from <app>.financial_kpi.api.get_ratios.

const FKPI_API = "acc_egypt_cust.financial_kpi.api.get_ratios";

frappe.pages["financial-kpis"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Financial KPIs"),
		single_column: true,
	});
	wrapper.financial_kpis = new FinancialKPIs(page, wrapper);
};

frappe.pages["financial-kpis"].refresh = function (wrapper) {
	wrapper.financial_kpis && wrapper.financial_kpis.on_show();
};

const AR = (frappe.boot.lang || "").startsWith("ar");
const t = (en, ar) => (AR ? ar : __(en));
const esc = (s) => frappe.utils.escape_html(s == null ? "" : String(s));

const GROUPS = {
	Liquidity: t("Liquidity", "السيولة"),
	Profitability: t("Profitability", "الربحية"),
	Efficiency: t("Efficiency", "كفاءة النشاط"),
	Leverage: t("Leverage & Solvency", "الرفع المالي والملاءة"),
	"Cash Flow": t("Cash Flow", "التدفقات النقدية"),
	Growth: t("Growth", "النمو"),
	DuPont: t("DuPont Analysis", "تحليل DuPont"),
	Other: t("Other", "أخرى"),
};

// chart bars use short labels: frappe charts truncates long x-axis labels
const CHARTS = [
	{
		key: "margins", title: t("Profit Margins (%)", "هوامش الربحية (%)"), percent: true,
		codes: { gross_margin: t("Gross", "مجمل"), operating_margin: t("Operating", "تشغيلي"), ebitda_margin: "EBITDA", net_margin: t("Net", "صافي") },
	},
	{
		key: "liquidity", title: t("Liquidity", "السيولة"),
		codes: { current_ratio: t("Current", "التداول"), quick_ratio: t("Quick", "السريعة"), cash_ratio: t("Cash", "النقدية") },
	},
	{
		key: "cycle", title: t("Operating Cycle (days)", "دورة التشغيل (أيام)"),
		codes: { dso: "DSO", dio: "DIO", dpo: "DPO", ccc: "CCC" },
	},
	{
		key: "leverage", title: t("Leverage", "الرفع المالي"),
		codes: { debt_to_equity: t("Debt/Equity", "الدين/الملكية"), liabilities_to_equity: t("Liab./Equity", "الالتزامات/الملكية"), debt_ratio: t("Debt Ratio", "نسبة الدين"), net_debt_to_ebitda: t("Net Debt/EBITDA", "صافي الدين/EBITDA") },
	},
];

const TOTALS = [
	["total_assets", t("Total Assets", "إجمالي الأصول")],
	["total_liabilities", t("Total Liabilities", "إجمالي الالتزامات")],
	["total_equity", t("Total Equity", "إجمالي حقوق الملكية")],
	["gross_profit", t("Gross Profit", "مجمل الربح")],
	["ebit", "EBIT"],
	["ebitda", "EBITDA"],
	["net_income", t("Net Income", "صافي الربح")],
	["operating_cash_flow", t("Operating Cash Flow", "التدفق النقدي التشغيلي")],
	["capex", t("Capital Expenditure", "النفقات الرأسمالية")],
	["principal_repayments", t("Principal Repayments", "سداد أصل القروض")],
	["free_cash_flow", t("Free Cash Flow", "التدفق النقدي الحر")],
	["balance_check", t("Balance Check (should be 0)", "فحص التوازن (يجب = صفر)")],
];

class FinancialKPIs {
	constructor(page, wrapper) {
		this.page = page;
		this.wrapper = wrapper;
		this.data = null;
		this.charts = [];
		this.setup_filters();
		this.$body = $(`<div class="fkpi"></div>`).appendTo(page.main);
		this.set_period("ytd");
	}

	on_show() {
		// reload, the settings may have changed since the page was last shown
		if (this.data) this.load();
	}

	// ------------------------------------------------------------------ filters
	setup_filters() {
		const page = this.page;
		this.fields = {
			company: page.add_field({
				fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", reqd: 1,
				default: frappe.defaults.get_user_default("Company"),
				change: () => this.load(),
			}),
			period: page.add_field({
				fieldname: "period", label: t("Period", "الفترة"), fieldtype: "Select",
				options: [
					{ value: "month", label: t("This Month", "الشهر الحالي") },
					{ value: "last_month", label: t("Last Month", "الشهر السابق") },
					{ value: "quarter", label: t("This Quarter", "الربع الحالي") },
					{ value: "ytd", label: t("Year to Date", "من بداية السنة") },
					{ value: "fy", label: t("This Fiscal Year", "السنة المالية الحالية") },
					{ value: "last_fy", label: t("Last Fiscal Year", "السنة المالية السابقة") },
					{ value: "custom", label: t("Custom", "مخصص") },
				],
				default: "ytd",
				change: () => {
					const p = this.fields.period.get_value();
					if (p !== "custom") this.set_period(p);
				},
			}),
			from_date: page.add_field({
				fieldname: "from_date", label: __("From Date"), fieldtype: "Date", reqd: 1,
				change: () => this.on_date_change(),
			}),
			to_date: page.add_field({
				fieldname: "to_date", label: __("To Date"), fieldtype: "Date", reqd: 1,
				change: () => this.on_date_change(),
			}),
			compare: page.add_field({
				fieldname: "compare", label: t("Compare With", "مقارنة مع"), fieldtype: "Select",
				options: [
					{ value: "last_year", label: t("Same Period Last Year", "نفس الفترة من العام السابق") },
					{ value: "previous_period", label: t("Previous Period", "الفترة السابقة") },
				],
				default: "last_year",
				change: () => this.load(),
			}),
		};
		page.set_primary_action(t("Refresh", "تحديث"), () => this.load(), "refresh");
		page.add_inner_button(t("Settings", "الإعدادات"), () => this.open_settings());
	}

	on_date_change() {
		if (this._setting_period) return;
		this.fields.period.set_value("custom");
		this.load();
	}

	set_period(preset) {
		const today = frappe.datetime.get_today();
		const d = frappe.datetime.str_to_obj(today);
		const ymd = (x) => frappe.datetime.obj_to_str(x);
		const fy = (date) => {
			try {
				return erpnext.utils.get_fiscal_year(date, true, false) || [];
			} catch (e) {
				return [];
			}
		};
		let from, to;
		if (preset === "month") {
			from = ymd(new Date(d.getFullYear(), d.getMonth(), 1));
			to = today;
		} else if (preset === "last_month") {
			from = ymd(new Date(d.getFullYear(), d.getMonth() - 1, 1));
			to = ymd(new Date(d.getFullYear(), d.getMonth(), 0));
		} else if (preset === "quarter") {
			from = ymd(new Date(d.getFullYear(), Math.floor(d.getMonth() / 3) * 3, 1));
			to = today;
		} else if (preset === "fy" || preset === "last_fy") {
			let y = fy(today);
			if (preset === "last_fy" && y[1]) y = fy(frappe.datetime.add_days(y[1], -1));
			from = y[1] || `${d.getFullYear() - (preset === "last_fy" ? 1 : 0)}-01-01`;
			to = y[2] || `${d.getFullYear() - (preset === "last_fy" ? 1 : 0)}-12-31`;
		} else {
			from = fy(today)[1] || `${d.getFullYear()}-01-01`;
			to = today;
		}
		this._setting_period = true;
		Promise.all([this.fields.from_date.set_value(from), this.fields.to_date.set_value(to)]).then(() => {
			this._setting_period = false;
			this.load();
		});
	}

	open_settings() {
		const company = this.fields.company.get_value();
		if (!company) return;
		frappe.db.exists("Financial KPI Settings", company).then((exists) => {
			if (exists) frappe.set_route("Form", "Financial KPI Settings", company);
			else frappe.new_doc("Financial KPI Settings", { company });
		});
	}

	// --------------------------------------------------------------------- data
	load() {
		const company = this.fields.company.get_value();
		const from_date = this.fields.from_date.get_value();
		const to_date = this.fields.to_date.get_value();
		if (!company || !from_date || !to_date) return;
		if (from_date > to_date) {
			frappe.show_alert({ message: __("From Date must be before To Date"), indicator: "orange" });
			return;
		}
		const args = { company, from_date, to_date, compare: this.fields.compare.get_value() || "last_year" };
		const key = JSON.stringify(args);
		this._last_key = key;
		this.$body.html(`<div class="fkpi-loading text-muted">${t("Loading...", "جاري التحميل...")}</div>`);
		frappe
			.call({ method: FKPI_API, args })
			.then((r) => {
				if (key !== this._last_key) return; // a newer request superseded this one
				this.data = r.message;
				this.render();
			})
			.catch(() => this.$body.html(`<div class="fkpi-loading text-danger">${t("Could not load the dashboard.", "تعذّر تحميل اللوحة.")}</div>`));
	}

	// ------------------------------------------------------------------ helpers
	fmt(v, fmt) {
		if (v === null || v === undefined) return "—";
		if (fmt === "percent") return `${format_number(v * 100, null, 1)}%`;
		if (fmt === "days") return `${format_number(v, null, 0)} ${t("days", "يوم")}`;
		if (fmt === "amount") return format_currency(v, this.data.currency, 0);
		return format_number(v, null, 2);
	}

	fmt_change(v, fmt) {
		if (v === null || v === undefined) return "—";
		const sign = v > 0 ? "+" : v < 0 ? "−" : "";
		const a = Math.abs(v);
		if (fmt === "percent") return `${sign}${format_number(a * 100, null, 1)} ${t("pp", "نقطة")}`;
		if (fmt === "days") return `${sign}${format_number(a, null, 0)}`;
		if (fmt === "amount") return `${sign}${format_currency(a, this.data.currency, 0)}`;
		return `${sign}${format_number(a, null, 2)}`;
	}

	status_pill(status) {
		if (status === "good") return `<span class="indicator-pill green">✔ ${t("Good", "جيد")}</span>`;
		if (status === "warning") return `<span class="indicator-pill orange">⚠ ${t("Warning", "تنبيه")}</span>`;
		return "";
	}

	label(r) {
		return AR ? r.label_ar : __(r.label);
	}

	period_label(p) {
		return `${frappe.datetime.str_to_user(p[0])} – ${frappe.datetime.str_to_user(p[1])}`;
	}

	// ------------------------------------------------------------------- render
	render() {
		const d = this.data;
		this.ratios = {};
		d.ratios.forEach((r) => (this.ratios[r.code] = r));
		this.charts = [];
		const { cards, sections } = d.layout;
		const charts = CHARTS.map((c, i) => (sections[c.key] ? `<div class="fkpi-card"><div class="fkpi-card-title">${esc(c.title)}</div><div class="fkpi-chart" data-chart="${i}"></div></div>` : "")).join("");
		this.$body.html(`
			${this.render_header()}
			${this.render_warnings()}
			${cards.length ? `<div class="fkpi-tiles">${cards.map((c) => this.render_tile(this.ratios[c])).join("")}</div>` : ""}
			${charts ? `<div class="fkpi-charts">${charts}</div>` : ""}
			${d.ratios.some((r) => r.show) ? `<div class="fkpi-card">${this.render_table()}</div>` : ""}
			${sections.inputs ? `<div class="fkpi-card">${this.render_inputs()}</div>` : ""}`);
		this.bind();
		// charts need the container laid out to measure their width
		setTimeout(() => this.render_charts(), 0);
	}

	render_header() {
		const d = this.data;
		const prev = d.has_previous
			? this.period_label(d.periods.previous)
			: `${this.period_label(d.periods.previous)} (${t("no data", "لا توجد بيانات")})`;
		return `<div class="fkpi-header">
			<div><b>${esc(d.company)}</b> · ${this.period_label(d.periods.current)}
				<span class="text-muted">${t("vs", "مقابل")} ${prev}</span></div>
		</div>`;
	}

	render_warnings() {
		const w = this.data.warnings || [];
		const setup = !this.data.settings_exists
			? `<div class="alert alert-info">${t(
					"No Financial KPI Settings for this company yet: lines use defaults and current assets/liabilities are empty. Use Settings to map the accounts.",
					"لا توجد إعدادات مؤشرات مالية لهذه الشركة بعد: البنود تستخدم القيم الافتراضية والأصول والالتزامات المتداولة فارغة. استخدم الإعدادات لربط الحسابات."
			  )}</div>`
			: "";
		return setup + w.map((x) => `<div class="alert alert-warning">${esc(x)}</div>`).join("");
	}

	render_tile(r) {
		if (!r) return "";
		const prev = this.data.has_previous ? this.fmt(r.previous, r.fmt) : "—";
		return `<div class="fkpi-tile ${r.status || ""}" data-goto="${r.code}" title="${esc(r.formula_ar)}">
			<div class="fkpi-tile-label">${esc(this.label(r))}</div>
			<div class="fkpi-tile-value">${this.fmt(r.current, r.fmt)}</div>
			<div class="fkpi-tile-prev">${t("vs", "مقابل")} ${prev}</div>
			<div class="fkpi-tile-status">${this.status_pill(r.status)}</div>
		</div>`;
	}

	render_table() {
		const groups = {};
		this.data.ratios.filter((r) => r.show).forEach((r) => (groups[r.group] = groups[r.group] || []).push(r));
		const head = `<tr>
			<th>${t("Ratio", "النسبة")}</th>
			<th class="text-right">${t("Current", "الحالي")}</th>
			<th class="text-right">${t("Previous", "السابق")}</th>
			<th class="text-right">${t("Change", "التغير")}</th>
			<th class="text-right">${t("Target", "المستهدف")}</th>
			<th>${t("Status", "الحالة")}</th></tr>`;
		const body = Object.entries(groups)
			.map(([g, rows]) => `<tr class="fkpi-group"><td colspan="6">${esc(GROUPS[g] || g)}</td></tr>` + rows.map((r) => this.render_row(r)).join(""))
			.join("");
		return `<div class="fkpi-card-title">${t("All Ratios", "كل النسب")}</div>
			<div class="fkpi-table-wrap"><table class="table table-sm fkpi-table"><thead>${head}</thead><tbody>${body}</tbody></table></div>
			<div class="text-muted small">${t(
				"Click a ratio to see how it is calculated. Ratios marked ↻ are annualized for this partial-year period.",
				"اضغط على أي نسبة لعرض طريقة حسابها. النسب المعلّمة بـ ↻ محسوبة على أساس سنوي لأن الفترة أقل من سنة."
			)}</div>`;
	}

	render_row(r) {
		const target = r.direction && r.target !== null ? `${r.direction === ">=" ? "≥" : "≤"} ${this.fmt(r.target, r.fmt)}` : "—";
		return `<tr class="fkpi-row" data-code="${r.code}">
				<td>${esc(this.label(r))}${r.annualized ? ` <span class="text-muted" title="${t("Annualized", "محسوبة سنويًا")}">↻</span>` : ""}
					<div class="text-muted small">${esc(r.custom && r.label === r.label_ar ? "" : AR ? __(r.label) : r.label_ar)}</div></td>
				<td class="text-right"><b>${this.fmt(r.current, r.fmt)}</b></td>
				<td class="text-right">${this.fmt(r.previous, r.fmt)}</td>
				<td class="text-right">${this.fmt_change(r.change, r.fmt)}</td>
				<td class="text-right">${target}</td>
				<td>${this.status_pill(r.status)}</td>
			</tr>
			<tr class="fkpi-detail hidden" data-detail="${r.code}"><td colspan="6">
				<div><b>${t("Formula", "طريقة الحساب")}:</b> ${r.custom ? `<code dir="ltr">${esc(r.formula_ar)}</code>` : esc(r.formula_ar)}</div>
				<div class="text-muted">${esc(r.explain_ar)}</div>
			</td></tr>`;
	}

	render_inputs() {
		const d = this.data;
		const cur = d.totals.current, prev = d.totals.previous;
		const amt = (v) => (v === null || v === undefined ? "—" : format_currency(v, d.currency, 0));
		const badge = {
			mapped: `<span class="indicator-pill green">${t("Mapped", "مربوط")}</span>`,
			default: `<span class="indicator-pill blue">${t("Default", "افتراضي")}</span>`,
			unmapped: `<span class="indicator-pill orange">${t("Unmapped", "غير مربوط")}</span>`,
		};
		const lines = d.lines
			.map(
				(l) => `<tr>
				<td>${esc(AR ? l.label_ar : l.label)}</td>
				<td>${badge[l.source] || ""}</td>
				<td class="text-right">${amt(l.current)}</td>
				<td class="text-right">${amt(l.previous)}</td>
				<td>${l.accounts.length ? `<a class="fkpi-gl" data-line="${l.code}">${t("General Ledger", "دفتر الأستاذ")}</a>` : ""}</td>
			</tr>`
			)
			.join("");
		const totals = TOTALS.map(
			([k, label]) => `<tr><td>${esc(label)}</td><td></td>
				<td class="text-right">${amt(cur[k])}</td><td class="text-right">${amt(prev ? prev[k] : null)}</td><td></td></tr>`
		).join("");
		return `<details>
			<summary class="fkpi-card-title">${t("Inputs (from the ledger)", "المدخلات (من دفتر الأستاذ)")}</summary>
			<div class="fkpi-table-wrap"><table class="table table-sm fkpi-table">
				<thead><tr><th>${t("Line", "البند")}</th><th>${t("Source", "المصدر")}</th>
					<th class="text-right">${t("Current", "الحالي")}</th><th class="text-right">${t("Previous", "السابق")}</th><th></th></tr></thead>
				<tbody>${lines}<tr class="fkpi-group"><td colspan="5">${t("Totals and derived figures", "الإجماليات والبنود المحسوبة")}</td></tr>${totals}</tbody>
			</table></div>
		</details>`;
	}

	render_charts() {
		const d = this.data;
		CHARTS.forEach((c, i) => {
			const rows = Object.keys(c.codes).map((code) => this.ratios[code]).filter((r) => r && (r.current !== null || r.previous !== null));
			const el = this.$body.find(`[data-chart="${i}"]`)[0];
			if (!el) return;
			if (!rows.length) {
				$(el).html(`<div class="text-muted fkpi-empty">${t("No data", "لا توجد بيانات")}</div>`);
				return;
			}
			const scale = c.percent ? 100 : 1;
			const val = (v) => (v === null || v === undefined ? 0 : flt(v * scale, 2));
			const datasets = [{ name: this.period_label(d.periods.current), values: rows.map((r) => val(r.current)) }];
			if (d.has_previous) datasets.push({ name: this.period_label(d.periods.previous), values: rows.map((r) => val(r.previous)) });
			this.charts.push(
				new frappe.Chart(el, {
					type: "bar",
					height: 220,
					data: { labels: rows.map((r) => c.codes[r.code]), datasets },
					colors: ["#0E5E6F", "#A0AEC0"],
					barOptions: { spaceRatio: 0.4 },
					axisOptions: { xIsSeries: 0, shortenYAxisNumbers: 1 },
					tooltipOptions: { formatTooltipY: (v) => (c.percent ? `${format_number(v, null, 1)}%` : format_number(v, null, 2)) },
				})
			);
		});
	}

	bind() {
		this.$body.find(".fkpi-tile").on("click", (e) => {
			const code = $(e.currentTarget).data("goto");
			const $row = this.$body.find(`.fkpi-row[data-code="${code}"]`);
			if (!$row.length) return;
			this.$body.find(`[data-detail="${code}"]`).removeClass("hidden");
			$row[0].scrollIntoView({ behavior: "smooth", block: "center" });
			$row.addClass("fkpi-flash");
			setTimeout(() => $row.removeClass("fkpi-flash"), 1500);
		});
		this.$body.find(".fkpi-row").on("click", (e) => {
			const code = $(e.currentTarget).data("code");
			this.$body.find(`[data-detail="${code}"]`).toggleClass("hidden");
		});
		this.$body.find(".fkpi-gl").on("click", (e) => {
			const line = this.data.lines.find((l) => l.code === $(e.currentTarget).data("line"));
			if (!line) return;
			const [from_date, to_date] = this.data.periods.current;
			// Frappe's own new-tab hand-over (localStorage), plus the company in the URL: it tells
			// gl_ledger_custom.js not to ask for the company, and survives a reload of the tab.
			const filters = { company: this.data.company, from_date, to_date, account: line.accounts };
			localStorage.setItem("route_options", JSON.stringify(filters));
			window.open(
				`/desk/query-report/General%20Ledger?company=${encodeURIComponent(filters.company)}`,
				"_blank"
			);
		});
	}
}
