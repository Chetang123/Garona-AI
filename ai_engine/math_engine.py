import re
import ast
import operator
import sympy as sp

VARIABLES = {n: sp.Symbol(n, real=True) for n in ("x", "y", "z", "t")}
CONSTANTS = {"pi": sp.pi, "e": sp.E}
FUNCTIONS = {n: getattr(sp, n) for n in
             ("sin", "cos", "tan", "asin", "acos", "atan", "exp", "log", "sqrt")}
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub,
             ast.Mult: operator.mul, ast.Div: operator.truediv,
             ast.Pow: operator.pow}


def _build(node):
    """Turn approved syntax into SymPy objects. Nothing is executed with eval."""
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        if abs(node.value) > 10**6:
            raise ValueError("Number is too large.")
        result = sp.Rational(str(node.value))
    elif isinstance(node, ast.Name) and node.id in VARIABLES:
        result = VARIABLES[node.id]
    elif isinstance(node, ast.Name) and node.id in CONSTANTS:
        result = CONSTANTS[node.id]
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _build(node.operand)
        result = -value if isinstance(node.op, ast.USub) else value
    elif isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        left, right = _build(node.left), _build(node.right)
        if isinstance(node.op, ast.Pow) and right.is_number:
            if not bool(abs(right) <= 100):
                raise ValueError("Exponent is too large.")
        result = OPERATORS[type(node.op)](left, right)
    elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
          and node.func.id in FUNCTIONS and len(node.args) == 1
          and not node.keywords):
        result = FUNCTIONS[node.func.id](_build(node.args[0]))
    else:
        raise ValueError("Unsupported expression.")

    if result.has(sp.zoo, sp.nan, sp.oo):
        raise ValueError("Undefined value, such as division by zero.")
    if result.is_Rational and max(abs(result.p), result.q).bit_length() > 4000:
        raise ValueError("Number is too large.")
    return result


def parse(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 200:
        raise ValueError("Expression must be 1 to 200 characters.")
    text = re.sub(r"(?<![A-Za-z_\d.])(\d+(?:\.\d+)?)\s*(?=(?:x|y|z|t|pi|e|sin|cos|tan|exp|log|sqrt)\b|\()", r"\1*", text)
    tree = ast.parse(text.strip().replace("^", "**"), mode="eval")
    return _build(tree.body)


def _numeric_check(expr, derivative, symbol):
    """Compare with a finite-difference estimate. A check, not a proof."""
    others = (expr.free_symbols | derivative.free_symbols) - {symbol}
    fixed = {s: sp.Rational(6, 5) for s in others}
    h = sp.Rational(1, 10**10)
    passed = 0
    for point in (sp.Rational(3, 10), sp.Rational(7, 10), sp.Rational(13, 10)):
        def value(f, at):
            return f.evalf(50, subs={**fixed, symbol: at})
        try:
            estimate = (value(expr, point + h) - value(expr, point - h)) / (2 * h)
            exact = value(derivative, point)
            error = sp.N(abs(estimate - exact))
            limit = sp.Float("1e-8") * max(1, sp.N(abs(exact)))
            if not bool(error <= limit):
                return False
            passed += 1
        except (TypeError, ValueError, ArithmeticError):
            continue
    return passed >= 2


def differentiate(expression, variable="x"):
    try:
        if variable not in VARIABLES:
            raise ValueError("Variable must be x, y, z or t.")
        expr = parse(expression)
        symbol = VARIABLES[variable]
        derivative = sp.diff(expr, symbol)
        return {"ok": True, "result": str(derivative),
                "numerically_checked": _numeric_check(expr, derivative, symbol)}
    except (ValueError, SyntaxError, TypeError, ArithmeticError, RecursionError) as error:
        return {"ok": False, "error": str(error)}


def integrate_indefinite(expression, variable="x"):
    try:
        if variable not in VARIABLES:
            raise ValueError("Variable must be x, y, z or t.")
        expr = parse(expression)
        symbol = VARIABLES[variable]
        result = sp.integrate(expr, symbol)
        if result.has(sp.Integral):
            raise ValueError("Could not solve this integral reliably.")
        if sp.simplify(sp.diff(result, symbol) - expr) == 0:
            check = "symbolic"
        elif _numeric_check(result, expr, symbol):
            check = "numeric only"
        else:
            check = "not verified"
        return {"ok": True, "result": str(result) + " + C", "check": check,
                "note": "Domain restrictions may apply."}
    except (ValueError, SyntaxError, TypeError, ArithmeticError,
            NotImplementedError, RecursionError) as error:
        return {"ok": False, "error": str(error)}


def solve_polynomial(expression, variable="x"):
    """Real solutions of expression = 0."""
    try:
        if variable not in VARIABLES:
            raise ValueError("Variable must be x, y, z or t.")
        expr = parse(expression)
        symbol = VARIABLES[variable]
        if expr.free_symbols != {symbol} or not expr.is_polynomial(symbol):
            raise ValueError("Only one-variable polynomials are supported.")
        poly = sp.Poly(expr, symbol)
        if poly.degree() > 4 or not (poly.domain.is_ZZ or poly.domain.is_QQ):
            raise ValueError("Need degree 4 or less with rational numbers.")
        roots = list(dict.fromkeys(sp.real_roots(poly)))
        return {"ok": True, "result": [str(v) for v in roots],
                "approximate": [str(sp.N(v, 10)) for v in roots],
                "note": "Real solutions only."}
    except (ValueError, SyntaxError, TypeError, ArithmeticError,
            NotImplementedError, RecursionError, sp.PolynomialError) as error:
        return {"ok": False, "error": str(error)}


def integrate_definite(expression, variable, lower, upper):
    try:
        if variable not in VARIABLES:
            raise ValueError("Variable must be x, y, z or t.")
        expr = parse(expression)
        symbol = VARIABLES[variable]
        a, b = parse(lower), parse(upper)
        if expr.free_symbols - {symbol} or a.free_symbols or b.free_symbols:
            raise ValueError("Only one variable and numeric limits are supported.")
        interval = sp.Interval(sp.Min(a, b), sp.Max(a, b))
        domain = sp.calculus.util.continuous_domain(expr, symbol, sp.S.Reals)
        if interval.is_subset(domain) is not True:
            raise ValueError("Function may be undefined inside these limits.")
        exact = sp.integrate(expr, (symbol, a, b))
        if exact.has(sp.Integral, sp.oo, sp.zoo, sp.nan):
            raise ValueError("Could not solve this integral reliably.")
        estimate = sp.Integral(expr, (symbol, a, b)).evalf(20)
        value = exact.evalf(20)
        if not bool(abs(value - estimate) <= 1e-8 * max(1, abs(value))):
            raise ValueError("Numerical check did not agree.")
        return {"ok": True, "result": str(exact),
                "approximate": str(sp.N(value, 10)), "check": "numeric"}
    except (ValueError, SyntaxError, TypeError, ArithmeticError,
            NotImplementedError, RecursionError) as error:
        return {"ok": False, "error": str(error)}


def find_limit(expression, variable, point):
    """Two-sided limit, or a limit at oo / -oo."""
    try:
        if variable not in VARIABLES:
            raise ValueError("Variable must be x, y, z or t.")
        expr = parse(expression)
        symbol = VARIABLES[variable]
        if expr.free_symbols - {symbol}:
            raise ValueError("Only one variable is supported.")
        h = sp.Rational(1, 10**8)
        if point in ("oo", "-oo"):
            sign = 1 if point == "oo" else -1
            target, direction = sign * sp.oo, "-" if sign == 1 else "+"
            samples = [sign / h]
        else:
            target, direction = parse(point), "+-"
            if target.free_symbols:
                raise ValueError("The point must be a number.")
            samples = [target - h, target + h]
        result = sp.limit(expr, symbol, target, direction)
        if not (result.is_real and result.is_finite):
            raise ValueError("No finite limit could be verified.")
        for sample in samples:
            value = expr.evalf(50, subs={symbol: sample})
            if not (value.is_real and bool(
                    abs(value - result.evalf(50)) <= 1e-3 * max(1, abs(result)))):
                raise ValueError("Numerical check did not agree.")
        return {"ok": True, "result": str(result), "check": "numeric"}
    except (ValueError, SyntaxError, TypeError, ArithmeticError,
            NotImplementedError, RecursionError) as error:
        return {"ok": False, "error": str(error)}
