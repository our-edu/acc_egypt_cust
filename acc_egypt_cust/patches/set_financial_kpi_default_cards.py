import frappe

from acc_egypt_cust.financial_kpi.definitions import DEFAULT_CARDS


def execute():
	"""Cards were fixed in code before: keep the same ones for companies that already have settings."""
	for order, ratio in enumerate(DEFAULT_CARDS, start=1):
		frappe.db.set_value(
			"Financial KPI Target",
			{"ratio": ratio},
			{"show_card": 1, "card_order": order},
			update_modified=False,
		)
