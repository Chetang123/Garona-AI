import unittest
from ai_engine.safe_runner import run_calculation


def limit(expression, point):
    return run_calculation("limit", expression, lower=point)


class LimitTests(unittest.TestCase):
    def test_sine_ratio(self):
        self.assertEqual(limit("sin(x)/x", "0")["result"], "1")

    def test_at_infinity(self):
        self.assertEqual(limit("(1 + 1/x)^x", "oo")["result"], "E")

    def test_two_sides_differ(self):
        self.assertFalse(limit("1/x", "0")["ok"])
