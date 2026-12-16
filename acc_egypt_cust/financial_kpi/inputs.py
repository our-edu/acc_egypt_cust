"""Custom inputs: amounts users add to the built-in lines, for use in equations.

An input is calculated either from accounts (one measure of the chosen accounts) or
from an equation over built-in inputs and account inputs. Equation inputs cannot use
each other, so there are no circular definitions.
"""

import re

import frappe
from frappe import _

from .definitions import LINES
from .equation import EquationError, evaluate, get_names, parse

CODE = re.compile(r"input_[a-z0-9_]{1,60}")
ACCOUNTS, EQUATION = "Accounts", "Equation"
# measure -> balance field (balances.get_account_balances)
MEASURES = {
	"Balance at period end": "closing",
	"Balance at period start": "opening",
	"Movement in period": "movement",
	"Total debits in period": "debit",
	"Total credits in period": "credit",
}
UNSIGNED = ("debit", "credit")  # totals of one side, the account's nature does not matter
INPUT_FIELDS = ("input_name", "input_name_ar", "method", "measure", "equation")


class InputError(ValueError):
	pass


def input_accounts(settings, code):
	return [row for row in settings.get("custom_input_accounts") or [] if row.input == code]


def names_for_inputs(settings):
	"""Names an input's own equation can use."""
	names = get_names()
	names.pop("annual")
	for row in settings.get("custom_inputs") or []:
		if row.method != EQUATION:
			names[row.code] = (row.input_name, row.input_name_ar or row.input_name)
	return names


def compute_custom_inputs(engine, x, settings):
	"""x: Inputs with the built-in values of the period, the custom values are added to it."""
	rows = settings.get("custom_inputs") or []
	result = {}
	for row in rows:
		if row.method == EQUATION:
			continue
		field = MEASURES.get(row.measure, "closing")
		signed = [
			(leaf, -1 if r.sign == "-1" else 1)
			for r in input_accounts(settings, row.code)
			for leaf in engine.leaves_under(r.account)
		]
		if field in UNSIGNED:
			value = sum(sign * engine.balances[leaf.name][field] for leaf, sign in signed if leaf.name in engine.balances)
		else:
			value = engine.sum_leaves(signed, field)
		result[row.code] = (value, [[leaf.name, sign] for leaf, sign in signed])
		x[row.code] = value

	names = names_for_inputs(settings)
	for row in rows:
		if row.method == EQUATION:
			try:
				value = evaluate(parse(row.equation, names, previous=False)[0], x)
			except EquationError:
				value = None
			result[row.code] = (value, [])
	for code, (value, _accounts) in result.items():
		x[code] = value

	return [
		frappe._dict(
			code=row.code,
			label=row.input_name,
			label_ar=row.input_name_ar or row.input_name,
			value=result[row.code][0],
			accounts=result[row.code][1],
		)
		for row in rows
	]


def apply_inputs(settings, inputs=None, deleted=None):
	"""Put unsaved inputs of the dashboard into a Financial KPI Settings document.

	inputs: code -> values with accounts ([{account, sign}]), deleted: codes of removed ones.
	"""
	rows = {row.code: row for row in settings.custom_inputs}
	for code in [*(inputs or {}), *(deleted or [])]:
		for row in input_accounts(settings, code):
			settings.remove(row)
	for code, values in (inputs or {}).items():
		fields = {field: values.get(field) for field in INPUT_FIELDS}
		if code in rows:
			rows[code].update(fields)
		else:
			settings.append("custom_inputs", {"code": code, **fields})
		if values.get("method") != EQUATION:
			for row in values.get("accounts") or []:
				settings.append("custom_input_accounts", {"input": code, "account": row["account"], "sign": row["sign"]})
	for code in deleted or []:
		if code in rows:
			settings.remove(rows[code])


def check_input(settings, row):
	"""Raise InputError with a message for the user when an input cannot be calculated."""
	if not CODE.fullmatch(row.code or ""):
		raise InputError(_("{0} is not a valid input code").format(row.code))
	if row.method == EQUATION:
		try:
			parse(row.equation, names_for_inputs(settings), previous=False)
		except EquationError as e:
			raise InputError(str(e)) from None
		return
	if row.method != ACCOUNTS or row.measure not in MEASURES:
		raise InputError(_("Choose how the input is calculated"))

	rows = input_accounts(settings, row.code)
	if not any(r.sign == "+1" for r in rows):
		raise InputError(_("Choose at least one account"))
	accounts = {
		a.name: a
		for a in frappe.get_all(
			"Account", filters={"name": ["in", [r.account for r in rows]]}, fields=["name", "company", "lft", "rgt"]
		)
	}
	seen = set()
	for r in rows:
		acc = accounts.get(r.account)
		if not acc or acc.company != settings.company:
			raise InputError(_("Account {0} does not belong to company {1}").format(r.account, settings.company))
		if r.account in seen:
			raise InputError(_("Account {0} is chosen more than once").format(r.account))
		seen.add(r.account)
		# along a branch the signs alternate, so every account counts once or not at all
		above = [o for o in rows if o.account in accounts and accounts[o.account].lft < acc.lft and accounts[o.account].rgt > acc.rgt]
		nearest = max(above, key=lambda o: accounts[o.account].lft, default=None)
		if r.sign == (nearest.sign if nearest else "-1"):
			raise InputError(_("Account {0} is already included or excluded by the account above it").format(r.account))


def validate_inputs(settings):
	"""Check every custom input of a settings document that is being saved."""
	names, codes = {label.lower() for label in LINES}, set()
	for row in settings.custom_inputs:
		row.input_name = (row.input_name or "").strip()
		try:
			if not row.input_name:
				raise InputError(_("Enter a name"))
			if row.input_name.lower() in names:
				raise InputError(_("There is already an input with this name"))
			if row.code in codes:
				raise InputError(_("The code {0} is used twice").format(row.code))
			check_input(settings, row)
		except InputError as e:
			frappe.throw(_("Input {0}: {1}").format(row.input_name or row.idx, str(e)))
		names.add(row.input_name.lower())
		codes.add(row.code)
