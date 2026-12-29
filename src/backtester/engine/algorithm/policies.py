"""Position sizing and margin policies.

Ported from BacktesterV2/execution/policies.py.
Runs inside the LEAN Docker container alongside QM_MVP.py.
"""

from __future__ import annotations

from decimal import Decimal


def calc_position_size(
    equity: float,
    entry_price: float,
    stop_price: float,
    risk_per_trade: float,
    current_positions: int,
    max_positions: int,
) -> int:
    if current_positions >= max_positions:
        return 0
    if entry_price <= 0:
        return 0
    # Subtract quoted prices in decimal before flooring the number of shares.
    # Binary 20.42 - 19.62 is slightly above 0.80 and costs a share at a $1,000 limit.
    price = Decimal(str(entry_price))
    per_share_risk = price - Decimal(str(stop_price))
    if per_share_risk <= 0:
        return 0
    capital = Decimal(str(equity))
    dollar_risk = capital * Decimal(str(risk_per_trade))
    risk_qty = int(dollar_risk // per_share_risk)
    max_affordable_qty = int(capital // price)
    qty = min(risk_qty, max_affordable_qty)
    return max(qty, 0)


def cap_qty_by_margin(
    requested_qty: int,
    entry_price: float,
    leverage: float,
    margin_remaining: float,
    reserved_margin: float,
    margin_buffer_pct: float,
) -> int:
    if requested_qty <= 0:
        return 0
    if entry_price <= 0:
        return 0

    effective_leverage = max(1.0, float(leverage))
    remaining = float(margin_remaining) - max(0.0, float(reserved_margin))
    if remaining <= 0:
        return 0

    clamped_buffer = min(1.0, max(0.0, float(margin_buffer_pct)))
    buffered_margin = remaining * (1.0 - clamped_buffer)
    if buffered_margin <= 0:
        return 0

    per_share_margin = entry_price / effective_leverage
    if per_share_margin <= 0:
        return 0

    margin_qty = int(buffered_margin // per_share_margin)
    return max(0, min(int(requested_qty), margin_qty))


def limit_entry(requested: int, units: int, price: float, stop: float, equity: float, held: int, execution) -> int:
    """Round in historical shares. Optional reserves cover an entry and one stop sale."""
    shares = requested // units
    cap = getattr(execution, "max_position_fraction", None)
    reserve = getattr(execution, "reserve_trading_costs", False)
    if not reserve and cap is None:
        return shares * units
    capital = Decimal(str(equity))
    entry, exit_price = Decimal(str(price)), Decimal(str(stop))
    slip = Decimal(str(execution.slippage_bps)) / 10000 if reserve else Decimal(0)
    if cap is not None:
        available = int(capital * Decimal(str(cap)) // (entry * (1 + slip))) - held
        shares = min(shares, max(0, available // units))
    if not reserve:
        return shares * units
    budget = capital * Decimal(str(execution.risk_per_trade))
    loss = units * (entry - exit_price + slip * (entry + exit_price))
    minimum = Decimal(str(execution.min_commission))
    fee = Decimal(str(execution.commission_per_share))
    # Both fee regimes must satisfy the budget because each leg costs max(minimum, rate * qty).
    if loss <= 0 or budget <= 2 * minimum:
        return 0
    return units * min(shares, int((budget - 2 * minimum) // loss), int(budget // (loss + 2 * fee)))
