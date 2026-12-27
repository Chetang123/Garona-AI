import unittest
import sympy as sp
from ai_engine.safe_runner import run_calculation


class MathEngineTests(unittest.TestCase):
    def assert_answer(self, operation, expression, expected):
        out = run_calculation(operation, expression)
        self.assertTrue(out["ok"], out)
        answer = out["result"].replace(" + C", "")
        self.assertEqual(sp.simplify(sp.sympify(answer) - sp.sympify(expected)), 0)

    def test_derivative_polynomial(self):
        self.assert_answer("differentiate", "x^3 - 4*x", "3*x**2 - 4")

    def test_derivative_chain_rule(self):
        self.assert_answer("differentiate", "sin(x^2)", "2*x*cos(x**2)")

    def test_integral_polynomial(self):
        self.assert_answer("integrate", "3*x^2", "x**3")

    def test_integral_by_parts(self):
        self.assert_answer("integrate", "x*exp(x)", "(x - 1)*exp(x)")

    def test_division_by_zero(self):
        self.assertFalse(run_calculation("differentiate", "1/0")["ok"])

    def test_code_is_rejected(self):
        self.assertFalse(run_calculation("differentiate", "__import__(1)")["ok"])

    def test_huge_exponent_is_rejected(self):
        self.assertFalse(run_calculation("differentiate", "9^999999")["ok"])

    def test_time_limit(self):
        out = run_calculation("integrate", "x^2", timeout=0.001)
        self.assertFalse(out["ok"])


if __name__ == "__main__":
    unittest.main()
