import unittest
from ai_engine.physics_engine import tunneling


class TunnelingTests(unittest.TestCase):
    def test_known_value(self):
        self.assertAlmostEqual(tunneling(3, 10, 0.5)["transmission"] / 4.39e-6, 1, places=2)

    def test_thinner_barrier_passes_more(self):
        self.assertGreater(tunneling(3, 10, 0.2)["transmission"],
                           tunneling(3, 10, 0.5)["transmission"])

    def test_energy_above_barrier_rejected(self):
        self.assertFalse(tunneling(12, 10, 0.5)["ok"])
