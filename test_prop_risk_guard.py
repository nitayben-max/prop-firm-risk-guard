import unittest

from prop_risk_guard import AccountRules, COMMON_SPECS, PropRiskGuard


class TestPropRiskGuard(unittest.TestCase):
    def test_initial_floor_and_daily_cap(self):
        g = PropRiskGuard()
        self.assertEqual(g.mll_floor, 48_000.0)
        self.assertAlmostEqual(g.daily_loss_cap(), 2_000.0 / 3)
        self.assertEqual(g.daily_loss_cap(enforce_divisor=False), 2_000.0)

    def test_contract_sizing_includes_commission(self):
        g = PropRiskGuard()
        # 80 ticks * $0.50 + $1.50 = $41.50 per micro; $200 / 41.5 -> 4
        self.assertEqual(g.calculate_contracts(COMMON_SPECS["MNQ"], 80, 200.0), 4)

    def test_sizing_rejects_bad_input_and_tiny_budget(self):
        g = PropRiskGuard()
        mnq = COMMON_SPECS["MNQ"]
        self.assertEqual(g.calculate_contracts(mnq, 0, 200.0), 0)
        self.assertEqual(g.calculate_contracts(mnq, 80, 0.0), 0)
        self.assertEqual(g.calculate_contracts(mnq, 80, 10.0), 0)

    def test_max_contracts_cap(self):
        g = PropRiskGuard()
        self.assertEqual(g.calculate_contracts(COMMON_SPECS["MNQ"], 2, 600.0, max_contracts=3), 3)

    def test_daily_budget_shrinks_after_loss(self):
        g = PropRiskGuard()
        g.record_trade(-300.0)
        self.assertAlmostEqual(g.remaining_daily_risk_budget(), 2_000.0 / 3 - 300.0)

    def test_trailing_floor_rises_at_eod_only(self):
        g = PropRiskGuard()
        g.record_trade(500.0)
        self.assertEqual(g.mll_floor, 48_000.0)  # intraday: unchanged
        s = g.settle_end_of_day()
        self.assertEqual(s["mll_floor"], 48_500.0)
        self.assertFalse(s["floor_locked"])

    def test_floor_never_decreases(self):
        g = PropRiskGuard()
        g.record_trade(500.0)
        g.settle_end_of_day()
        g.record_trade(-400.0)
        s = g.settle_end_of_day()
        self.assertEqual(s["mll_floor"], 48_500.0)

    def test_floor_locks_at_initial_plus_buffer(self):
        g = PropRiskGuard()
        g.record_trade(2_100.0)
        s = g.settle_end_of_day()
        self.assertEqual(s["mll_floor"], 50_100.0)
        self.assertTrue(s["floor_locked"])
        g.record_trade(1_000.0)
        self.assertEqual(g.settle_end_of_day()["mll_floor"], 50_100.0)

    def test_consistency_ratio(self):
        g = PropRiskGuard(AccountRules(max_single_day_profit_share=0.40))
        g.record_trade(900.0)
        g.settle_end_of_day()
        g.record_trade(100.0)
        s = g.settle_end_of_day()
        self.assertAlmostEqual(s["consistency_ratio"], 0.9)
        self.assertFalse(s["consistency_ok"])
        g.record_trade(900.0)
        g.record_trade(0.0)
        s = g.settle_end_of_day()
        self.assertAlmostEqual(s["consistency_ratio"], 900 / 1900, places=4)
        self.assertFalse(s["consistency_ok"])
        for _ in range(3):
            g.record_trade(900.0)
            s = g.settle_end_of_day()
        self.assertTrue(s["consistency_ok"])

    def test_no_profit_gives_zero_ratio(self):
        g = PropRiskGuard()
        g.record_trade(-100.0)
        self.assertEqual(g.settle_end_of_day()["consistency_ratio"], 0.0)


if __name__ == "__main__":
    unittest.main()
