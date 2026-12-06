# Prop Firm Risk Guard

A lightweight, zero-dependency Python library for intraday futures risk management and prop-firm rule compliance.

## Features

- **EOD Trailing Drawdown Engine:** Tracks end-of-day high-water marks and locks the minimum liquidation threshold once profit buffer milestones are reached.
- **Fractional Daily Buffer Protection:** Enforces dynamic daily loss limits (e.g., `1/3` of remaining buffer) to prevent single-day account blowups.
- **Commission-Aware Position Sizing:** Computes exact micro-contract quantities (`MNQ`, `MES`, `M2K`, `MGC`, `MCL`) from tick value, stop distance, and round-turn commissions.
- **Consistency Rule Auditing:** Tracks single-day profit concentration against total net profit targets.

## Quick Start

```python
from prop_risk_guard import PropRiskGuard, COMMON_SPECS

guard = PropRiskGuard()
contracts = guard.calculate_contracts(
    spec=COMMON_SPECS["MNQ"],
    stop_ticks=80,
    target_risk_usd=200.0,
)
print(f"Contracts to trade: {contracts}")
```
