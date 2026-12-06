"""
prop_risk_guard.py
Lightweight, zero-dependency risk management and prop-firm compliance engine
for intraday futures traders (EOD trailing drawdown, daily buffer caps,
consistency tracking, and commission-aware micro-contract sizing).
"""

from dataclasses import dataclass
import math


@dataclass
class AccountRules:
    initial_balance: float = 50_000.0
    profit_target: float = 3_000.0
    max_trailing_drawdown: float = 2_000.0
    lock_buffer_above_initial: float = 100.0
    daily_buffer_divisor: float = 3.0
    max_single_day_profit_share: float = 0.40


@dataclass
class InstrumentSpec:
    symbol: str
    tick_size: float
    tick_value: float
    round_turn_commission: float = 1.50


COMMON_SPECS = {
    "MNQ": InstrumentSpec(symbol="MNQ", tick_size=0.25, tick_value=0.50, round_turn_commission=1.50),
    "MES": InstrumentSpec(symbol="MES", tick_size=0.25, tick_value=1.25, round_turn_commission=1.50),
    "M2K": InstrumentSpec(symbol="M2K", tick_size=0.10, tick_value=0.50, round_turn_commission=1.50),
    "MGC": InstrumentSpec(symbol="MGC", tick_size=0.10, tick_value=1.00, round_turn_commission=1.70),
    "MCL": InstrumentSpec(symbol="MCL", tick_size=0.01, tick_value=1.00, round_turn_commission=1.70),
}


class PropRiskGuard:
    """Tracks EOD trailing MLL floor, daily drawdown budget, and position sizing."""

    def __init__(self, rules: AccountRules | None = None) -> None:
        self.rules = rules or AccountRules()
        self.eod_high_water_mark: float = self.rules.initial_balance
        self.current_equity: float = self.rules.initial_balance
        self.day_start_equity: float = self.rules.initial_balance
        self.daily_pnl: float = 0.0
        self.best_day_profit: float = 0.0
        self.mll_floor: float = self.rules.initial_balance - self.rules.max_trailing_drawdown

    @property
    def lock_trigger_equity(self) -> float:
        return self.rules.initial_balance + self.rules.max_trailing_drawdown + self.rules.lock_buffer_above_initial

    @property
    def locked_floor(self) -> float:
        return self.rules.initial_balance + self.rules.lock_buffer_above_initial

    def remaining_total_buffer(self) -> float:
        return max(0.0, self.current_equity - self.mll_floor)

    def daily_loss_cap(self, enforce_divisor: bool = True) -> float:
        """Maximum allowed daily drawdown from day-start equity."""
        start_buffer = max(0.0, self.day_start_equity - self.mll_floor)
        if not enforce_divisor or self.rules.daily_buffer_divisor <= 0:
            return start_buffer
        return start_buffer / self.rules.daily_buffer_divisor

    def remaining_daily_risk_budget(self, enforce_divisor: bool = True) -> float:
        cap = self.daily_loss_cap(enforce_divisor=enforce_divisor)
        return max(0.0, cap + self.daily_pnl)

    def calculate_contracts(
        self,
        spec: InstrumentSpec,
        stop_ticks: int,
        target_risk_usd: float,
        max_contracts: int = 10,
        enforce_daily_divisor: bool = True,
    ) -> int:
        """
        Compute integer micro contracts bounded by target risk, daily buffer cap,
        and total trailing MLL buffer.
        """
        if stop_ticks <= 0 or target_risk_usd <= 0:
            return 0

        risk_per_contract = (stop_ticks * spec.tick_value) + spec.round_turn_commission
        if risk_per_contract <= 0:
            return 0

        allowed_risk = min(
            target_risk_usd,
            self.remaining_daily_risk_budget(enforce_divisor=enforce_daily_divisor),
            self.remaining_total_buffer(),
        )
        if allowed_risk < risk_per_contract:
            return 0

        contracts = math.floor(allowed_risk / risk_per_contract)
        return min(contracts, max_contracts)

    def record_trade(self, net_pnl: float) -> None:
        self.current_equity += net_pnl
        self.daily_pnl += net_pnl

    def settle_end_of_day(self) -> dict[str, float | bool]:
        """Update EOD trailing floor and consistency metrics at session close."""
        if self.daily_pnl > self.best_day_profit:
            self.best_day_profit = self.daily_pnl

        if self.current_equity > self.eod_high_water_mark:
            self.eod_high_water_mark = self.current_equity

        if self.eod_high_water_mark >= self.lock_trigger_equity:
            self.mll_floor = self.locked_floor
        else:
            candidate_floor = self.eod_high_water_mark - self.rules.max_trailing_drawdown
            self.mll_floor = max(self.mll_floor, candidate_floor)

        total_net_profit = self.current_equity - self.rules.initial_balance
        consistency_ratio = (
            (self.best_day_profit / total_net_profit) if total_net_profit > 0 else 0.0
        )

        self.day_start_equity = self.current_equity
        self.daily_pnl = 0.0

        return {
            "eod_equity": round(self.current_equity, 2),
            "mll_floor": round(self.mll_floor, 2),
            "floor_locked": self.mll_floor >= self.locked_floor,
            "total_net_profit": round(total_net_profit, 2),
            "consistency_ratio": round(consistency_ratio, 4),
            "consistency_ok": consistency_ratio <= self.rules.max_single_day_profit_share,
        }


if __name__ == "__main__":
    guard = PropRiskGuard()
    mnq = COMMON_SPECS["MNQ"]

    qty = guard.calculate_contracts(spec=mnq, stop_ticks=80, target_risk_usd=200.0)
    print(f"Allowed MNQ micros for 80-tick stop ($200 risk): {qty}")

    guard.record_trade(net_pnl=640.0)
    eod_summary = guard.settle_end_of_day()
    print("EOD Summary:", eod_summary)