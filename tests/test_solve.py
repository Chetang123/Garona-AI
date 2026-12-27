import unittest
from ai_engine.safe_runner import run_calculation


class SolveTests(unittest.TestCase):
    def test_quadratic(self):
        out = run_calculation("solve", "x^2 - 5*x + 6")
        self.assertEqual(out["result"], ["2", "3"])

    def test_no_real_roots(self):
        self.assertEqual(run_calculation("solve", "x^2 + 1")["result"], [])

    def test_non_polynomial_rejected(self):
        self.assertFalse(run_calculation("solve", "sin(x)")["ok"])
