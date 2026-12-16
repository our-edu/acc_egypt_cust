// Window for creating and editing a custom figure, included by financial_kpis.js.

const FKB_TEMPLATES = [
	{ label: t("Share of revenue", "نسبة من الإيرادات"), format: "Percent", equation: (x) => `${x} / revenue` },
	{ label: t("Growth", "معدل النمو"), format: "Percent", equation: (x) => `(${x} - prev_${x}) / abs(prev_${x})` },
	{ label: t("Average per day", "المتوسط اليومي"), format: "Amount", equation: (x) => `${x} / days` },
];

class FigureBuilder {
	// dashboard: FinancialKPIs, row: the custom figure to edit (none for a new one)
	constructor(dashboard, row = null) {
		this.dashboard = dashboard;
		this.row = row;
		this.code = row ? row.code : this.new_code();
		this.make();
	}

	new_code() {
		const taken = this.dashboard.data.ratios.map((r) => r.code);
		let i = 1;
		while (taken.includes(`custom_new${i}`)) i++;
		return `custom_new${i}`;
	}

	make() {
		const r = this.row || { fmt: "ratio", group: "Other", direction: "", target: null };
		const scale = r.fmt === "percent" ? 100 : 1;
		const update = () => this.ready && this.preview();
		const options = (pairs) => pairs.map(([value, label]) => ({ value, label }));
		this.dialog = new frappe.ui.Dialog({
			title: this.row ? t("Edit Figure", "تعديل المؤشر") : t("New Figure", "مؤشر جديد"),
			size: "extra-large",
			fields: [
				{ fieldname: "figure_name", fieldtype: "Data", label: t("Name", "الاسم"), reqd: 1, default: r.label, onchange: update },
				{ fieldtype: "Column Break" },
				{ fieldname: "format", fieldtype: "Select", label: t("Show as", "طريقة العرض"), default: r.fmt.charAt(0).toUpperCase() + r.fmt.slice(1), onchange: update,
					options: options([
						["Ratio", t("Number (2.50)", "رقم (2.50)")],
						["Percent", t("Percent (25%)", "نسبة مئوية (25%)")],
						["Days", t("Days (45 days)", "أيام (45 يوم)")],
						["Amount", t("Amount of money", "مبلغ مالي")],
					]) },
				{ fieldtype: "Section Break" },
				{ fieldname: "builder", fieldtype: "HTML" },
				{ fieldtype: "Section Break", label: t("Target and details", "المستهدف والتفاصيل") },
				{ fieldname: "direction", fieldtype: "Select", label: t("Good when it is", "جيد عندما يكون"), default: r.direction || "none", options: TARGET_DIRECTIONS, onchange: update },
				{ fieldname: "target", fieldtype: "Float", precision: 2, label: t("Target", "المستهدف"), depends_on: "eval:doc.direction !== 'none'",
					default: r.target === null ? 0 : flt(r.target * scale, 2), description: t("For percentages type 30 for 30%.", "للنسب المئوية اكتب 30 لتعني 30%."), onchange: update },
				{ fieldtype: "Column Break" },
				{ fieldname: "figure_name_ar", fieldtype: "Data", label: t("Arabic name (optional)", "الاسم بالعربية (اختياري)"), default: r.label_ar === r.label ? "" : r.label_ar, onchange: update },
				{ fieldname: "group", fieldtype: "Select", label: t("Group in the table", "المجموعة في الجدول"), default: r.group,
					options: options(["Liquidity", "Profitability", "Efficiency", "Leverage", "Cash Flow", "Growth", "Other"].map((g) => [g, GROUPS[g]])) },
				{ fieldname: "description", fieldtype: "Small Text", label: t("Explanation (optional)", "الشرح (اختياري)"), default: r.explain_ar },
			],
			primary_action_label: this.row ? t("Apply", "تطبيق") : t("Add to Dashboard", "إضافة إلى اللوحة"),
			primary_action: () => this.apply(),
			...(this.row && {
				secondary_action_label: t("Delete Figure", "حذف المؤشر"),
				secondary_action: () => {
					this.dialog.hide();
					this.dashboard.delete_figure(this.code);
				},
			}),
		});
		const $el = this.dialog.fields_dict.builder.$wrapper;
		$el.html(this.render_templates());
		this.editor = new EquationEditor($el, {
			names: () => this.dashboard.data.equation_names,
			values: () => this.dashboard.data.equation_inputs,
			allow_previous: true,
			on_change: () => update(),
			on_new_input: () => new InputBuilder(this.dashboard, null, (code) => this.inputs_changed(code)),
			on_edit_input: (code) => new InputBuilder(this.dashboard, code, () => this.inputs_changed()),
		});
		this.$preview = $(`<div class="fkb-preview" aria-live="polite"></div>`).appendTo(this.editor.$el.find(".fke-slot"));
		$el.on("click", "[data-template]", (e) => {
			const template = FKB_TEMPLATES[e.currentTarget.dataset.template];
			this.dialog.set_value("format", template.format);
			this.editor.set_equation(template.equation($el.find(".fkb-of").val()));
		});
		this.editor.set_equation(this.row ? this.row.formula_ar : "");
		this.ready = true;
		this.calculate();
		this.dialog.show();
	}

	render_templates() {
		if (this.row) return "";
		const choices = this.dashboard.data.equation_names
			.filter((n) => n.kind !== "other")
			.map((n) => `<option value="${n.name}" ${n.name === "opex" ? "selected" : ""}>${esc(AR ? n.label_ar : n.label)}</option>`)
			.join("");
		return `<div class="fkb-templates"><span>${t("Quick start", "بداية سريعة")}</span>
			${FKB_TEMPLATES.map((x, i) => `<button type="button" class="fkb-template" data-template="${i}">${esc(x.label)}</button>`).join("")}
			<span>${t("of", "لـ")}</span><select class="form-control input-sm fkb-of" aria-label="${t("Input", "البند")}">${choices}</select></div>`;
	}

	// a new input goes straight into the equation
	inputs_changed(code) {
		this.editor.render_names();
		if (code) this.editor.insert(code);
		else this.editor.changed();
	}

	get_figure() {
		const value = (f) => this.dialog.get_value(f);
		return {
			figure_name: (value("figure_name") || "").trim(),
			figure_name_ar: (value("figure_name_ar") || "").trim(),
			group: value("group"),
			format: value("format"),
			equation: this.editor.get_equation(),
			description: value("description") || "",
		};
	}

	get_target() {
		const direction = this.dialog.get_value("direction");
		if (direction === "none") return { direction: "", target: null };
		return { direction, target: flt(flt(this.dialog.get_value("target")) / (this.dialog.get_value("format") === "Percent" ? 100 : 1), 4) };
	}

	preview() {
		clearTimeout(this.timer);
		this.timer = setTimeout(() => this.calculate(), 250);
	}

	// resolves to the figure's dashboard row, or to nothing when the equation is not valid (yet)
	calculate() {
		clearTimeout(this.timer);
		const request = (this.request = (this.request || 0) + 1);
		const figure = this.get_figure();
		const message = fke_unfinished(figure.equation);
		if (message) {
			this.$preview.html(`<div class="text-muted">${message}</div>`);
			return Promise.resolve();
		}
		return frappe
			.call({
				method: `${FKPI_API}.preview_figure`,
				args: { code: this.code, figure: JSON.stringify(figure), inputs: JSON.stringify(this.dashboard.data.equation_inputs) },
			})
			.then((r) => {
				const { row, error } = r.message;
				if (request === this.request) this.$preview.html(error ? `<div class="text-danger">${esc(error)}</div>` : this.render_preview(row));
				return error ? undefined : row;
			});
	}

	render_preview(row) {
		const shown = { ...row, label: row.label || t("New Figure", "مؤشر جديد"), ...this.get_target() };
		shown.label_ar = row.label_ar || shown.label;
		shown.status = this.dashboard.get_status(shown);
		const empty = row.current === null
			? `<div class="text-muted small">${t("No value: an input is empty for this period, or the equation divides by zero.", "لا توجد قيمة: أحد البنود فارغ في هذه الفترة أو توجد قسمة على صفر.")}</div>`
			: "";
		return this.dashboard.render_tile(shown, false) + empty;
	}

	apply() {
		const figure = this.get_figure();
		const alert = (message) => frappe.show_alert({ message, indicator: "orange" });
		if (!figure.figure_name) return alert(t("Enter a name.", "أدخل الاسم."));
		const name = figure.figure_name.toLowerCase();
		if (this.dashboard.data.ratios.some((r) => r.code !== this.code && r.label.toLowerCase() === name)) {
			return alert(t("There is already a figure with this name.", "يوجد مؤشر بنفس الاسم."));
		}
		return this.calculate().then((row) => {
			if (!row) return alert(t("Finish the equation first.", "أكمل المعادلة أولًا."));
			this.dialog.hide();
			this.dashboard.apply_figure(this.code, figure, row, this.get_target());
		});
	}
}

// what is left to do before an equation can be calculated, if anything
function fke_unfinished(equation) {
	if (!equation) return t("The result appears here.", "تظهر النتيجة هنا.");
	if (equation.includes("?")) return t("Click the ? to choose an operation.", "اضغط على علامة ? لاختيار العملية.");
	return "";
}
