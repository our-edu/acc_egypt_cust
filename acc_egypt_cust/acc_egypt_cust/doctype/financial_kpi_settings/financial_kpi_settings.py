# Copyright (c) 2026, OurEdu and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from acc_egypt_cust.financial_kpi.definitions import LINES, RATIOS, default_card
from acc_egypt_cust.financial_kpi.equation import EquationError, get_names, parse
from acc_egypt_cust.financial_kpi.inputs import validate_inputs


class FinancialKPISettings(Document):
	def validate(self):
		self.validate_account_map()
		self.validate_targets()
		validate_inputs(self)
		self.validate_custom_figures()

	def validate_account_map(self):
		accounts = {
			a.name: a
			for a in frappe.get_all(
				"Account",
				filters={"name": ["in", [r.account for r in self.account_map if r.account]]},
				fields=["name", "company", "root_type", "lft", "rgt"],
			)
		}

		seen = set()
		rows_by_line = {}
		for row in self.account_map:
			line = LINES.get(row.line)
			if not line:
				frappe.throw(_("Row #{0}: Unknown line {1}").format(row.idx, row.line))
			acc = accounts.get(row.account)
			if not acc:
				frappe.throw(_("Row #{0}: Account {1} not found").format(row.idx, row.account))
			if acc.company != self.company:
				frappe.throw(
					_("Row #{0}: Account {1} does not belong to company {2}").format(row.idx, row.account, self.company)
				)
			if acc.root_type not in line["root_types"]:
				frappe.throw(
					_("Row #{0}: Line {1} needs a {2} account, but {3} is {4}").format(
						row.idx, row.line, _(" / ").join(line["root_types"]), row.account, acc.root_type
					)
				)
			key = (row.line, row.account)
			if key in seen:
				frappe.throw(_("Row #{0}: Account {1} is mapped to {2} more than once").format(row.idx, row.account, row.line))
			seen.add(key)
			rows_by_line.setdefault(row.line, []).append((row, acc))

		for line, rows in rows_by_line.items():
			for row, acc in rows:
				ancestors = [
					(r, a) for r, a in rows
					if r is not row and a.lft < acc.lft and a.rgt > acc.rgt
				]
				same_sign = [r for r, a in ancestors if r.sign == row.sign]
				if same_sign:
					frappe.throw(
						_("Row #{0}: {1} is already included in {2} through {3} (row #{4})").format(
							row.idx, row.account, line, same_sign[0].account, same_sign[0].idx
						)
					)
				if row.sign == "-1" and not any(r.sign == "+1" for r, a in ancestors):
					frappe.throw(
						_("Row #{0}: {1} is excluded (-1) from {2} but is not under any account included (+1) in that line").format(
							row.idx, row.account, line
						)
					)

	def validate_targets(self):
		seen = set()
		for row in self.targets:
			if row.ratio not in RATIOS:
				frappe.throw(_("Row #{0}: Unknown ratio {1}").format(row.idx, row.ratio))
			if row.ratio in seen:
				frappe.throw(_("Row #{0}: Ratio {1} is listed more than once").format(row.idx, row.ratio))
			seen.add(row.ratio)
			if row.direction and row.target is None:
				frappe.throw(_("Row #{0}: Set a target for {1} or clear its direction").format(row.idx, row.ratio))

	def validate_custom_figures(self):
		names = get_names(self)
		seen = {label.lower() for label in RATIOS}
		for row in self.custom_figures:
			row.figure_name = (row.figure_name or "").strip()
			if row.figure_name.lower() in seen:
				frappe.throw(_("Custom Figures row #{0}: there is already a figure named {1}").format(row.idx, row.figure_name))
			seen.add(row.figure_name.lower())
			try:
				parse(row.equation, names)
			except EquationError as e:
				frappe.throw(_("Custom Figures row #{0} ({1}): {2}").format(row.idx, row.figure_name, str(e)))

	@frappe.whitelist()
	def load_default_targets(self):
		"""Add the workbook's default target for every ratio not already in the table."""
		existing = {r.ratio for r in self.targets}
		for label in RATIOS:
			if label in existing:
				continue
			self.append(
				"targets",
				{
					"ratio": label,
					**get_row_defaults(label),
				},
			)


def get_row_defaults(label):
	ratio = RATIOS[label]
	show_card, card_order = default_card(label)
	return {
		"target": ratio["target"] if ratio["target"] is not None else 0,
		"direction": ratio["direction"],
		"show": 1,
		"show_card": show_card,
		"card_order": card_order,
	}


@frappe.whitelist()
def get_ratio_defaults():
	return {label: get_row_defaults(label) for label in RATIOS}


@frappe.whitelist()
def get_line_root_types():
	return {label: line["root_types"] for label, line in LINES.items()}
