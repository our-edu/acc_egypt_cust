"""Compute the dashboard lines (the workbook's "المدخلات" sheet) for one period.

A mapped line is the sum of the leaf accounts under its Account Map rows
(sign x balance). Unmapped lines fall back to Account Type / Root Type rules;
lines with no sensible default are reported as "unmapped".

Values are normalised so every line reads positive in its natural direction:
debit-natured (Asset, Expense) = debit - credit; credit-natured
(Liability, Equity, Income) = credit - debit.
"""

import frappe
from frappe import _
from frappe.utils import date_diff, getdate

from .balances import get_account_balances
from .definitions import BALANCE_SHEET, LINES
from .inputs import compute_custom_inputs
from .ratios import Inputs

CREDIT_NATURED = ("Liability", "Equity", "Income")

# line code -> account types used when the line has no Account Map rows
DEFAULT_ACCOUNT_TYPES = {
	"cash": ["Cash", "Bank"],
	"receivables": ["Receivable"],
	"inventory": ["Stock"],
	"fixed_assets": ["Fixed Asset", "Accumulated Depreciation", "Capital Work in Progress"],
	"payables": ["Payable"],
	"cogs": ["Cost of Goods Sold"],
	"depreciation": ["Depreciation"],
}
# lines that are a fixed amount of 0 when not mapped (the company may simply not have them)
ZERO_IF_UNMAPPED = ("st_investments", "st_debt", "lt_debt", "other_income", "interest", "income_tax")
# lines the ratios need that have no safe default
MUST_MAP = ("current_assets", "current_liabilities")

LINE_BY_CODE = {d["code"]: {**d, "label": label} for label, d in LINES.items()}


class LineEngine:
	def __init__(self, company, from_date, to_date, settings=None, finance_book=None, balances=None):
		self.company = company
		self.from_date, self.to_date = getdate(from_date), getdate(to_date)
		self.settings = settings if settings is not None else get_settings(company)
		self.balances = (
			balances if balances is not None else get_account_balances(company, from_date, to_date, finance_book)
		)
		self.accounts = frappe.get_all(
			"Account",
			filters={"company": company},
			fields=["name", "lft", "rgt", "is_group", "root_type", "account_type"],
			order_by="lft",
		)
		self.leaves = [a for a in self.accounts if not a.is_group]
		self.by_name = {a.name: a for a in self.accounts}

	# ---------------------------------------------------------------- helpers
	def leaves_under(self, account):
		acc = self.by_name.get(account)
		if not acc:
			return []
		if not acc.is_group:
			return [acc]
		return [a for a in self.leaves if a.lft > acc.lft and a.rgt < acc.rgt]

	def value(self, leaf, field):
		bal = self.balances.get(leaf.name)
		if not bal:
			return 0.0
		v = bal[field]
		return -v if leaf.root_type in CREDIT_NATURED else v

	def sum_leaves(self, signed_leaves, field):
		return sum(sign * self.value(leaf, field) for leaf, sign in signed_leaves)

	def root_total(self, root_type, field):
		return sum(self.value(a, field) for a in self.leaves if a.root_type == root_type)

	# ---------------------------------------------------------------- lines
	def resolve_line(self, code):
		"""Return (signed leaves, source) for one line."""
		line = LINE_BY_CODE[code]
		rows = [r for r in (self.settings.get("account_map") or []) if r.line == line["label"]]
		if rows:
			signed = []
			for r in rows:
				sign = -1 if r.sign == "-1" else 1
				signed += [(leaf, sign) for leaf in self.leaves_under(r.account)]
			return signed, "mapped"
		if code in DEFAULT_ACCOUNT_TYPES:
			types = DEFAULT_ACCOUNT_TYPES[code]
			signed = [
				(leaf, 1) for leaf in self.leaves
				if leaf.account_type in types and leaf.root_type in line["root_types"]
			]
			return signed, "default"
		return [], "unmapped"

	def compute(self):
		lines = {}
		for code, line in LINE_BY_CODE.items():
			signed, source = self.resolve_line(code)
			field = "closing" if line["kind"] == BALANCE_SHEET else "movement"
			value = self.sum_leaves(signed, field) if signed or source != "unmapped" else 0.0
			opening = self.sum_leaves(signed, "opening") if line["kind"] == BALANCE_SHEET else None
			if source == "unmapped" and code in MUST_MAP:
				value = opening = None
			lines[code] = frappe._dict(
				code=code,
				label=line["label"],
				label_ar=line["label_ar"],
				kind=line["kind"],
				value=value,
				opening=opening,
				source=source,
				accounts=[[leaf.name, sign] for leaf, sign in signed],
			)

		# Revenue and operating expenses default to "everything else" in their root.
		if lines["revenue"].source != "mapped":
			lines["revenue"].value = self.root_total("Income", "movement") - lines["other_income"].value
			lines["revenue"].source = "default"
			lines["revenue"].accounts = []
		if lines["opex"].source != "mapped":
			lines["opex"].value = (
				self.root_total("Expense", "movement")
				- lines["cogs"].value
				- lines["interest"].value
				- lines["income_tax"].value
			)
			lines["opex"].source = "default"
			lines["opex"].accounts = []
		return lines


def get_settings(company):
	name = frappe.db.exists("Financial KPI Settings", {"company": company})
	return frappe.get_doc("Financial KPI Settings", name) if name else frappe._dict(account_map=[], targets=[])


def profit_totals(v):
	"""Profit figures from the values of the income and expense lines."""
	gross_profit = v["revenue"] - v["cogs"]
	ebit = gross_profit - v["opex"]
	profit_before_tax = ebit - v["interest"] + v["other_income"]
	return {
		"gross_profit": gross_profit,
		"ebit": ebit,
		"ebitda": ebit + v["depreciation"],
		"profit_before_tax": profit_before_tax,
		"net_income": profit_before_tax - v["income_tax"],
	}


def get_inputs(company, from_date, to_date, settings=None, finance_book=None):
	"""All ratio inputs for one period: mapped lines + totals + derived figures."""
	engine = LineEngine(company, from_date, to_date, settings, finance_book)
	lines = engine.compute()
	v = {code: line.value for code, line in lines.items()}
	o = {code: line.opening for code, line in lines.items()}

	total_assets = engine.root_total("Asset", "closing")
	total_liabilities = engine.root_total("Liability", "closing")
	# equity + profit not yet closed into equity (P&L accounts' closing balances)
	unclosed_profit = engine.root_total("Income", "closing") - engine.root_total("Expense", "closing")
	total_equity = engine.root_total("Equity", "closing") + unclosed_profit

	profit = profit_totals(v)
	net_income = profit["net_income"]
	ledger_net_income = engine.root_total("Income", "movement") - engine.root_total("Expense", "movement")

	# Indirect-method cash flow from changes in the mapped lines.
	ocf = capex = principal = None
	if None not in (v["current_assets"], v["current_liabilities"]):
		non_cash_ca = lambda d: d["current_assets"] - d["cash"] - d["st_investments"]  # noqa: E731
		non_debt_cl = lambda d: d["current_liabilities"] - d["st_debt"]  # noqa: E731
		ocf = net_income + v["depreciation"] - (non_cash_ca(v) - non_cash_ca(o)) + (non_debt_cl(v) - non_debt_cl(o))
	capex = (v["fixed_assets"] - o["fixed_assets"]) + v["depreciation"]
	principal = 0.0
	for code in ("st_debt", "lt_debt"):
		for name, sign in lines[code].accounts:
			bal = engine.balances.get(name)
			if bal:
				principal += sign * bal.debit

	warnings = []
	for code in MUST_MAP:
		if lines[code].value is None:
			warnings.append(_("Map the line {0} in Financial KPI Settings.").format(_(lines[code].label)))
	if abs(net_income - ledger_net_income) > 0.5:
		warnings.append(
			_("Net income from the lines ({0}) differs from the ledger ({1}): some P&L accounts are not in any line, or are in two.").format(
				frappe.format(net_income, "Currency"), frappe.format(ledger_net_income, "Currency")
			)
		)
	balance_diff = total_assets - total_liabilities - total_equity
	if abs(balance_diff) > 0.5:
		warnings.append(_("Balance check: assets - liabilities - equity = {0}").format(frappe.format(balance_diff, "Currency")))

	days = date_diff(engine.to_date, engine.from_date) + 1
	totals = frappe._dict(
		total_assets=total_assets,
		total_liabilities=total_liabilities,
		total_equity=total_equity,
		**profit,
		ledger_net_income=ledger_net_income,
		operating_cash_flow=ocf,
		capex=capex,
		principal_repayments=principal,
		free_cash_flow=None if ocf is None else ocf - capex,
		balance_check=balance_diff,
	)
	return frappe._dict(
		company=company,
		from_date=str(engine.from_date),
		to_date=str(engine.to_date),
		days=days,
		# False when nothing is posted up to to_date (period before the books start)
		has_data=bool(engine.balances),
		lines=lines,
		totals=totals,
		custom_inputs=compute_custom_inputs(engine, Inputs(v, **totals, days=days), engine.settings),
		warnings=warnings,
	)
