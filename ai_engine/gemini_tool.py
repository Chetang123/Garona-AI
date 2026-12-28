from ai_engine.safe_runner import run_calculation


def calculate_calculus(operation: str, expression: str, variable: str,
                       lower: str, upper: str) -> dict:
    """Do a verified calculation.

    Args:
        operation: "differentiate", "integrate" (indefinite), "limit", "definite"
            (definite integral) or "solve" (real roots of a polynomial up to
            degree 4; give the left side of expression = 0).
        expression: For example "x^2*sin(x)". Use * for multiplication.
        variable: x, y, z or t.
        lower: Lower limit for "definite". For operation "limit", the point
            approached (a number, "oo" or "-oo"). Otherwise an empty string.
        upper: Upper limit for "definite", otherwise an empty string.

    If ok is false, say the calculator could not verify the problem.
    """
    result = run_calculation(operation, expression, variable,
                             lower=lower, upper=upper)
    print("CALCULATOR:", operation, result.get("ok"), repr(expression), result.get("error"), flush=True)
    return result
