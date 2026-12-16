"""Per-account balances from GL Entry for one company and one period.

For every leaf account that has GL entries up to `to_date` it returns:

- closing: debit - credit of all entries up to to_date. Includes Period Closing
  Voucher rows, so P&L accounts carry only the profit not yet closed into
  equity, and equity carries what was closed. Summing both gives correct equity
  whether or not the year has been closed.
- debit / credit: entries within [from_date, to_date], excluding Period Closing
  Voucher rows and opening entries, i.e. the period's real activity.
- opening: closing - (debit - credit), the balance the period started from.
"""

import frappe
from frappe.utils import flt, getdate


# Same rule as ERPNext's financial statements: entries without a finance book,
# plus those of the selected (or company default) finance book.
CONDITIONS = """company = %(company)s
	and is_cancelled = 0
	and posting_date <= %(to_date)s
	and ifnull(finance_book, '') in ('', %(finance_book)s)"""
IN_PERIOD = """posting_date >= %(from_date)s
	and voucher_type != 'Period Closing Voucher'
	and ifnull(is_opening, 'No') = 'No'"""


def _values(company, from_date, to_date, finance_book):
	return {
		"company": company,
		"from_date": getdate(from_date),
		"to_date": getdate(to_date),
		"finance_book": finance_book
		or frappe.get_cached_value("Company", company, "default_finance_book")
		or "",
	}


def get_account_balances(company, from_date, to_date, finance_book=None):
	values = _values(company, from_date, to_date, finance_book)

	rows = frappe.db.sql(
		f"""
		select
			account,
			sum(debit - credit) as closing,
			sum(case when {IN_PERIOD} then debit else 0 end) as debit,
			sum(case when {IN_PERIOD} then credit else 0 end) as credit
		from `tabGL Entry`
		where {CONDITIONS}
		group by account
		""",
		values,
		as_dict=True,
	)

	balances = {}
	for r in rows:
		closing, debit, credit = flt(r.closing), flt(r.debit), flt(r.credit)
		balances[r.account] = frappe._dict(
			closing=closing,
			debit=debit,
			credit=credit,
			movement=debit - credit,
			opening=closing - (debit - credit),
		)
	return balances


def get_monthly_movements(company, from_date, to_date, finance_book=None):
	"""Activity of the income and expense accounts by month: {"YYYY-MM": {account: {movement}}}."""
	rows = frappe.db.sql(
		f"""
		select
			account,
			year(posting_date) as year,
			month(posting_date) as month,
			sum(debit - credit) as movement
		from `tabGL Entry`
		where {CONDITIONS}
			and {IN_PERIOD}
			and account in (
				select name from `tabAccount`
				where company = %(company)s and root_type in ('Income', 'Expense')
			)
		group by account, year(posting_date), month(posting_date)
		""",
		_values(company, from_date, to_date, finance_book),
		as_dict=True,
	)
	months = {}
	for r in rows:
		month = months.setdefault(f"{r.year:04d}-{r.month:02d}", {})
		month[r.account] = frappe._dict(movement=flt(r.movement), closing=0.0, opening=0.0)
	return months
