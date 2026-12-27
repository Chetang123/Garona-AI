from ai_engine.safe_runner import run_calculation


def calculate_calculus(operation: str, expression: str, variable: str) -> dict:
    """Differentiate or indefinitely integrate a maths expression.

    Args:
        operation: "differentiate", "integrate" or "solve" (real roots of
            a polynomial up to degree 4; give the left side of expression = 0).
        expression: For example "x^2*sin(x)". Use * for multiplication.
        variable: x, y, z or t.

    If ok is false, say the calculator could not verify the problem.
    """
    result = run_calculation(operation, expression, variable)
    print("CALCULATOR:", operation, result.get("ok"))
    return result
