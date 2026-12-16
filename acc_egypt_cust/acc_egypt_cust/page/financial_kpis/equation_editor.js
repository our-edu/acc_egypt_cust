// Drag-and-drop equation editor of the Financial KPIs page, included by financial_kpis.js.
// Used for the equations of custom figures and of custom inputs.
//
// The equation is a list of tokens ("opex", "/", "revenue") shown as readable chips. Chips are
// dragged or clicked in from the palette, moved by dragging, and removed with ✕ or by dragging
// them out. "?" is an operation the user still has to choose. The server parses and calculates.

const FKE_OPERATORS = { "+": "+", "-": "−", "*": "×", "/": "÷" };
const FKE_SYMBOLS = { ...FKE_OPERATORS, "(": "(", ")": ")", ",": "," };
const FKE_FUNCTIONS = {
	abs: t("Without the minus sign", "بدون إشارة السالب"),
	min: t("Smallest of several values", "الأصغر من عدة قيم"),
	max: t("Largest of several values", "الأكبر من عدة قيم"),
};
const FKE_PREVIOUS = "prev_";
const FKE_KINDS = {
	custom: t("Your inputs", "بنودك الخاصة"),
	input: t("Inputs", "المدخلات"),
	total: t("Totals", "الإجماليات"),
	other: t("Period", "الفترة"),
};

class EquationEditor {
	// options: names() -> the names it offers, values() -> {current, previous}, allow_previous,
	// on_change(equation), and for the palette: on_new_input(), on_edit_input(name)
	constructor($parent, options) {
		Object.assign(this, options);
		this.tokens = [];
		this.caret = 0;
		this.text_mode = false;
		this.$el = $(this.render()).appendTo($parent);
		this.$equation = this.$el.find(".fke-equation");
		this.$text = this.$el.find(".fke-text");
		this.render_names();
		this.bind();
		this.make_sortables();
		this.draw();
	}

	render() {
		const source = (token, label, title = "") =>
			`<button type="button" class="fke-source fke-key" data-token="${token}" title="${esc(title)}">${label}</button>`;
		const keys = [
			...Object.entries(FKE_OPERATORS).map(([token, label]) => source(token, label)),
			source("()", "( )", t("Brackets", "أقواس")),
			...Object.entries(FKE_FUNCTIONS).map(([name, title]) => source(name, name, title)),
		].join("");
		const label = t("Equation", "المعادلة");
		return `<div class="fke">
			<div class="fke-palette">
				<div class="fke-search">
					<input type="text" class="form-control input-sm" placeholder="${t("Search inputs", "بحث في البنود")}" aria-label="${t("Search inputs", "بحث في البنود")}">
					${this.on_new_input ? `<button type="button" class="btn btn-sm btn-default" data-new-input>+ ${t("New input", "بند جديد")}</button>` : ""}
				</div>
				${this.allow_previous
					? `<div class="fke-period" role="group">
						<button type="button" class="active" data-previous="">${t("This period", "الفترة الحالية")}</button>
						<button type="button" data-previous="1">${t("Comparison period", "فترة المقارنة")}</button></div>`
					: ""}
				<div class="fke-names"></div>
			</div>
			<div class="fke-work">
				<div class="fke-label"><b>${label}</b><a class="fke-mode" role="button" tabindex="0"></a></div>
				<div class="fke-equation" dir="ltr" tabindex="0" role="textbox" aria-label="${label}"></div>
				<textarea class="fke-text form-control" dir="ltr" rows="3" aria-label="${label}"></textarea>
				<div class="fke-keys" dir="ltr">${keys}<button type="button" class="fke-key" data-erase title="${t("Delete", "حذف")}" aria-label="${t("Delete", "حذف")}">⌫</button></div>
				<div class="fke-slot"></div>
			</div>
		</div>`;
	}

	// ---------------------------------------------------------------- palette
	render_names() {
		const text = this.$el.find(".fke-search input").val().trim().toLowerCase();
		const previous = this.previous;
		const values = this.values()[previous ? "previous" : "current"] || {};
		const html = Object.entries(FKE_KINDS)
			.map(([kind, title]) => {
				const names = this.names().filter(
					(n) =>
						n.kind === kind &&
						!(previous && n.name === "annual") && // the factor has no comparison-period version
						`${n.name} ${n.label} ${n.label_ar}`.toLowerCase().includes(text)
				);
				if (!names.length) return "";
				return `<div class="fke-kind">${title}</div><div class="fke-group">${names
					.map((n) => {
						const v = values[n.name];
						const edit = n.input && this.on_edit_input
							? `<button type="button" class="fke-edit" data-edit-input="${n.name}" aria-label="${t("Edit input", "تعديل البند")}: ${esc(this.name_label(n.name))}">✎</button>`
							: "";
						return `<div class="fke-source fke-item fke-${kind}" data-token="${previous ? FKE_PREVIOUS : ""}${n.name}" role="button" tabindex="0">
							<span class="fke-item-name">${esc(AR ? n.label_ar : n.label)}</span>${edit}
							<span class="fke-item-value">${v === null || v === undefined ? "—" : format_number(v, null, kind === "other" ? 2 : 0)}</span></div>`;
					})
					.join("")}</div>`;
			})
			.join("");
		this.$el.find(".fke-names").html(html || `<div class="text-muted">${t("Nothing found.", "لا توجد نتائج.")}</div>`);
		this.make_palette_sortable();
	}

	get_name(token) {
		const base = token.startsWith(FKE_PREVIOUS) ? token.slice(FKE_PREVIOUS.length) : token;
		if (base !== token && (!this.allow_previous || base === "annual")) return undefined;
		return this.names().find((n) => n.name === base);
	}

	name_label(token) {
		const n = this.get_name(token);
		const label = AR ? n.label_ar : n.label;
		return token.startsWith(FKE_PREVIOUS) ? `${label} (${t("comparison", "المقارنة")})` : label;
	}

	// ----------------------------------------------------------------- tokens
	// null when the text has something the chips cannot show: it is then edited as text
	tokenize(text) {
		const clean = text.toLowerCase().replace(/×/g, "*").replace(/÷/g, "/").replace(/[−–]/g, "-");
		const tokens = clean.match(/[a-z_][a-z0-9_]*|\d+\.?\d*|\.\d+|[-+*/(),?]/g) || [];
		if (tokens.join("") !== clean.replace(/\s+/g, "")) return null;
		return tokens.every((x) => !/^[a-z_]/.test(x) || x in FKE_FUNCTIONS || this.get_name(x)) ? tokens : null;
	}

	get_equation() {
		if (this.text_mode) return this.$text.val().trim();
		return this.tokens
			.join(" ")
			.replace(/\( /g, "(")
			.replace(/ ([),])/g, "$1")
			.replace(/\b(abs|min|max) \(/g, "$1(");
	}

	set_equation(text) {
		const tokens = this.tokenize(text || "");
		this.text_mode = tokens === null;
		this.tokens = tokens || [];
		this.caret = this.tokens.length;
		this.$text.val(text || "");
		this.changed();
	}

	starts_value(token) {
		return !!token && (token === "(" || /^[\w.]/.test(token));
	}

	ends_value(token) {
		return !!token && (token === ")" || (/^[\w.]/.test(token) && !(token in FKE_FUNCTIONS)));
	}

	// Put a palette token at an index
	place(token, index) {
		const { tokens } = this;
		const functions = Object.fromEntries(Object.keys(FKE_FUNCTIONS).map((f) => [f, [f, "(", ")"]]));
		const added = { "()": ["(", ")"], ...functions }[token] || [token];
		const missing = [index - 1, index].find((i) => tokens[i] === "?");
		if (token in FKE_OPERATORS && missing !== undefined) {
			tokens[missing] = token;
			this.caret = missing + 1;
		} else {
			tokens.splice(index, 0, ...added);
			this.caret = index + (added.length > 1 ? added.length - 1 : 1); // inside new brackets
		}
		this.changed();
	}

	// "?" stands between two values that have no operation yet, and nowhere else
	tidy() {
		const tokens = [];
		let { caret } = this;
		let shift = 0;
		const old = this.tokens.filter((token, i) => {
			if (token === "?" && i < this.caret) caret--;
			return token !== "?";
		});
		old.forEach((token, i) => {
			if (this.ends_value(old[i - 1]) && this.starts_value(token)) {
				tokens.push("?");
				if (i < caret) shift++;
			}
			tokens.push(token);
		});
		this.tokens = tokens;
		this.caret = caret + shift;
	}

	insert(token) {
		if (!this.text_mode) return this.place(token, this.caret);
		const el = this.$text[0];
		el.setRangeText(` ${token} `, el.selectionStart, el.selectionEnd, "end");
		el.focus();
		this.changed();
	}

	remove(index) {
		this.tokens.splice(index, 1);
		this.caret = index;
		this.changed();
	}

	type_digit(char) {
		const before = this.tokens[this.caret - 1];
		if (before && /^\d*\.?\d*$/.test(before + char)) {
			this.tokens[this.caret - 1] = before + char;
			this.changed();
		} else {
			this.place(char, this.caret);
		}
	}

	erase() {
		if (this.text_mode || !this.caret) return;
		const before = this.tokens[this.caret - 1];
		if (/^[\d.]{2,}$/.test(before)) {
			this.tokens[this.caret - 1] = before.slice(0, -1);
			this.changed();
		} else {
			this.remove(this.caret - 1);
		}
	}

	changed() {
		this.tidy();
		this.draw();
		this.on_change(this.get_equation());
	}

	// ---------------------------------------------------------------- drawing
	draw() {
		const chips = this.tokens.map((token, i) => {
			const n = this.get_name(token);
			const operator = token in FKE_OPERATORS || token === "?";
			const label = n ? this.name_label(token) : FKE_SYMBOLS[token] || token;
			const kind = n ? `fke-name fke-${n.kind}` : operator ? `fke-operator ${token === "?" ? "fke-missing" : ""}` : "";
			const remove = n ? `<button type="button" class="fke-remove" data-remove="${i}" aria-label="${t("Remove", "إزالة")}: ${esc(label)}">✕</button>` : "";
			const menu = this.menu === i
				? `<span class="fke-menu">${Object.entries(FKE_OPERATORS).map(([o, l]) => `<button type="button" data-operator="${o}">${l}</button>`).join("")}</span>`
				: "";
			const title = operator ? `title="${t("Click to choose the operation", "اضغط لاختيار العملية")}"` : "";
			return `<span class="fke-token ${kind}" data-index="${i}" ${title}><bdi>${esc(label)}</bdi>${remove}${menu}</span>`;
		});
		chips.splice(this.caret, 0, `<span class="fke-caret"></span>`);
		const hint = this.tokens.length
			? ""
			: `<bdi class="fke-hint">${t("Drag inputs here, or click them", "اسحب البنود إلى هنا، أو اضغط عليها")}</bdi>`;
		this.$equation.html(chips.join("") + hint).toggle(!this.text_mode);
		this.$text.toggle(this.text_mode);
		this.$el.find("[data-erase]").toggle(!this.text_mode);
		this.$el.find(".fke-mode").text(this.text_mode ? t("Use blocks", "استخدام البطاقات") : t("Edit as text", "تعديل كنص"));
	}

	toggle_mode() {
		const text = this.get_equation();
		if (!this.text_mode) {
			this.$text.val(text);
			this.text_mode = true;
			return this.changed();
		}
		if (this.tokenize(text) === null) {
			frappe.show_alert({ message: t("Some of the equation is not recognized, fix it first.", "جزء من المعادلة غير معروف، صحّحه أولًا."), indicator: "orange" });
			return;
		}
		this.set_equation(text);
	}

	// ------------------------------------------------------------------ events
	// The library moves the DOM; the tokens are the truth, so the equation is redrawn after each drop
	make_sortables() {
		const later = (change) => setTimeout(change, 0); // let the library finish its own clean-up
		const shared = {
			animation: 150,
			forceFallback: true, // same look in every browser, and it works on touch screens
			fallbackOnBody: true,
			fallbackTolerance: 4, // a click is not a drag
			fallbackClass: "fke-ghost",
			delay: 150,
			delayOnTouchOnly: true,
			filter: ".fke-edit, .fke-remove, .fke-menu",
			preventOnFilter: false,
			// The library ignores the click that ends a drag. Dropped outside, there is no such click
			// and it would ignore the user's next one: give it one that reaches nothing else.
			onEnd: () => later(() => this.$el[0].dispatchEvent(new MouseEvent("click", { bubbles: false }))),
		};
		this.palette_options = { ...shared, group: { name: "fke", pull: "clone", put: false }, sort: false, draggable: ".fke-source" };
		Sortable.create(this.$equation[0], {
			...shared,
			group: { name: "fke", pull: false, put: true },
			draggable: ".fke-token, .fke-source",
			revertOnSpill: true, // the library puts it back, onSpill takes it out of the tokens
			onStart: () => (this.menu = null),
			onAdd: (e) => {
				// not e.newDraggableIndex: it counts with the palette's selector, not this one's
				const index = $(e.item).prevAll(".fke-token").length;
				later(() => {
					this.place(e.item.dataset.token, index);
					this.render_names(); // the library may have left a moved element behind
				});
			},
			onUpdate: (e) => later(() => {
				this.tokens.splice(e.newDraggableIndex, 0, this.tokens.splice(e.oldDraggableIndex, 1)[0]);
				this.caret = e.newDraggableIndex + 1;
				this.changed();
			}),
			onSpill: (e) => later(() => this.remove(e.oldDraggableIndex)),
		});
		Sortable.create(this.$el.find(".fke-keys")[0], this.palette_options);
		this.make_palette_sortable();
	}

	make_palette_sortable() {
		if (!this.palette_options) return;
		const $names = this.$el.find(".fke-names");
		const top = $names.scrollTop();
		$names.find(".fke-group").each((_i, el) => Sortable.create(el, this.palette_options));
		$names.scrollTop(top);
	}

	bind() {
		const $el = this.$el;
		const focus = () => !this.text_mode && this.$equation.trigger("focus");
		$el.on("click keydown", ".fke-palette .fke-source, .fke-keys .fke-source", (e) => {
			if ($(e.target).closest(".fke-edit").length) return;
			if (e.type === "keydown" && !["Enter", " "].includes(e.key)) return;
			e.preventDefault(); // Enter must not submit the dialog, nor click the button twice
			this.insert(e.currentTarget.dataset.token);
			focus();
		});
		$el.on("click", "[data-erase]", () => this.erase());
		$el.on("click", "[data-new-input]", () => this.on_new_input());
		$el.on("click", "[data-edit-input]", (e) => this.on_edit_input(e.currentTarget.dataset.editInput));
		$el.on("click", "[data-previous]", (e) => {
			this.previous = !!e.currentTarget.dataset.previous;
			$(e.currentTarget).addClass("active").siblings().removeClass("active");
			this.render_names();
		});
		$el.on("input", ".fke-search input", () => this.render_names());
		$el.on("click keydown", ".fke-mode", (e) => {
			if (e.type === "click" || e.key === "Enter") this.toggle_mode();
		});
		$el.on("input", ".fke-text", () => this.on_change(this.get_equation()));

		$el.on("click", ".fke-token", (e) => {
			e.stopPropagation();
			const index = Number(e.currentTarget.dataset.index);
			const { operator, remove } = $(e.target).closest("button")[0]?.dataset || {};
			const can_choose = this.tokens[index] in FKE_OPERATORS || this.tokens[index] === "?";
			const open = this.menu === index;
			this.menu = null;
			if (remove !== undefined) return this.remove(index);
			if (operator) {
				this.tokens[index] = operator;
				this.caret = index + 1;
				return this.changed();
			}
			if (can_choose && !open) this.menu = index;
			this.caret = index + 1;
			this.draw();
			focus();
		});
		$el.on("click", ".fke-equation", () => {
			this.menu = null;
			this.caret = this.tokens.length;
			this.draw();
		});
		$el.on("keydown", ".fke-equation", (e) => {
			if (e.target !== e.currentTarget || e.ctrlKey || e.metaKey || e.altKey) return;
			const move = { ArrowLeft: this.caret - 1, ArrowRight: this.caret + 1, Home: 0, End: this.tokens.length }[e.key];
			if (move !== undefined) {
				this.caret = Math.min(Math.max(move, 0), this.tokens.length);
				this.draw();
			} else if (/^[\d.]$/.test(e.key)) this.type_digit(e.key);
			else if (e.key in FKE_SYMBOLS) this.place(e.key, this.caret);
			else if (e.key === "Backspace") this.erase();
			else return;
			e.preventDefault();
			e.stopPropagation();
		});
	}
}
