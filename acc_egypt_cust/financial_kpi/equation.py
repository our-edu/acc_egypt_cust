"""Equations of custom figures, e.g. "(revenue - cogs) / revenue * 100".

Users type these, so they are never run as Python: the text is parsed and only
numbers, known names, + - * / and abs/min/max are evaluated. Anything else is
rejected when the settings are saved.
"""

import ast
import math
import operator

from frappe import _

from .definitions import EQUATION_TOTALS, LINES
from .ratios import Missing, annualization_factor, div

MAX_LENGTH = 500
PREVIOUS = "prev_"
FUNCTIONS = {"abs": (abs, 1, 1), "min": (min, 2, None), "max": (max, 2, None)}  # fn, min args, max args
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: div}
# symbols people paste from documents
SYMBOLS = str.maketrans({"×": "*", "÷": "/", "−": "-", "–": "-"})


class EquationError(ValueError):
	pass


def get_names(settings=None):
	"""name -> (label, label_ar) of everything an equation can use, without the prev_ variants."""
	names = {d["code"]: (label, d["label_ar"]) for label, d in LINES.items()}
	names.update(EQUATION_TOTALS)
	names["days"] = ("Days in the period", "عدد أيام الفترة")
	names["annual"] = ("Full-year factor (365 / days)", "معامل التحويل السنوي (365 ÷ الأيام)")
	for row in (settings or {}).get("custom_inputs") or []:
		names[row.code] = (row.input_name, row.input_name_ar or row.input_name)
	return names


def parse(equation, known=None, previous=True):
	"""Return (expression, names used). Raises EquationError with a message for the user.

	known: the names that can be used (get_names()), previous: whether their prev_ variants can be.
	"""
	text = " ".join((equation or "").translate(SYMBOLS).lower().split())
	if not text:
		raise EquationError(_("Enter an equation"))
	if len(text) > MAX_LENGTH:
		raise EquationError(_("The equation is longer than {0} characters").format(MAX_LENGTH))
	try:
		expression = ast.parse(text, mode="eval").body
	except (SyntaxError, ValueError, RecursionError, MemoryError):
		raise EquationError(_("The equation is not written correctly, check the operators and brackets")) from None
	names = set()
	_check(expression, names, get_names() if known is None else known, previous)
	return expression, names


def _check(node, names, known, previous):
	if isinstance(node, ast.Constant) and type(node.value) in (int, float):
		return
	if isinstance(node, ast.Name):
		if node.id not in known and not (
			previous
			and node.id.startswith(PREVIOUS)
			and node.id.removeprefix(PREVIOUS) in known
			and node.id != PREVIOUS + "annual"
		):
			raise EquationError(_("Unknown name {0}").format(node.id))
		names.add(node.id)
		return
	if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
		_check(node.left, names, known, previous)
		_check(node.right, names, known, previous)
		return
	if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
		_check(node.operand, names, known, previous)
		return
	if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS:
		_fn, least, most = FUNCTIONS[node.func.id]
		if node.keywords or len(node.args) < least or (most and len(node.args) > most):
			raise EquationError(_("Wrong number of values in {0}()").format(node.func.id))
		for arg in node.args:
			_check(arg, names, known, previous)
		return
	raise EquationError(_("Only numbers, the listed names, + - * / ( ) and abs, min, max can be used"))


def evaluate(expression, x, p=None, annualize=True):
	"""Value of a parsed equation, or None when an input is missing or a division is by zero.

	x: Inputs of the period, p: Inputs of the period before it (prev_ names).
	"""

	def value(node):
		if isinstance(node, ast.Constant):
			return float(node.value)
		if isinstance(node, ast.Name):
			if node.id == "annual":
				return annualization_factor(x.days, annualize)
			source, name = (p or {}, node.id.removeprefix(PREVIOUS)) if node.id.startswith(PREVIOUS) else (x, node.id)
			if source.get(name) is None:
				raise Missing
			return float(source.get(name))
		if isinstance(node, ast.BinOp):
			return OPERATORS[type(node.op)](value(node.left), value(node.right))
		if isinstance(node, ast.UnaryOp):
			return -value(node.operand) if isinstance(node.op, ast.USub) else value(node.operand)
		return FUNCTIONS[node.func.id][0](*[value(arg) for arg in node.args])

	try:
		result = value(expression)
	except (Missing, OverflowError):
		return None
	return result if math.isfinite(result) else None
