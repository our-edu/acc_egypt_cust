"""Ratios must reproduce the CFO workbook (لوحة_المؤشرات_المالية.xlsx).

Inputs are the workbook's demo figures ("المدخلات" sheet, 2026 vs 2025);
expected values are Excel's own computed results from the "النسب" sheet.

Run: bench --site <site> run-tests --module <app>.financial_kpi.test_ratios
"""

import unittest

from .definitions import RATIOS
from .ratios import Inputs, annualization_factor, compute_ratios, status

# workbook input -> (2026, 2025)
WB = {
	"cash": (8500, 6000),
	"st_investments": (2000, 1500),
	"receivables": (29000, 20500),
	"inventory": (18000, 16500),
	"current_assets": (61000, 47500),
	"fixed_assets": (62000, 58500),
	"total_assets": (129000, 111500),
	"payables": (16000, 14500),
	"st_debt": (9000, 8500),
	"current_liabilities": (30000, 27500),
	"lt_debt": (28000, 26500),
	"total_liabilities": (62000, 57500),
	"total_equity": (67000, 54000),
	"revenue": (150000, 131000),
	"cogs": (102000, 90500),
	"gross_profit": (48000, 40500),
	"opex": (29000, 26000),
	"depreciation": (6500, 6000),
	"ebit": (19000, 14500),
	"ebitda": (25500, 20500),
	"interest": (3800, 3600),
	"other_income": (600, 400),
	"profit_before_tax": (15800, 11300),
	"income_tax": (3550, 2550),
	"net_income": (12250, 8750),
	"operating_cash_flow": (14200, 11000),
	"capex": (9000, 7500),
	"principal_repayments": (7500, 6800),
	"days": (365, 365),
}

# workbook ratio (column C) -> (2026, 2025); None = "—"
EXPECTED = {
	"Current ratio": (2.033333333333333, 1.7272727272727273),
	"Quick ratio": (1.3166666666666667, 1.018181818181818),
	"Cash ratio": (0.35, 0.2727272727272727),
	"Working capital": (31000, 20000),
	"Operating cash flow ratio": (0.47333333333333333, 0.4),
	"Gross margin": (0.32, 0.30916030534351147),
	"Operating margin": (0.12666666666666668, 0.11068702290076336),
	"EBITDA margin": (0.17, 0.15648854961832062),
	"Net margin": (0.08166666666666667, 0.06679389312977099),
	"Return on assets": (0.09496124031007752, 0.07847533632286996),
	"Return on equity": (0.1828358208955224, 0.16203703703703703),
	"Return on capital employed": (0.1919191919191919, 0.17261904761904762),
	"Receivables turnover": (5.172413793103448, 6.390243902439025),
	"Days sales outstanding": (70.56666666666666, 57.11832061068703),
	"Inventory turnover": (5.666666666666667, 5.484848484848484),
	"Days inventory outstanding": (64.41176470588236, 66.54696132596685),
	"Payables turnover": (6.375, 6.241379310344827),
	"Days payables outstanding": (57.254901960784316, 58.48066298342542),
	"Cash conversion cycle": (77.72352941176472, 65.18461895322847),
	"Asset turnover": (1.1627906976744187, 1.1748878923766817),
	"Fixed asset turnover": (2.4193548387096775, 2.2393162393162394),
	"Debt to equity": (0.5522388059701493, 0.6481481481481481),
	"Liabilities to equity": (0.9253731343283582, 1.0648148148148149),
	"Debt ratio": (0.4806201550387597, 0.515695067264574),
	"Equity multiplier": (1.9253731343283582, 2.064814814814815),
	"Net debt": (26500, 27500),
	"Net debt / EBITDA": (1.0392156862745099, 1.3414634146341464),
	"Interest coverage": (5, 4.027777777777778),
	"Debt service coverage": (2.256637168141593, 1.9711538461538463),
	"Free cash flow": (5200, 3500),
	"Cash conversion of earnings": (1.1591836734693877, 1.2571428571428571),
	"Operating cash flow margin": (0.09466666666666666, 0.08396946564885496),
	"Capex / Depreciation": (1.3846153846153846, 1.25),
	"Revenue growth": (0.1450381679389312, None),
	"EBITDA growth": (0.24390243902439024, None),
	"Net income growth": (0.3999999999999999, None),
	"ROE via DuPont": (0.1828358208955224, 0.16203703703703706),
}

# workbook label -> our ratio label (same order as the workbook)
WB_TO_OURS = dict(zip(EXPECTED, RATIOS))


def period(i, **overrides):
	x = Inputs({k: v[i] for k, v in WB.items()})
	x.update(overrides)
	return x


class TestRatios(unittest.TestCase):
	def test_reproduces_workbook(self):
		rows = {r["label"]: r for r in compute_ratios(period(0), period(1))}
		self.assertEqual(len(rows), 37)
		for wb_label, (cur, prev) in EXPECTED.items():
			row = rows[WB_TO_OURS[wb_label]]
			with self.subTest(ratio=wb_label):
				self.assertAlmostEqual(row["current"], cur, places=9)
				if prev is None:
					self.assertIsNone(row["previous"])
				else:
					self.assertAlmostEqual(row["previous"], prev, places=9)
					self.assertAlmostEqual(row["change"], cur - prev, places=9)

	def test_status_uses_workbook_targets(self):
		rows = {r["code"]: r for r in compute_ratios(period(0), period(1))}
		self.assertEqual(rows["current_ratio"]["status"], "good")  # 2.03 >= 1.5
		self.assertEqual(rows["dso"]["status"], "warning")  # 70.6 > 60
		self.assertEqual(rows["receivables_turnover"]["status"], "warning")  # 5.17 < 6
		self.assertIsNone(rows["equity_multiplier"]["status"])  # no target

	def test_missing_inputs_and_zero_denominators(self):
		rows = {r["code"]: r for r in compute_ratios(period(0, current_assets=None, cogs=0, inventory=0, interest=0))}
		self.assertIsNone(rows["current_ratio"]["current"])
		self.assertIsNone(rows["working_capital"]["current"])
		self.assertIsNone(rows["dio"]["current"])
		self.assertIsNone(rows["ccc"]["current"])
		self.assertIsNone(rows["interest_coverage"]["current"])
		self.assertIsNone(rows["revenue_growth"]["current"])  # no previous period
		self.assertIsNotNone(rows["quick_ratio"]["current"])

	def test_annualization_for_partial_periods(self):
		half = period(0, days=181)
		a = annualization_factor(181, True)
		rows = {r["code"]: r for r in compute_ratios(half, settings={"annualize_ytd": 1})}
		self.assertAlmostEqual(rows["roa"]["current"], 12250 * a / 129000)
		self.assertTrue(rows["roa"]["annualized"])
		# margins and day-counts are not scaled
		self.assertAlmostEqual(rows["net_margin"]["current"], 12250 / 150000)
		self.assertAlmostEqual(rows["dso"]["current"], 29000 / 150000 * 181)
		off = {r["code"]: r for r in compute_ratios(half, settings={"annualize_ytd": 0})}
		self.assertAlmostEqual(off["roa"]["current"], 12250 / 129000)

	def test_settings_targets_override_defaults(self):
		settings = {
			"targets": [
				type("Row", (), {"ratio": "Current Ratio", "target": 2.5, "direction": ">=", "show": 1})(),
				type("Row", (), {"ratio": "Inventory Turnover", "target": 0, "direction": "", "show": 0})(),
			]
		}
		rows = {r["code"]: r for r in compute_ratios(period(0), settings=settings)}
		self.assertEqual(rows["current_ratio"]["status"], "warning")  # 2.03 < 2.5
		self.assertIsNone(rows["inventory_turnover"]["status"])
		self.assertEqual(rows["inventory_turnover"]["show"], 0)

	def test_net_debt_to_ebitda_needs_positive_ebitda(self):
		rows = {r["code"]: r for r in compute_ratios(period(0, ebitda=-5000))}
		self.assertIsNone(rows["net_debt_to_ebitda"]["current"])
		self.assertIsNone(rows["net_debt_to_ebitda"]["status"])

	def test_comparison_period_without_data(self):
		empty = period(1, has_data=False)
		rows = {r["code"]: r for r in compute_ratios(period(0), empty)}
		self.assertIsNone(rows["working_capital"]["previous"])
		self.assertIsNone(rows["net_debt"]["previous"])
		self.assertIsNone(rows["revenue_growth"]["current"])
		self.assertIsNotNone(rows["working_capital"]["current"])

	def test_status(self):
		self.assertEqual(status(1, 1, ">="), "good")
		self.assertEqual(status(2, 1, "<="), "warning")
		self.assertIsNone(status(None, 1, ">="))
		self.assertIsNone(status(1, None, ""))
