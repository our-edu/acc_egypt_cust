"""The 37 ratios of the CFO workbook ("النسب" sheet), computed from line inputs.

compute_ratios(current, previous, settings) returns one row per ratio with the
current and previous value, change, target, direction and status, like the
workbook's columns D..I. A ratio whose inputs are missing or whose denominator
is zero is None (the workbook's "—").
"""

from frappe.utils import flt

from .definitions import RATIOS

FULL_YEAR_DAYS = 365


class Missing(Exception):
	pass


def div(a, b):
	if a is None or b is None or not flt(b, 9):
		raise Missing
	return a / b


def growth(cur, prev):
	if cur is None or prev is None or not flt(prev, 9):
		raise Missing
	# abs() keeps the sign meaningful when the previous value was negative
	return (cur - prev) / abs(prev)


def need(*values):
	if any(v is None for v in values):
		raise Missing


def positive(value):
	if value is None or value <= 0:
		raise Missing
	return value


# code -> (fmt, annualize, formula(x, p, a), formula_ar, explain_ar)
#   x: current inputs, p: previous inputs (growth only), a: annualization factor
#   fmt: ratio | percent | days | amount
#   annualize: period flows are scaled to a full year (x a) when divided by balances
RATIO_FORMULAS = {
	# ---------------------------------------------------------------- Liquidity
	"current_ratio": ("ratio", False, lambda x, p, a: div(x.current_assets, x.current_liabilities),
		"الأصول المتداولة ÷ الالتزامات المتداولة",
		"قدرة الشركة على سداد التزامات السنة من أصولها المتداولة. أقل من 1 = ضغط سيولة، والارتفاع الشديد قد يعني أموالًا معطّلة."),
	"quick_ratio": ("ratio", False, lambda x, p, a: div(x.cash + x.st_investments + x.receivables, x.current_liabilities),
		"(النقدية + الاستثمارات القصيرة + العملاء) ÷ الالتزامات المتداولة",
		"نفس فكرة نسبة التداول بعد استبعاد المخزون لأنه الأبطأ تحويلًا لنقدية."),
	"cash_ratio": ("ratio", False, lambda x, p, a: div(x.cash + x.st_investments, x.current_liabilities),
		"(النقدية + الاستثمارات القصيرة) ÷ الالتزامات المتداولة",
		"أقسى مقياس سيولة: القدرة على السداد فورًا من النقدية."),
	"working_capital": ("amount", False, lambda x, p, a: (need(x.current_assets, x.current_liabilities), x.current_assets - x.current_liabilities)[1],
		"الأصول المتداولة − الالتزامات المتداولة",
		"الفائض اللي بيمول التشغيل اليومي. سالب = أصول متداولة بتتمول بديون قصيرة."),
	"ocf_ratio": ("ratio", True, lambda x, p, a: div(x.operating_cash_flow and x.operating_cash_flow * a, x.current_liabilities),
		"التدفق النقدي التشغيلي ÷ الالتزامات المتداولة",
		"هل النقدية الناتجة من التشغيل تغطي ديون السنة؟"),
	# ------------------------------------------------------------ Profitability
	"gross_margin": ("percent", False, lambda x, p, a: div(x.gross_profit, x.revenue),
		"مجمل الربح ÷ الإيرادات",
		"الربح بعد تكلفة المبيعات. انخفاضه = ضغط على الأسعار أو ارتفاع في التكلفة."),
	"operating_margin": ("percent", False, lambda x, p, a: div(x.ebit, x.revenue),
		"EBIT ÷ الإيرادات",
		"كفاءة التشغيل قبل الفوائد والضرائب."),
	"ebitda_margin": ("percent", False, lambda x, p, a: div(x.ebitda, x.revenue),
		"EBITDA ÷ الإيرادات",
		"الربحية التشغيلية قبل الإهلاك، مناسب للمقارنة بين الشركات والقطاعات."),
	"net_margin": ("percent", False, lambda x, p, a: div(x.net_income, x.revenue),
		"صافي الربح ÷ الإيرادات",
		"كم يتبقى ربحًا من كل وحدة إيراد بعد كل المصروفات."),
	"roa": ("percent", True, lambda x, p, a: div(x.net_income * a, x.total_assets),
		"صافي الربح ÷ إجمالي الأصول",
		"كفاءة استخدام الأصول في توليد الربح."),
	"roe": ("percent", True, lambda x, p, a: div(x.net_income * a, x.total_equity),
		"صافي الربح ÷ حقوق الملكية",
		"العائد على أموال الملاك. لو ارتفع بسبب الاقتراض الزائد يستحق الحذر."),
	"roce": ("percent", True, lambda x, p, a: div(x.ebit * a, (need(x.current_liabilities), x.total_assets - x.current_liabilities)[1]),
		"EBIT ÷ (إجمالي الأصول − الالتزامات المتداولة)",
		"العائد على رأس المال طويل الأجل (ملكية + ديون طويلة)."),
	# --------------------------------------------------------------- Efficiency
	"receivables_turnover": ("ratio", True, lambda x, p, a: div(x.revenue * a, x.receivables),
		"الإيرادات ÷ العملاء",
		"كم مرة تُحصَّل الذمم في السنة (بافتراض إن الإيرادات آجلة)."),
	"dso": ("days", False, lambda x, p, a: div(x.receivables, x.revenue) * x.days,
		"العملاء ÷ الإيرادات × عدد الأيام",
		"أيام التحصيل. ارتفاعه = تأخر تحصيل وضغط على السيولة."),
	"inventory_turnover": ("ratio", True, lambda x, p, a: div(x.cogs * a, x.inventory),
		"تكلفة المبيعات ÷ المخزون",
		"سرعة تصريف المخزون."),
	"dio": ("days", False, lambda x, p, a: div(x.inventory, x.cogs) * x.days,
		"المخزون ÷ تكلفة المبيعات × عدد الأيام",
		"كم يوم يبقى المخزون قبل البيع."),
	"payables_turnover": ("ratio", True, lambda x, p, a: div(x.cogs * a, x.payables),
		"تكلفة المبيعات ÷ الموردين",
		"سرعة السداد للموردين (التكلفة بديل للمشتريات)."),
	"dpo": ("days", False, lambda x, p, a: div(x.payables, x.cogs) * x.days,
		"الموردين ÷ تكلفة المبيعات × عدد الأيام",
		"أعلى = تمويل من الموردين، لكن بحدود العلاقة معهم."),
	"ccc": ("days", False, lambda x, p, a: (div(x.receivables, x.revenue) + div(x.inventory, x.cogs) - div(x.payables, x.cogs)) * x.days,
		"DSO + DIO − DPO",
		"الأيام اللي فيها النقدية محبوسة في دورة التشغيل. كل ما قلّت كان أفضل."),
	"asset_turnover": ("ratio", True, lambda x, p, a: div(x.revenue * a, x.total_assets),
		"الإيرادات ÷ إجمالي الأصول",
		"كم وحدة إيراد من كل وحدة أصول."),
	"fixed_asset_turnover": ("ratio", True, lambda x, p, a: div(x.revenue * a, x.fixed_assets),
		"الإيرادات ÷ صافي الأصول الثابتة",
		"كفاءة استغلال المباني والمعدات."),
	# ----------------------------------------------------------------- Leverage
	"debt_to_equity": ("ratio", False, lambda x, p, a: div(x.st_debt + x.lt_debt, x.total_equity),
		"(قروض قصيرة + طويلة) ÷ حقوق الملكية",
		"حجم الاقتراض مقابل أموال الملاك."),
	"liabilities_to_equity": ("ratio", False, lambda x, p, a: div(x.total_liabilities, x.total_equity),
		"إجمالي الالتزامات ÷ حقوق الملكية",
		"نفس الفكرة لكن بكل الالتزامات."),
	"debt_ratio": ("percent", False, lambda x, p, a: div(x.total_liabilities, x.total_assets),
		"إجمالي الالتزامات ÷ إجمالي الأصول",
		"نسبة الأصول الممولة بالالتزامات."),
	"equity_multiplier": ("ratio", False, lambda x, p, a: div(x.total_assets, x.total_equity),
		"إجمالي الأصول ÷ حقوق الملكية",
		"مقياس الرفع المالي، وأحد مكونات DuPont."),
	"net_debt": ("amount", False, lambda x, p, a: x.st_debt + x.lt_debt - x.cash - x.st_investments,
		"إجمالي القروض − (النقدية + الاستثمارات القصيرة)",
		"المديونية الفعلية بعد خصم السيولة المتاحة."),
	# not meaningful when EBITDA is a loss
	"net_debt_to_ebitda": ("ratio", True, lambda x, p, a: div(x.st_debt + x.lt_debt - x.cash - x.st_investments, positive(x.ebitda) * a),
		"صافي الدين ÷ EBITDA",
		"كم سنة من الأرباح التشغيلية يلزم لسداد صافي الدين."),
	"interest_coverage": ("ratio", False, lambda x, p, a: div(x.ebit, x.interest),
		"EBIT ÷ مصروف الفوائد",
		"قدرة الأرباح على تغطية الفوائد. أقل من 1.5 = خطر."),
	"dscr": ("ratio", False, lambda x, p, a: div(x.ebitda, x.interest + x.principal_repayments),
		"EBITDA ÷ (الفوائد + أقساط أصل الدين)",
		"قدرة التشغيل على سداد الفوائد والأقساط. البنوك غالبًا تطلب 1.25 أو أكثر."),
	# ---------------------------------------------------------------- Cash flow
	"fcf": ("amount", False, lambda x, p, a: (need(x.operating_cash_flow), x.operating_cash_flow - x.capex)[1],
		"التدفق التشغيلي − النفقات الرأسمالية",
		"النقدية المتاحة بعد الاستثمار، للتوزيعات أو سداد الديون."),
	"earnings_quality": ("ratio", False, lambda x, p, a: div(x.operating_cash_flow, x.net_income),
		"التدفق التشغيلي ÷ صافي الربح",
		"أقل من 1 = أرباح دفترية غير متحصّلة نقدًا."),
	"ocf_margin": ("percent", False, lambda x, p, a: div(x.operating_cash_flow, x.revenue),
		"التدفق التشغيلي ÷ الإيرادات",
		"كم وحدة نقدية تشغيلية من كل وحدة إيراد."),
	"capex_to_depreciation": ("ratio", False, lambda x, p, a: div(x.capex, x.depreciation),
		"النفقات الرأسمالية ÷ الإهلاك",
		"أعلى من 1 = توسع، أقل = الأصول تُستهلك أسرع من تجديدها."),
	# ------------------------------------------------------------------- Growth
	"revenue_growth": ("percent", False, lambda x, p, a: growth(x.revenue, p and p.revenue),
		"(الإيرادات الحالية ÷ السابقة) − 1",
		"اتجاه حجم النشاط."),
	"ebitda_growth": ("percent", False, lambda x, p, a: growth(x.ebitda, p and p.ebitda),
		"(EBITDA الحالي ÷ السابق) − 1",
		"هل الربحية التشغيلية تنمو أسرع من الإيرادات؟"),
	"net_income_growth": ("percent", False, lambda x, p, a: growth(x.net_income, p and p.net_income),
		"(صافي الربح الحالي ÷ السابق) − 1",
		"اتجاه الربح النهائي."),
	# ------------------------------------------------------------------- DuPont
	"roe_dupont": ("percent", True, lambda x, p, a: div(x.net_income, x.revenue) * div(x.revenue * a, x.total_assets) * div(x.total_assets, x.total_equity),
		"هامش الصافي × دوران الأصول × مضاعف الملكية",
		"يفسّر مصدر العائد على الملكية: ربحية أم كفاءة أصول أم رفع مالي. لازم يساوي ROE."),
}

GROWTH = ("revenue_growth", "ebitda_growth", "net_income_growth")


class Inputs(dict):
	__getattr__ = dict.get


def flatten(inputs):
	"""lines.get_inputs() result -> flat Inputs used by the formulas."""
	x = Inputs({code: line.value for code, line in inputs.lines.items()})
	x.update(inputs.totals)
	x.update({i.code: i.value for i in inputs.get("custom_inputs") or []})
	x["days"] = inputs.days
	x["has_data"] = inputs.has_data
	return x


def annualization_factor(days, enabled):
	if not enabled or not days or days >= FULL_YEAR_DAYS:
		return 1.0
	return FULL_YEAR_DAYS / days


def evaluate(code, x, p, annualize):
	fmt, annualized, fn, _f, _e = RATIO_FORMULAS[code]
	a = annualization_factor(x.days, annualize) if annualized else 1.0
	try:
		return fn(x, p, a)
	except (Missing, TypeError):
		return None


def status(value, target, direction):
	if value is None or target is None or direction not in (">=", "<="):
		return None
	ok = value >= target if direction == ">=" else value <= target
	return "good" if ok else "warning"


def get_targets(settings):
	"""ratio code -> (target, direction, show); settings rows override workbook defaults."""
	targets = {d["code"]: (d["target"], d["direction"], 1) for d in RATIOS.values()}
	for row in (settings or {}).get("targets") or []:
		d = RATIOS.get(row.ratio)
		if d:
			targets[d["code"]] = (row.target if row.direction else None, row.direction or "", row.show)
	return targets


def compute_ratios(current, previous=None, settings=None, before_previous=None):
	"""current / previous / before_previous: Inputs (see flatten()).

	before_previous is only used for the previous column of the growth ratios.
	"""
	annualize = bool((settings or {}).get("annualize_ytd", 1))
	targets = get_targets(settings)
	# a period before the books start has no figures, not zero figures
	if previous is not None and previous.get("has_data") is False:
		previous = None
	if before_previous is not None and before_previous.get("has_data") is False:
		before_previous = None
	rows = []
	for label, d in RATIOS.items():
		code = d["code"]
		fmt, annualized, _fn, formula_ar, explain_ar = RATIO_FORMULAS[code]
		cur = evaluate(code, current, previous, annualize)
		prev = None
		if previous is not None and (code not in GROWTH or before_previous is not None):
			prev = evaluate(code, previous, before_previous, annualize)
		target, direction, show = targets[code]
		rows.append(
			{
				"code": code,
				"label": label,
				"label_ar": d["label_ar"],
				"group": d["group"],
				"fmt": fmt,
				"annualized": annualized and annualization_factor(current.days, annualize) != 1.0,
				"current": cur,
				"previous": prev,
				"change": cur - prev if cur is not None and prev is not None else None,
				"target": target,
				"direction": direction,
				"status": status(cur, target, direction),
				"show": show,
				"formula_ar": formula_ar,
				"explain_ar": explain_ar,
			}
		)
	return rows
