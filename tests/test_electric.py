import unittest
from ai_engine.physics_engine import induced_emf, ohms_law


class ElectricTests(unittest.TestCase):
    def test_current(self):
        out = ohms_law(voltage=(12, "V"), resistance=(4, "ohm"))
        self.assertAlmostEqual(out["value"], 3)

    def test_milliamps(self):
        out = ohms_law(current=(500, "mA"), resistance=(10, "ohm"))
        self.assertAlmostEqual(out["value"], 5)

    def test_induced_emf(self):
        self.assertAlmostEqual(induced_emf(100, 0.02, "Wb", 0.1, "s")["average_emf_V"], 20)

    def test_zero_time(self):
        self.assertFalse(induced_emf(100, 0.02, "Wb", 0, "s")["ok"])
