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


def get_account_balances(company, from_date, to_date, finance_book=None):
	from_date, to_date = getdate(from_date), getdate(to_date)

	# Same rule as ERPNext's financial statements: entries without a finance book,
	# plus those of the selected (or company default) finance book.
	finance_book = finance_book or frappe.get_cached_value("Company", company, "default_finance_book") or ""
	conditions = [
		"company = %(company)s",
		"is_cancelled = 0",
		"posting_date <= %(to_date)s",
		"ifnull(finance_book, '') in ('', %(finance_book)s)",
	]

	in_period = (
		"posting_date >= %(from_date)s"
		" and voucher_type != 'Period Closing Voucher'"
		" and ifnull(is_opening, 'No') = 'No'"
	)

	rows = frappe.db.sql(
		f"""
		select
			account,
			sum(debit - credit) as closing,
			sum(case when {in_period} then debit else 0 end) as debit,
			sum(case when {in_period} then credit else 0 end) as credit
		from `tabGL Entry`
		where {" and ".join(conditions)}
		group by account
		""",
		{"company": company, "from_date": from_date, "to_date": to_date, "finance_book": finance_book},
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
