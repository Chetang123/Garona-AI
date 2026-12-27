import unittest
from ai_engine.safe_runner import run_calculation


def definite(expression, lower, upper):
    return run_calculation("definite", expression, lower=lower, upper=upper)


class DefiniteTests(unittest.TestCase):
    def test_polynomial(self):
        self.assertEqual(definite("x^2", "0", "3")["result"], "9")

    def test_trigonometry(self):
        self.assertEqual(definite("x*cos(x)", "0", "pi")["result"], "-2")

    def test_divergent_rejected(self):
        self.assertFalse(definite("1/x^2", "-1", "1")["ok"])
