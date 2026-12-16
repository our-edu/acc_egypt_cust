// Copyright (c) 2026, OurEdu and contributors
// For license information, please see license.txt
//
// Financial KPIs: the CFO workbook dashboard ("لوحة المدير") on live ledger data.
// Data comes from <app>.financial_kpi.api.get_ratios.
//
// Customize mode: this.draft holds the unsaved layout while the user edits it on the
// dashboard; it is null otherwise. Everything is rendered through view(), which is the
// draft when there is one and the saved layout when there is not.

const FKPI_API = "acc_egypt_cust.financial_kpi.api";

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

const TREND_TITLE = t("Revenue and Net Income by Month", "الإيرادات وصافي الربح شهرياً");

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

const TARGET_DIRECTIONS = [
	{ value: ">=", label: t("At least", "على الأقل") },
	{ value: "<=", label: t("At most", "على الأكثر") },
	{ value: "none", label: t("No target", "بدون مستهدف") },
];

{% include "acc_egypt_cust/acc_egypt_cust/page/financial_kpis/equation_editor.js" %}
{% include "acc_egypt_cust/acc_egypt_cust/page/financial_kpis/input_builder.js" %}
{% include "acc_egypt_cust/acc_egypt_cust/page/financial_kpis/figure_builder.js" %}

class FinancialKPIs {
	constructor(page, wrapper) {
		this.page = page;
		this.wrapper = wrapper;
		this.data = null;
		this.draft = null;
		this.charts = [];
		this.setup_filters();
		this.$body = $(`<div class="fkpi"></div>`).appendTo(page.main);
		this.bind();
		this.bind_customize();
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
		this.set_actions();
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
		if (this.draft) args.draft = JSON.stringify(this.draft);
		const key = JSON.stringify(args);
		this._last_key = key;
		this.trend = null;
		this.$body.html(`<div class="fkpi-loading text-muted">${t("Loading...", "جاري التحميل...")}</div>`);
		return frappe
			.call({ method: `${FKPI_API}.get_ratios`, args })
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
		this.charts = [];
		const view = (this.view = this.get_view());
		this.ratios = view.ratios;
		const editing = !!this.draft;
		const part = (name, html) => (html ? `<div data-part="${name}">${html}</div>` : "");
		const section = (key, title, html, cls = "") => {
			if (!editing && !view.sections[key]) return "";
			const header = editing ? `<div class="fkpi-section-head"><b>${esc(title)}</b>${this.render_switch("section", key, view.sections[key], title)}</div>` : "";
			return `<div class="fkpi-card ${cls} ${view.sections[key] ? "" : "fkpi-off"}" data-section="${key}">${header}<div class="fkpi-section-body">${html}</div></div>`;
		};
		const charts = CHARTS.map((c, i) =>
			section(c.key, c.title, `${editing ? "" : `<div class="fkpi-card-title">${esc(c.title)}</div>`}<div class="fkpi-chart" data-chart="${i}"></div>`)
		).join("");
		this.$body.toggleClass("fkpi-editing", editing);
		this.$body.html(`
			${this.render_header()}
			${this.render_warnings()}
			${editing ? this.render_customize_hint() : ""}
			${part("cards", this.render_cards())}
			${section("trend", TREND_TITLE, `${editing ? "" : `<div class="fkpi-card-title">${esc(TREND_TITLE)}</div>`}<div class="fkpi-trend"></div>`)}
			${charts ? `<div class="fkpi-charts">${charts}</div>` : ""}
			${part("table", this.render_table())}
			${section("inputs", t("Inputs", "المدخلات"), this.render_inputs())}`);
		this.make_sortable();
		// charts need the container laid out to measure their width
		setTimeout(() => {
			this.render_charts();
			this.render_trend();
		}, 0);
	}

	// What to show: the draft while customizing, the saved layout otherwise
	get_view() {
		const { ratios, layout } = this.data;
		const draft = this.draft;
		const view = { cards: (draft || layout).cards, sections: (draft || layout).sections, ratios: {} };
		ratios.forEach((r) => {
			view.ratios[r.code] = r;
			if (!draft) return;
			const row = { ...r, show: draft.table[r.code] ?? r.show, ...draft.targets[r.code] };
			row.status = this.get_status(row);
			view.ratios[r.code] = row;
		});
		return view;
	}

	// same rule as ratios.status() on the server, for targets that are not saved yet
	get_status({ current, target, direction }) {
		if (current === null || target === null || !direction) return null;
		return (direction === ">=" ? current >= target : current <= target) ? "good" : "warning";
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

	render_cards() {
		const tiles = this.view.cards.map((code) => this.render_tile(this.ratios[code])).join("");
		const add = this.draft
			? `<button type="button" class="fkpi-add" data-customize="add">+ ${t("Add card", "إضافة بطاقة")}</button>`
			: "";
		return tiles || add ? `<div class="fkpi-tiles">${tiles}${add}</div>` : "";
	}

	render_tile(r, editable = !!this.draft) {
		if (!r) return "";
		const name = esc(this.label(r));
		const tools = editable
			? `<div class="fkpi-tools">
				${this.render_edit(r, name)}
				${this.render_tool("remove", r.code, "✕", `${t("Remove card", "إزالة البطاقة")}: ${name}`)}
			</div>`
			: "";
		const prev = this.data.has_previous ? this.fmt(r.previous, r.fmt) : "—";
		return `<div class="fkpi-tile ${r.status || ""}" data-goto="${r.code}" title="${esc(r.formula_ar)}" ${editable ? `tabindex="0"` : ""}>
			${tools}
			<div class="fkpi-tile-label">${name}</div>
			<div class="fkpi-tile-value">${this.fmt(r.current, r.fmt)}</div>
			<div class="fkpi-tile-prev">${t("vs", "مقابل")} ${prev}</div>
			<div class="fkpi-tile-status">${this.status_pill(r.status)}</div>
		</div>`;
	}

	render_table() {
		const groups = {};
		const rows = Object.values(this.ratios).filter((r) => r.show || this.draft);
		if (!rows.length) return "";
		rows.forEach((r) => (groups[r.group] = groups[r.group] || []).push(r));
		const head = `<tr>
			<th>${t("Ratio", "النسبة")}</th>
			<th class="text-right">${t("Current", "الحالي")}</th>
			<th class="text-right">${t("Previous", "السابق")}</th>
			<th class="text-right">${t("Change", "التغير")}</th>
			<th class="text-right">${t("Target", "المستهدف")}</th>
			<th>${t("Status", "الحالة")}</th>
			${this.draft ? `<th>${t("In table", "في الجدول")}</th>` : ""}</tr>`;
		const cols = this.draft ? 7 : 6;
		const body = Object.entries(groups)
			.map(([g, rows]) => `<tr class="fkpi-group"><td colspan="${cols}">${esc(GROUPS[g] || g)}</td></tr>` + rows.map((r) => this.render_row(r)).join(""))
			.join("");
		return `<div class="fkpi-card"><div class="fkpi-card-title">${t("All Ratios", "كل النسب")}</div>
			<div class="fkpi-table-wrap"><table class="table table-sm fkpi-table"><thead>${head}</thead><tbody>${body}</tbody></table></div>
			<div class="text-muted small">${t(
				"Click a ratio to see how it is calculated. Ratios marked ↻ are annualized for this partial-year period.",
				"اضغط على أي نسبة لعرض طريقة حسابها. النسب المعلّمة بـ ↻ محسوبة على أساس سنوي لأن الفترة أقل من سنة."
			)}</div></div>`;
	}

	render_row(r) {
		const target = r.direction && r.target !== null ? `${r.direction === ">=" ? "≥" : "≤"} ${this.fmt(r.target, r.fmt)}` : "—";
		const name = esc(this.label(r));
		const edit = this.draft ? ` ${this.render_edit(r, name)}` : "";
		return `<tr class="fkpi-row ${r.show ? "" : "fkpi-off"}" data-code="${r.code}">
				<td>${esc(this.label(r))}${r.annualized ? ` <span class="text-muted" title="${t("Annualized", "محسوبة سنويًا")}">↻</span>` : ""}
					<div class="text-muted small">${esc(r.custom && r.label === r.label_ar ? "" : AR ? __(r.label) : r.label_ar)}</div></td>
				<td class="text-right"><b>${this.fmt(r.current, r.fmt)}</b></td>
				<td class="text-right">${this.fmt(r.previous, r.fmt)}</td>
				<td class="text-right">${this.fmt_change(r.change, r.fmt)}</td>
				<td class="text-right">${target}${edit}</td>
				<td>${this.status_pill(r.status)}</td>
				${this.draft ? `<td>${this.render_switch("table", r.code, r.show, name)}</td>` : ""}
			</tr>
			<tr class="fkpi-detail hidden" data-detail="${r.code}"><td colspan="${this.draft ? 7 : 6}">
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
			custom: `<span class="indicator-pill purple">${t("Custom", "مخصص")}</span>`,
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

	// Loaded apart from the ratios so they do not wait for it, and only when the chart is shown.
	// this.trend keeps the request until the next load(), as customizing redraws the dashboard.
	render_trend() {
		const el = this.$body.find(".fkpi-trend")[0];
		if (!el) return;
		const message = (text, cls = "text-muted") => $(el).html(`<div class="${cls} fkpi-empty">${text}</div>`);
		message(t("Loading...", "جاري التحميل..."));
		this.trend ||= frappe.call({
			method: `${FKPI_API}.get_trend`,
			args: { company: this.data.company, to_date: this.data.periods.current[1] },
		});
		const request = this.trend;
		// the dashboard was reloaded or redrawn in the meantime
		const outdated = () => request !== this.trend || !el.isConnected;
		request.then(
			(r) => {
				if (outdated()) return;
				if (r.message.has_data) this.draw_trend(el, r.message);
				else message(t("No data", "لا توجد بيانات"));
			},
			() => outdated() || message(t("Could not load the chart.", "تعذّر تحميل الرسم البياني."), "text-danger")
		);
	}

	draw_trend(el, { from_date, to_date, months }) {
		// without the year, which is in the dates above the chart: long labels are cut off
		const month = new Intl.DateTimeFormat(AR ? "ar" : "en", { month: "short" });
		const name = (m) => month.format(new Date(`${m}-01T00:00:00`));
		$(el).html(`<div class="text-muted small">${this.period_label([from_date, to_date])}</div><div></div>`);
		this.charts.push(
			new frappe.Chart(el.lastElementChild, {
				type: "axis-mixed",
				height: 260,
				data: {
					labels: months.map((m) => name(m.month)),
					datasets: [
						{ name: t("Revenue", "الإيرادات"), chartType: "bar", values: months.map((m) => flt(m.revenue, 2)) },
						{ name: t("Net Income", "صافي الربح"), chartType: "line", values: months.map((m) => flt(m.net_income, 2)) },
					],
				},
				colors: ["#0E5E6F", "#E08E2B"],
				barOptions: { spaceRatio: 0.5 },
				axisOptions: { xIsSeries: 0, shortenYAxisNumbers: 1, seriesLabelSpaceRatio: 1.4 },
				tooltipOptions: { formatTooltipY: (v) => format_currency(v, this.data.currency, 0) },
			})
		);
	}

	// Delegated, so it is bound once and survives every render
	bind() {
		this.$body.on("click", ".fkpi-tile", (e) => {
			if (this.draft) return;
			const code = $(e.currentTarget).data("goto");
			const $row = this.$body.find(`.fkpi-row[data-code="${code}"]`);
			if (!$row.length) return;
			this.$body.find(`[data-detail="${code}"]`).removeClass("hidden");
			$row[0].scrollIntoView({ behavior: "smooth", block: "center" });
			$row.addClass("fkpi-flash");
			setTimeout(() => $row.removeClass("fkpi-flash"), 1500);
		});
		this.$body.on("click", ".fkpi-row", (e) => {
			if ($(e.target).closest("button, label").length) return;
			const code = $(e.currentTarget).data("code");
			this.$body.find(`[data-detail="${code}"]`).toggleClass("hidden");
		});
		this.$body.on("click", ".fkpi-gl", (e) => {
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
	// --------------------------------------------------------------- customize
	set_actions() {
		const page = this.page;
		page.clear_inner_toolbar();
		page.clear_secondary_action();
		if (this.draft) {
			page.set_primary_action(t("Save", "حفظ"), () => this.save_customize());
			page.set_secondary_action(t("Cancel", "إلغاء"), () => this.cancel_customize());
			page.add_inner_button(t("Reset Layout", "استعادة الشكل الافتراضي"), () => this.reset_customize());
			return;
		}
		page.set_primary_action(t("Refresh", "تحديث"), () => this.load(), "refresh");
		if (frappe.model.can_write("Financial KPI Settings")) {
			page.add_inner_button(t("Customize", "تخصيص"), () => this.start_customize());
		}
		page.add_inner_button(t("Settings", "الإعدادات"), () => this.open_settings());
	}

	start_customize() {
		const d = this.data;
		// nothing loaded yet, or the company was just changed and its data is still loading
		if (!d || d.company !== this.fields.company.get_value()) return;
		this.draft = {
			cards: [...d.layout.cards],
			sections: { ...d.layout.sections },
			table: Object.fromEntries(d.ratios.map((r) => [r.code, !!r.show])),
			targets: {},
			figures: {}, // new and changed custom figures
			deleted: [],
			inputs: {}, // new and changed custom inputs
			deleted_inputs: [],
		};
		this.draft_start = JSON.stringify(this.draft);
		// kept apart from this.data, which is replaced when the period changes while customizing
		this.draft_modified = d.settings_modified;
		this.toggle_customize();
		this.render();
	}

	toggle_customize() {
		// the draft belongs to one company
		this.fields.company.$input.prop("disabled", !!this.draft);
		this.set_actions();
	}

	end_customize() {
		this.draft = null;
		this.toggle_customize();
		this.load();
	}

	cancel_customize() {
		if (JSON.stringify(this.draft) === this.draft_start) return this.end_customize();
		frappe.confirm(t("Discard your changes to the dashboard?", "هل تريد تجاهل التعديلات على اللوحة؟"), () => this.end_customize());
	}

	reset_customize() {
		const d = this.draft;
		d.cards = [...this.data.layout.default_cards];
		Object.keys(d.sections).forEach((key) => (d.sections[key] = true));
		Object.keys(d.table).forEach((code) => (d.table[code] = true));
		this.render();
	}

	save_customize() {
		frappe
			.call({
				method: `${FKPI_API}.save_layout`,
				args: { company: this.data.company, layout: JSON.stringify(this.draft), modified: this.draft_modified },
				freeze: true,
			})
			.then(() => {
				frappe.show_alert({ message: t("Dashboard saved", "تم حفظ اللوحة"), indicator: "green" });
				this.end_customize();
			});
	}

	render_customize_hint() {
		return `<div class="alert alert-info">${t(
			"Drag cards to reorder them. Changes apply to everyone in this company after you save.",
			"اسحب البطاقات لإعادة ترتيبها. تُطبَّق التعديلات على كل مستخدمي الشركة بعد الحفظ."
		)}</div>`;
	}

	// a custom figure opens in the builder, a built-in ratio only has a target to edit
	render_edit(r, name) {
		return r.custom
			? this.render_tool("figure", r.code, "✎", `${t("Edit figure", "تعديل المؤشر")}: ${name}`)
			: this.render_tool("target", r.code, "✎", `${t("Edit target", "تعديل المستهدف")}: ${name}`);
	}

	// title is already escaped
	render_tool(action, code, icon, title) {
		return `<button type="button" class="btn btn-xs btn-default" data-customize="${action}" data-code="${code}" title="${title}" aria-label="${title}">${icon}</button>`;
	}

	render_switch(kind, key, on, title) {
		return `<label class="fkpi-switch"><input type="checkbox" data-switch="${kind}" data-key="${key}" aria-label="${t("Show", "إظهار")}: ${title}" ${on ? "checked" : ""}> ${t("Show", "إظهار")}</label>`;
	}

	// Redraw the cards and the table only: the charts do not depend on the draft
	refresh_parts() {
		this.view = this.get_view();
		this.ratios = this.view.ratios;
		this.$body.find('[data-part="cards"]').html(this.render_cards());
		this.$body.find('[data-part="table"]').html(this.render_table());
		this.make_sortable();
	}

	make_sortable() {
		const el = this.$body.find(".fkpi-tiles")[0];
		if (!this.draft || !el) return;
		Sortable.create(el, {
			draggable: ".fkpi-tile",
			filter: "button",
			preventOnFilter: false,
			animation: 150,
			delay: 150, // on touch screens, so the page can still be scrolled
			delayOnTouchOnly: true,
			onEnd: () => {
				this.draft.cards = $(el).find(".fkpi-tile").map((_i, tile) => tile.dataset.goto).get();
			},
		});
	}

	bind_customize() {
		this.$body.on("click", "[data-customize]", (e) => {
			const { customize, code } = e.currentTarget.dataset;
			if (customize === "add") this.show_add_card();
			if (customize === "target") this.show_target(code);
			if (customize === "figure") new FigureBuilder(this, this.ratios[code]);
			if (customize === "remove") {
				this.draft.cards = this.draft.cards.filter((c) => c !== code);
				this.refresh_parts();
			}
		});
		this.$body.on("change", "[data-switch]", (e) => {
			const { switch: kind, key } = e.currentTarget.dataset;
			const on = e.currentTarget.checked;
			if (kind === "section") this.draft.sections[key] = on;
			else this.draft.table[key] = on;
			$(e.currentTarget).closest("[data-section], .fkpi-row").toggleClass("fkpi-off", !on);
		});
		// arrow keys move the focused card, for people who cannot drag
		this.$body.on("keydown", ".fkpi-tile", (e) => {
			if (!this.draft || e.target !== e.currentTarget || !["ArrowLeft", "ArrowRight"].includes(e.key)) return;
			e.preventDefault();
			const rtl = getComputedStyle(e.currentTarget).direction === "rtl";
			const { cards } = this.draft;
			const code = e.currentTarget.dataset.goto;
			const from = cards.indexOf(code);
			const to = from + ((e.key === "ArrowRight") !== rtl ? 1 : -1);
			if (to < 0 || to >= cards.length) return;
			cards.splice(to, 0, cards.splice(from, 1)[0]);
			this.refresh_parts();
			this.$body.find(`.fkpi-tile[data-goto="${code}"]`).trigger("focus");
		});
	}

	show_add_card() {
		const d = new frappe.ui.Dialog({
			title: t("Add Cards", "إضافة بطاقات"),
			fields: [
				{ fieldname: "search", fieldtype: "Data", placeholder: t("Search", "بحث") },
				{ fieldname: "list", fieldtype: "HTML" },
			],
			primary_action_label: t("Done", "تم"),
			primary_action: () => d.hide(),
			secondary_action_label: t("Create New Figure", "إنشاء مؤشر جديد"),
			secondary_action: () => {
				d.hide();
				new FigureBuilder(this);
			},
		});
		const $list = d.fields_dict.list.$wrapper;
		const draw = () => {
			const text = (d.fields_dict.search.$input.val() || "").trim().toLowerCase();
			const rows = Object.values(this.ratios).filter(
				(r) => !this.draft.cards.includes(r.code) && `${r.label} ${__(r.label)} ${r.label_ar}`.toLowerCase().includes(text)
			);
			$list.html(
				rows.length
					? `<div class="fkpi-pick-list">${rows
							.map(
								(r) => `<button type="button" class="fkpi-pick" data-code="${r.code}">
									<span>${esc(this.label(r))} <span class="text-muted small">${esc(GROUPS[r.group] || r.group)}</span></span>
									<b>${this.fmt(r.current, r.fmt)}</b></button>`
							)
							.join("")}</div>`
					: `<div class="text-muted">${t("No figures to add.", "لا توجد مؤشرات للإضافة.")}</div>`
			);
		};
		d.fields_dict.search.$input.on("input", draw);
		$list.on("click", ".fkpi-pick", (e) => {
			this.draft.cards.push(e.currentTarget.dataset.code);
			this.refresh_parts();
			draw();
		});
		draw();
		d.show();
	}

	get_accounts() {
		const { company } = this.data;
		if (!this._accounts || this._accounts.company !== company) {
			this._accounts = { company, list: frappe.call(`${FKPI_API}.get_accounts`, { company }).then((r) => r.message) };
		}
		return this._accounts.list;
	}

	// An input can change any figure, so everything is calculated again with the draft
	apply_input(code, input) {
		this.draft.inputs[code] = input;
		this.draft.deleted_inputs = this.draft.deleted_inputs.filter((c) => c !== code);
		return this.load();
	}

	delete_input(code) {
		delete this.draft.inputs[code];
		this.draft.deleted_inputs.push(code);
		return this.load();
	}

	// The builder is done: keep the figure in the draft, and show it until the next load
	apply_figure(code, figure, row, target) {
		const { draft, data } = this;
		const index = data.ratios.findIndex((r) => r.code === code);
		draft.figures[code] = figure;
		draft.targets[code] = target;
		if (index >= 0) {
			data.ratios[index] = row;
		} else {
			data.ratios.push(row);
			draft.table[code] = true;
			draft.cards.push(code);
		}
		this.refresh_parts();
	}

	delete_figure(code) {
		const { draft, data } = this;
		if (!(code in draft.figures) || !code.startsWith("custom_new")) draft.deleted.push(code);
		delete draft.figures[code];
		delete draft.targets[code];
		delete draft.table[code];
		draft.cards = draft.cards.filter((c) => c !== code);
		data.ratios = data.ratios.filter((r) => r.code !== code);
		this.refresh_parts();
	}

	show_target(code) {
		const r = this.ratios[code];
		const scale = r.fmt === "percent" ? 100 : 1; // people type 30, not 0.3
		const unit = { percent: "%", days: t("days", "يوم"), amount: this.data.currency }[r.fmt];
		const d = new frappe.ui.Dialog({
			title: `${t("Target", "المستهدف")}: ${esc(this.label(r))}`,
			fields: [
				{
					fieldname: "direction", fieldtype: "Select", label: t("Good when it is", "جيد عندما يكون"), default: r.direction || "none",
					options: TARGET_DIRECTIONS,
				},
				{
					fieldname: "target", fieldtype: "Float", precision: 2, depends_on: "eval:doc.direction !== 'none'",
					label: unit ? `${t("Target", "المستهدف")} (${unit})` : t("Target", "المستهدف"),
					default: r.target === null ? 0 : flt(r.target * scale, 2),
					description: `${t("Current value", "القيمة الحالية")}: ${this.fmt(r.current, r.fmt)}`,
				},
			],
			primary_action_label: t("Apply", "تطبيق"),
			primary_action: ({ direction, target }) => {
				this.draft.targets[code] =
					direction === "none" ? { direction: "", target: null } : { direction, target: flt(flt(target) / scale, 4) };
				d.hide();
				this.refresh_parts();
			},
		});
		d.show();
	}
}
