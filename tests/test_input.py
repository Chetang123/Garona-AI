import unittest
from ai_engine.safe_runner import run_calculation


class InputTests(unittest.TestCase):
    def test_number_next_to_variable(self):
        out = run_calculation("solve", "x^2 - 5x + 6")
        self.assertEqual(out["result"], ["2", "3"])
