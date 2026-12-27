import unittest
from ai_engine.physics_engine import newton_second_law as newton, projectile


class PhysicsTests(unittest.TestCase):
    def test_force(self):
        self.assertAlmostEqual(newton(mass=(5, "kg"), acceleration=(2, "m/s^2"))["value"], 10)

    def test_gram_conversion(self):
        self.assertAlmostEqual(newton(mass=(500, "g"), acceleration=(4, "m/s^2"))["value"], 2)

    def test_wrong_unit(self):
        self.assertFalse(newton(mass=(5, "m/s"), acceleration=(2, "m/s^2"))["ok"])

    def test_zero_acceleration(self):
        self.assertFalse(newton(force=(5, "N"), acceleration=(0, "m/s^2"))["ok"])

    def test_projectile(self):
        out = projectile(20, "m/s", 30)
        self.assertAlmostEqual(out["time_of_flight_s"], 2.0387, places=3)
        self.assertAlmostEqual(out["max_height_m"], 5.0968, places=3)
        self.assertAlmostEqual(out["range_m"], 35.3120, places=3)

    def test_kmh_conversion(self):
        self.assertAlmostEqual(projectile(72, "km/h", 30)["range_m"], 35.3120, places=3)
