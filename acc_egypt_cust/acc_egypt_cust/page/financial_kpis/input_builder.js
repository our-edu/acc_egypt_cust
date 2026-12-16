// Window for creating and editing a custom input, included by financial_kpis.js.
// An input comes from accounts ticked in the chart of accounts, or from an equation.

const FKI_MEASURES = [
	["Balance at period end", t("Balance at the end of the period", "الرصيد في نهاية الفترة")],
	["Balance at period start", t("Balance at the start of the period", "الرصيد في بداية الفترة")],
	["Movement in period", t("Net movement during the period", "صافي الحركة خلال الفترة")],
	["Total debits in period", t("Total debits during the period", "إجمالي المدين خلال الفترة")],
	["Total credits in period", t("Total credits during the period", "إجمالي الدائن خلال الفترة")],
];

// Chart of accounts with checkboxes. Ticking a group takes everything in it; unticking something
// inside leaves it out. Only those decisions are kept (marks), as +1 and -1 rows.
class AccountPicker {
	constructor($parent, accounts, rows, on_change) {
		this.accounts = accounts;
		this.on_change = on_change;
		this.by_name = {};
		this.children = {};
		accounts.forEach((a) => {
			this.by_name[a.name] = a;
			(this.children[a.parent || ""] = this.children[a.parent || ""] || []).push(a);
		});
		this.marks = Object.fromEntries(rows.map((r) => [r.account, r.sign === "+1"]));
		// open the way to what is already chosen
		this.open = new Set(rows.flatMap((r) => this.above(r.account)));
		this.$el = $(`<div class="fki-picker">
			<input type="text" class="form-control input-sm" placeholder="${t("Search accounts", "بحث في الحسابات")}" aria-label="${t("Search accounts", "بحث في الحسابات")}">
			<div class="fki-tree"></div><div class="fki-count text-muted small"></div></div>`).appendTo($parent);
		this.$el.on("input", "input[type=text]", () => this.draw());
		this.$el.on("click", "[data-open]", (e) => {
			const name = e.currentTarget.dataset.open;
			this.open.has(name) ? this.open.delete(name) : this.open.add(name);
			this.draw();
		});
		this.$el.on("change", "[data-account]", (e) => {
			this.toggle(e.currentTarget.dataset.account);
			this.draw();
			this.on_change();
		});
		this.draw();
	}

	above(name) {
		const names = [];
		for (let a = this.by_name[name]; a && a.parent; a = this.by_name[a.parent]) names.push(a.parent);
		return names;
	}

	included(name) {
		const decided = [name, ...this.above(name)].find((n) => n in this.marks);
		return decided !== undefined && this.marks[decided];
	}

	toggle(name) {
		const on = !this.included(name);
		Object.keys(this.marks).forEach((n) => {
			if (n === name || this.above(n).includes(name)) delete this.marks[n];
		});
		if (this.included(name) !== on) this.marks[name] = on;
	}

	get_rows() {
		return Object.entries(this.marks).map(([account, on]) => ({ account, sign: on ? "+1" : "-1" }));
	}

	// root type of the first included account, to suggest a measure
	get_root_type() {
		const first = Object.keys(this.marks).find((n) => this.marks[n]);
		return first && this.by_name[first] && this.by_name[first].root_type;
	}

	draw() {
		const text = this.$el.find("input[type=text]").val().trim().toLowerCase();
		let shown = null;
		if (text) {
			shown = new Set();
			this.accounts.forEach((a) => {
				if (a.label.toLowerCase().includes(text)) [a.name, ...this.above(a.name)].forEach((n) => shown.add(n));
			});
		}
		const marked = Object.keys(this.marks);
		const branch = (parent, depth) =>
			(this.children[parent] || [])
				.filter((a) => !shown || shown.has(a.name))
				.map((a) => {
					const on = this.included(a.name);
					const mixed = a.is_group && marked.some((n) => this.marks[n] !== on && this.above(n).includes(a.name));
					const open = a.is_group && (shown ? true : this.open.has(a.name));
					const arrow = a.is_group
						? `<button type="button" class="fki-arrow" data-open="${esc(a.name)}" aria-expanded="${open}" aria-label="${t("Open", "فتح")}: ${esc(a.label)}">${open ? "▾" : AR ? "◂" : "▸"}</button>`
						: `<span class="fki-arrow"></span>`;
					return `<div class="fki-account" style="padding-inline-start:${depth * 18}px">${arrow}
						<label><input type="checkbox" data-account="${esc(a.name)}" ${on ? "checked" : ""} ${mixed ? "data-mixed" : ""}> ${a.is_group ? `<b>${esc(a.label)}</b>` : esc(a.label)}</label></div>${open ? branch(a.name, depth + 1) : ""}`;
				})
				.join("");
		const $tree = this.$el.find(".fki-tree");
		const top = $tree.scrollTop();
		$tree.html(branch("", 0) || `<div class="text-muted">${t("No accounts found.", "لا توجد حسابات.")}</div>`).scrollTop(top);
		$tree.find("[data-mixed]").prop("indeterminate", true);
		const count = this.accounts.filter((a) => !a.is_group && this.included(a.name)).length;
		this.$el.find(".fki-count").text(`${t("Accounts included", "الحسابات المشمولة")}: ${count}`);
	}
}

class InputBuilder {
	// code: the custom input to edit (none for a new one), on_done(code): called after it is applied
	constructor(dashboard, code, on_done) {
		this.dashboard = dashboard;
		this.code = code;
		this.on_done = on_done;
		const item = code && dashboard.data.equation_names.find((n) => n.name === code);
		this.input = item ? item.input : { input_name: "", input_name_ar: "", method: "Accounts", measure: "", equation: "", accounts: [] };
		this.method = this.input.method;
		dashboard.get_accounts().then((accounts) => this.make(accounts));
	}

	make(accounts) {
		const { input } = this;
		this.dialog = new frappe.ui.Dialog({
			title: this.code ? t("Edit Input", "تعديل البند") : t("New Input", "بند جديد"),
			size: "extra-large",
			fields: [
				{ fieldname: "input_name", fieldtype: "Data", label: t("Name", "الاسم"), reqd: 1, default: input.input_name },
				{ fieldtype: "Column Break" },
				{ fieldname: "input_name_ar", fieldtype: "Data", label: t("Arabic name (optional)", "الاسم بالعربية (اختياري)"), default: input.input_name_ar },
				{ fieldtype: "Section Break" },
				{ fieldname: "builder", fieldtype: "HTML" },
			],
			primary_action_label: this.code ? t("Apply", "تطبيق") : t("Add Input", "إضافة البند"),
			primary_action: () => this.apply(),
			...(this.code && { secondary_action_label: t("Delete Input", "حذف البند"), secondary_action: () => this.delete() }),
		});
		const method = (value, title, text) => `<button type="button" class="fki-method" data-method="${value}"><b>${title}</b><span>${text}</span></button>`;
		this.$el = this.dialog.fields_dict.builder.$wrapper.html(`
			<div class="fki-question">${t("How is it calculated?", "كيف يتم حسابه؟")}</div>
			<div class="fki-methods" role="group">
				${method("Accounts", t("From accounts", "من الحسابات"), t("Add up accounts from your ledger", "جمع حسابات من دفتر الأستاذ"))}
				${method("Equation", t("From an equation or a number", "من معادلة أو رقم"), t("Combine other inputs, or type a fixed number", "دمج بنود أخرى، أو كتابة رقم ثابت"))}
			</div>
			<div data-panel="Accounts">
				<label class="fki-measure">${t("What to take from the accounts", "ما الذي يؤخذ من الحسابات")}
					<select class="form-control input-sm">${FKI_MEASURES.map(([value, label]) => `<option value="${value}">${esc(label)}</option>`).join("")}</select></label>
			</div>
			<div data-panel="Equation"></div>
			<div class="fki-result" aria-live="polite"></div>`);
		this.$measure = this.$el.find(".fki-measure select");
		if (input.measure) this.$measure.val(input.measure);
		this.measure_chosen = !!input.measure;
		this.picker = new AccountPicker(this.$el.find("[data-panel=Accounts]"), accounts, input.accounts, () => {
			if (!this.measure_chosen) {
				const period = ["Income", "Expense"].includes(this.picker.get_root_type());
				this.$measure.val(period ? "Movement in period" : "Balance at period end");
			}
			this.preview();
		});
		this.editor = new EquationEditor(this.$el.find("[data-panel=Equation]"), {
			// equation inputs cannot use each other, so nothing can refer to itself
			names: () => this.dashboard.data.equation_names.filter((n) => n.name !== "annual" && (!n.input || (n.input.method !== "Equation" && n.name !== this.code))),
			values: () => this.dashboard.data.equation_inputs,
			allow_previous: false,
			on_change: () => this.ready && this.preview(),
		});
		this.editor.set_equation(input.equation);
		this.$measure.on("change", () => {
			this.measure_chosen = true;
			this.preview();
		});
		this.$el.on("click", "[data-method]", (e) => this.set_method(e.currentTarget.dataset.method));
		this.ready = true;
		this.set_method(this.method);
		this.dialog.show();
	}

	set_method(method) {
		this.method = method;
		this.$el.find("[data-method]").each((_i, el) => {
			$(el).toggleClass("active", el.dataset.method === method).attr("aria-pressed", el.dataset.method === method);
		});
		this.$el.find("[data-panel]").each((_i, el) => $(el).toggle(el.dataset.panel === method));
		this.preview();
	}

	get_input() {
		const accounts = this.method === "Accounts";
		return {
			input_name: (this.dialog.get_value("input_name") || "").trim(),
			input_name_ar: (this.dialog.get_value("input_name_ar") || "").trim(),
			method: this.method,
			measure: accounts ? this.$measure.val() : "",
			equation: accounts ? "" : this.editor.get_equation(),
			accounts: accounts ? this.picker.get_rows() : [],
		};
	}

	// Equations keep this code, so it is set once, from the name
	new_code(name) {
		const base = `input_${name.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40) || "custom"}`;
		const taken = this.dashboard.data.equation_names.map((n) => n.name);
		let code = base;
		for (let i = 2; taken.includes(code); i++) code = `${base}_${i}`;
		return code;
	}

	preview() {
		clearTimeout(this.timer);
		this.timer = setTimeout(() => this.calculate(), 400);
	}

	// resolves to true when the input can be calculated
	calculate() {
		clearTimeout(this.timer);
		const request = (this.request = (this.request || 0) + 1);
		const input = this.get_input();
		const $result = this.$el.find(".fki-result");
		const message = this.method === "Equation"
			? fke_unfinished(input.equation)
			: input.accounts.length ? "" : t("Tick the accounts to add up.", "اختر الحسابات المطلوب جمعها.");
		if (message) {
			$result.html(`<span class="text-muted">${message}</span>`);
			return Promise.resolve(false);
		}
		const { data, draft } = this.dashboard;
		const code = this.code || "input_preview";
		const [from_date, to_date] = data.periods.current;
		return frappe
			.call({
				method: `${FKPI_API}.preview_input`,
				args: {
					company: data.company, code, from_date, to_date,
					compare: this.dashboard.fields.compare.get_value() || "last_year",
					draft: JSON.stringify({ inputs: { ...draft.inputs, [code]: input }, deleted_inputs: draft.deleted_inputs }),
				},
			})
			.then((r) => {
				const { current, previous, error } = r.message;
				const number = (v) => (v === null || v === undefined ? "—" : format_number(v, null, 2));
				if (request === this.request) {
					$result.html(
						error
							? `<span class="text-danger">${esc(error)}</span>`
							: `<span>${t("Result", "النتيجة")}</span> <b>${number(current)}</b> <span class="text-muted">${t("vs", "مقابل")} ${number(previous)}</span>`
					);
				}
				return !error;
			});
	}

	apply() {
		const input = this.get_input();
		const alert = (message) => frappe.show_alert({ message, indicator: "orange" });
		if (!input.input_name) return alert(t("Enter a name.", "أدخل الاسم."));
		const name = input.input_name.toLowerCase();
		if (this.dashboard.data.equation_names.some((n) => n.name !== this.code && n.label.toLowerCase() === name)) {
			return alert(t("There is already an input with this name.", "يوجد بند بنفس الاسم."));
		}
		return this.calculate().then((valid) => {
			if (!valid) return alert(t("Finish how it is calculated first.", "أكمل طريقة الحساب أولًا."));
			const code = this.code || this.new_code(input.input_name);
			this.dialog.hide();
			return this.dashboard.apply_input(code, input).then(() => this.on_done(this.code ? null : code));
		});
	}

	delete() {
		const { data } = this.dashboard;
		const uses = (equation) => new RegExp(`\\b(prev_)?${this.code}\\b`).test(equation || "");
		const users = [
			...data.ratios.filter((r) => r.custom && uses(r.formula_ar)).map((r) => this.dashboard.label(r)),
			...data.equation_names.filter((n) => n.input && uses(n.input.equation)).map((n) => (AR ? n.label_ar : n.label)),
		];
		if (users.length) {
			frappe.show_alert({ message: `${t("First remove it from", "أزله أولًا من")}: ${esc(users.join(", "))}`, indicator: "orange" }, 7);
			return;
		}
		this.dialog.hide();
		this.dashboard.delete_input(this.code).then(() => this.on_done());
	}
}
