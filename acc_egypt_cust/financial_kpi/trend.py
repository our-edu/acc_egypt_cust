"""Revenue and net income by month, for the dashboard's trend chart.

Uses the same lines (Account Map and defaults) as the ratios, so the months of a
period add up to the period's revenue and net income on the dashboard.
"""

from frappe.utils import add_months, get_first_day, getdate, nowdate

from .balances import get_monthly_movements
from .lines import LineEngine, profit_totals

MONTHS = 12


def trend_period(to_date, today=None):
	"""The 12 months ending with the month of to_date, without the days still to come."""
	end = min(getdate(to_date), getdate(today or nowdate()))
	return getdate(add_months(get_first_day(end), 1 - MONTHS)), end


def get_monthly_trend(company, to_date, settings=None):
	from_date, to_date = trend_period(to_date)
	movements = get_monthly_movements(company, from_date, to_date)
	engine = LineEngine(company, from_date, to_date, settings, balances={})
	return {
		"from_date": str(from_date),
		"to_date": str(to_date),
		"has_data": bool(movements),
		"months": monthly_totals(engine, movements, from_date),
	}


def monthly_totals(engine, movements, from_date):
	"""One row per month, with zeros for the months nothing is posted in."""
	rows = []
	for i in range(MONTHS):
		month = getdate(add_months(from_date, i)).strftime("%Y-%m")
		engine.balances = movements.get(month) or {}
		v = {code: line.value for code, line in engine.compute().items()}
		rows.append({"month": month, "revenue": v["revenue"], "net_income": profit_totals(v)["net_income"]})
	return rows
