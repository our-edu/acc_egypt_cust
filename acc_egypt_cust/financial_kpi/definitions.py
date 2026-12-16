"""Fixed definitions for the Financial KPI dashboard.

Lines are the inputs of the ratios (the "المدخلات" sheet of the CFO workbook).
Their values come from the accounts mapped in Financial KPI Settings > Account Map.
Ratio codes/labels/default targets mirror the "النسب" sheet.
"""

BALANCE_SHEET = "Balance Sheet"  # closing balance at to_date
PROFIT_AND_LOSS = "Profit and Loss"  # movement within the period

# label (stored in Account Map.line) -> definition
LINES = {
	"Cash and Cash Equivalents": {"code": "cash", "label_ar": "النقدية وما في حكمها", "root_types": ["Asset"], "kind": BALANCE_SHEET},
	"Short-term Investments": {"code": "st_investments", "label_ar": "استثمارات قصيرة الأجل", "root_types": ["Asset"], "kind": BALANCE_SHEET},
	"Accounts Receivable": {"code": "receivables", "label_ar": "العملاء (الذمم المدينة)", "root_types": ["Asset"], "kind": BALANCE_SHEET},
	"Inventory": {"code": "inventory", "label_ar": "المخزون", "root_types": ["Asset"], "kind": BALANCE_SHEET},
	"Total Current Assets": {"code": "current_assets", "label_ar": "إجمالي الأصول المتداولة", "root_types": ["Asset"], "kind": BALANCE_SHEET},
	"Net Fixed Assets": {"code": "fixed_assets", "label_ar": "صافي الأصول الثابتة", "root_types": ["Asset"], "kind": BALANCE_SHEET},
	"Accounts Payable": {"code": "payables", "label_ar": "الموردين", "root_types": ["Liability"], "kind": BALANCE_SHEET},
	"Short-term Debt": {"code": "st_debt", "label_ar": "قروض قصيرة الأجل", "root_types": ["Liability"], "kind": BALANCE_SHEET},
	"Total Current Liabilities": {"code": "current_liabilities", "label_ar": "إجمالي الالتزامات المتداولة", "root_types": ["Liability"], "kind": BALANCE_SHEET},
	"Long-term Debt": {"code": "lt_debt", "label_ar": "قروض طويلة الأجل", "root_types": ["Liability"], "kind": BALANCE_SHEET},
	"Revenue": {"code": "revenue", "label_ar": "الإيرادات", "root_types": ["Income"], "kind": PROFIT_AND_LOSS},
	"Other Income": {"code": "other_income", "label_ar": "إيرادات أخرى", "root_types": ["Income"], "kind": PROFIT_AND_LOSS},
	"Cost of Goods Sold": {"code": "cogs", "label_ar": "تكلفة المبيعات", "root_types": ["Expense"], "kind": PROFIT_AND_LOSS},
	"Operating Expenses": {"code": "opex", "label_ar": "المصروفات التشغيلية", "root_types": ["Expense"], "kind": PROFIT_AND_LOSS},
	"Depreciation and Amortization": {"code": "depreciation", "label_ar": "الإهلاك والاستهلاك", "root_types": ["Expense"], "kind": PROFIT_AND_LOSS},
	"Interest Expense": {"code": "interest", "label_ar": "مصروف الفوائد", "root_types": ["Expense"], "kind": PROFIT_AND_LOSS},
	"Income Tax": {"code": "income_tax", "label_ar": "ضريبة الدخل / الزكاة", "root_types": ["Expense"], "kind": PROFIT_AND_LOSS},
}

# label (stored in Target.ratio) -> definition. target None = no default target.
RATIOS = {
	"Current Ratio": {"code": "current_ratio", "label_ar": "نسبة التداول", "group": "Liquidity", "target": 1.5, "direction": ">="},
	"Quick Ratio": {"code": "quick_ratio", "label_ar": "نسبة السيولة السريعة", "group": "Liquidity", "target": 1, "direction": ">="},
	"Cash Ratio": {"code": "cash_ratio", "label_ar": "نسبة النقدية", "group": "Liquidity", "target": 0.2, "direction": ">="},
	"Working Capital": {"code": "working_capital", "label_ar": "رأس المال العامل", "group": "Liquidity", "target": 0, "direction": ">="},
	"Operating Cash Flow Ratio": {"code": "ocf_ratio", "label_ar": "نسبة التدفق التشغيلي للالتزامات", "group": "Liquidity", "target": 0.4, "direction": ">="},
	"Gross Margin": {"code": "gross_margin", "label_ar": "هامش مجمل الربح", "group": "Profitability", "target": 0.3, "direction": ">="},
	"Operating Margin": {"code": "operating_margin", "label_ar": "هامش الربح التشغيلي", "group": "Profitability", "target": 0.1, "direction": ">="},
	"EBITDA Margin": {"code": "ebitda_margin", "label_ar": "هامش EBITDA", "group": "Profitability", "target": 0.15, "direction": ">="},
	"Net Margin": {"code": "net_margin", "label_ar": "هامش صافي الربح", "group": "Profitability", "target": 0.08, "direction": ">="},
	"Return on Assets": {"code": "roa", "label_ar": "العائد على الأصول ROA", "group": "Profitability", "target": 0.08, "direction": ">="},
	"Return on Equity": {"code": "roe", "label_ar": "العائد على حقوق الملكية ROE", "group": "Profitability", "target": 0.15, "direction": ">="},
	"Return on Capital Employed": {"code": "roce", "label_ar": "العائد على رأس المال المستثمر ROCE", "group": "Profitability", "target": 0.12, "direction": ">="},
	"Receivables Turnover": {"code": "receivables_turnover", "label_ar": "دوران العملاء", "group": "Efficiency", "target": 6, "direction": ">="},
	"Days Sales Outstanding": {"code": "dso", "label_ar": "متوسط فترة التحصيل DSO", "group": "Efficiency", "target": 60, "direction": "<="},
	"Inventory Turnover": {"code": "inventory_turnover", "label_ar": "دوران المخزون", "group": "Efficiency", "target": 5, "direction": ">="},
	"Days Inventory Outstanding": {"code": "dio", "label_ar": "أيام بقاء المخزون DIO", "group": "Efficiency", "target": 75, "direction": "<="},
	"Payables Turnover": {"code": "payables_turnover", "label_ar": "دوران الموردين", "group": "Efficiency", "target": None, "direction": ""},
	"Days Payables Outstanding": {"code": "dpo", "label_ar": "متوسط فترة السداد DPO", "group": "Efficiency", "target": None, "direction": ""},
	"Cash Conversion Cycle": {"code": "ccc", "label_ar": "دورة التحويل النقدي CCC", "group": "Efficiency", "target": 90, "direction": "<="},
	"Asset Turnover": {"code": "asset_turnover", "label_ar": "دوران إجمالي الأصول", "group": "Efficiency", "target": 1, "direction": ">="},
	"Fixed Asset Turnover": {"code": "fixed_asset_turnover", "label_ar": "دوران الأصول الثابتة", "group": "Efficiency", "target": 2, "direction": ">="},
	"Debt to Equity": {"code": "debt_to_equity", "label_ar": "الدين إلى حقوق الملكية", "group": "Leverage", "target": 1, "direction": "<="},
	"Liabilities to Equity": {"code": "liabilities_to_equity", "label_ar": "إجمالي الالتزامات إلى الملكية", "group": "Leverage", "target": 1.5, "direction": "<="},
	"Debt Ratio": {"code": "debt_ratio", "label_ar": "نسبة الدين", "group": "Leverage", "target": 0.6, "direction": "<="},
	"Equity Multiplier": {"code": "equity_multiplier", "label_ar": "مضاعف حقوق الملكية", "group": "Leverage", "target": None, "direction": ""},
	"Net Debt": {"code": "net_debt", "label_ar": "صافي الدين", "group": "Leverage", "target": None, "direction": ""},
	"Net Debt to EBITDA": {"code": "net_debt_to_ebitda", "label_ar": "صافي الدين ÷ EBITDA", "group": "Leverage", "target": 3, "direction": "<="},
	"Interest Coverage": {"code": "interest_coverage", "label_ar": "تغطية الفوائد", "group": "Leverage", "target": 3, "direction": ">="},
	"Debt Service Coverage": {"code": "dscr", "label_ar": "تغطية خدمة الدين DSCR", "group": "Leverage", "target": 1.25, "direction": ">="},
	"Free Cash Flow": {"code": "fcf", "label_ar": "التدفق النقدي الحر", "group": "Cash Flow", "target": 0, "direction": ">="},
	"Cash Conversion of Earnings": {"code": "earnings_quality", "label_ar": "جودة الأرباح (تشغيلي ÷ صافي الربح)", "group": "Cash Flow", "target": 1, "direction": ">="},
	"Operating Cash Flow Margin": {"code": "ocf_margin", "label_ar": "هامش التدفق التشغيلي", "group": "Cash Flow", "target": 0.08, "direction": ">="},
	"Capex to Depreciation": {"code": "capex_to_depreciation", "label_ar": "النفقات الرأسمالية إلى الإهلاك", "group": "Cash Flow", "target": None, "direction": ""},
	"Revenue Growth": {"code": "revenue_growth", "label_ar": "نمو الإيرادات", "group": "Growth", "target": 0.05, "direction": ">="},
	"EBITDA Growth": {"code": "ebitda_growth", "label_ar": "نمو EBITDA", "group": "Growth", "target": 0.05, "direction": ">="},
	"Net Income Growth": {"code": "net_income_growth", "label_ar": "نمو صافي الربح", "group": "Growth", "target": 0.05, "direction": ">="},
	"ROE via DuPont": {"code": "roe_dupont", "label_ar": "ROE من DuPont", "group": "DuPont", "target": None, "direction": ""},
}

# Ratios shown as cards by default, in order (the workbook's "لوحة المدير" sheet).
DEFAULT_CARDS = (
	"Current Ratio", "Quick Ratio", "Net Margin", "Return on Equity",
	"Days Sales Outstanding", "Cash Conversion Cycle", "Debt to Equity", "Interest Coverage",
	"EBITDA Margin", "Free Cash Flow", "Revenue Growth", "Debt Service Coverage",
)

# dashboard section -> Financial KPI Settings check field
SECTIONS = {
	"trend": "show_trend_chart",
	"margins": "show_margins_chart",
	"liquidity": "show_liquidity_chart",
	"cycle": "show_cycle_chart",
	"leverage": "show_leverage_chart",
	"inputs": "show_inputs",
}


def default_card(label):
	"""(show_card, card_order) of a ratio the settings say nothing about."""
	return (1, DEFAULT_CARDS.index(label) + 1) if label in DEFAULT_CARDS else (0, 0)

# totals and derived figures custom equations can use (lines.get_inputs) -> (label, label_ar)
EQUATION_TOTALS = {
	"total_assets": ("Total Assets", "إجمالي الأصول"),
	"total_liabilities": ("Total Liabilities", "إجمالي الالتزامات"),
	"total_equity": ("Total Equity", "إجمالي حقوق الملكية"),
	"gross_profit": ("Gross Profit", "مجمل الربح"),
	"ebit": ("EBIT", "EBIT"),
	"ebitda": ("EBITDA", "EBITDA"),
	"profit_before_tax": ("Profit Before Tax", "الربح قبل الضريبة"),
	"net_income": ("Net Income", "صافي الربح"),
	"operating_cash_flow": ("Operating Cash Flow", "التدفق النقدي التشغيلي"),
	"capex": ("Capital Expenditure", "النفقات الرأسمالية"),
	"principal_repayments": ("Principal Repayments", "سداد أصل القروض"),
	"free_cash_flow": ("Free Cash Flow", "التدفق النقدي الحر"),
}
