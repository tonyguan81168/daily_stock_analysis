# -*- coding: utf-8 -*-
"""Rule-based strategy backtesting engine (pure logic).

Unlike ``src/core/backtest_engine.py`` (which retrospectively scores past
LLM analysis recommendations against forward price movement), this engine
simulates a *user-defined* trading rule (e.g. moving-average cross, RSI
overbought/oversold) tick-by-tick over historical daily bars and reports
standard strategy performance metrics (total return, win rate, max
drawdown, Sharpe ratio).

This module is intentionally DB-agnostic and has no dependency on pandas or
the data providers: it operates on plain sequences of objects that look
like daily OHLCV bars (see ``PriceBarLike``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, Sequence, Type


class PriceBarLike(Protocol):
    """Protocol for objects representing a daily OHLCV bar."""

    date: Any
    open: Optional[float]
    high: Optional[float]
    low: Optional[float]
    close: Optional[float]
    volume: Optional[float]


class TradingStrategy(Protocol):
    """A strategy turns a series of closing prices into buy/sell/hold signals."""

    def generate_signals(self, closes: Sequence[float]) -> List[str]:
        """Return a list the same length as *closes*, each one of "buy"/"sell"/"hold"."""
        ...


@dataclass(frozen=True)
class StrategyBacktestConfig:
    initial_capital: float = 100000.0
    commission_rate: float = 0.0003
    stop_loss_pct: Optional[float] = None
    take_profit_pct: Optional[float] = None


def _sma(values: Sequence[float], period: int) -> List[Optional[float]]:
    n = len(values)
    out: List[Optional[float]] = [None] * n
    for i in range(n):
        if i + 1 < period:
            continue
        window = values[i + 1 - period: i + 1]
        out[i] = sum(window) / period
    return out


def _rsi(values: Sequence[float], period: int) -> List[Optional[float]]:
    n = len(values)
    out: List[Optional[float]] = [None] * n
    if n < period + 1:
        return out

    gains = [0.0] * n
    losses = [0.0] * n
    for i in range(1, n):
        delta = values[i] - values[i - 1]
        gains[i] = delta if delta > 0 else 0.0
        losses[i] = -delta if delta < 0 else 0.0

    avg_gain = sum(gains[1: period + 1]) / period
    avg_loss = sum(losses[1: period + 1]) / period
    out[period] = _rsi_from_averages(avg_gain, avg_loss)

    for i in range(period + 1, n):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        out[i] = _rsi_from_averages(avg_gain, avg_loss)

    return out


def _rsi_from_averages(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


class MACrossStrategy:
    """Buy on golden cross (fast MA crosses above slow MA), sell on death cross."""

    def __init__(self, fast_period: int = 5, slow_period: int = 20):
        if fast_period <= 0 or slow_period <= 0:
            raise ValueError("fast_period and slow_period must be positive")
        if fast_period >= slow_period:
            raise ValueError("fast_period must be smaller than slow_period")
        self.fast_period = fast_period
        self.slow_period = slow_period

    def generate_signals(self, closes: Sequence[float]) -> List[str]:
        n = len(closes)
        fast = _sma(closes, self.fast_period)
        slow = _sma(closes, self.slow_period)
        signals = ["hold"] * n
        for i in range(1, n):
            if None in (fast[i], slow[i], fast[i - 1], slow[i - 1]):
                continue
            crossed_up = fast[i - 1] <= slow[i - 1] and fast[i] > slow[i]
            crossed_down = fast[i - 1] >= slow[i - 1] and fast[i] < slow[i]
            if crossed_up:
                signals[i] = "buy"
            elif crossed_down:
                signals[i] = "sell"
        return signals


class RSIStrategy:
    """Buy when RSI crosses up out of oversold, sell when it crosses down out of overbought."""

    def __init__(self, period: int = 14, oversold: float = 30.0, overbought: float = 70.0):
        if period <= 0:
            raise ValueError("period must be positive")
        if not (0 < oversold < overbought < 100):
            raise ValueError("must satisfy 0 < oversold < overbought < 100")
        self.period = period
        self.oversold = oversold
        self.overbought = overbought

    def generate_signals(self, closes: Sequence[float]) -> List[str]:
        n = len(closes)
        rsi = _rsi(closes, self.period)
        signals = ["hold"] * n
        for i in range(1, n):
            if rsi[i] is None or rsi[i - 1] is None:
                continue
            crossed_up = rsi[i - 1] <= self.oversold and rsi[i] > self.oversold
            crossed_down = rsi[i - 1] >= self.overbought and rsi[i] < self.overbought
            if crossed_up:
                signals[i] = "buy"
            elif crossed_down:
                signals[i] = "sell"
        return signals


STRATEGY_REGISTRY: Dict[str, Type[TradingStrategy]] = {
    "ma_cross": MACrossStrategy,
    "rsi": RSIStrategy,
}


def available_strategies() -> List[str]:
    return sorted(STRATEGY_REGISTRY.keys())


def build_strategy(name: str, params: Optional[Dict[str, Any]] = None) -> TradingStrategy:
    strategy_cls = STRATEGY_REGISTRY.get(name)
    if strategy_cls is None:
        raise ValueError(f"unknown strategy '{name}', available: {available_strategies()}")
    try:
        return strategy_cls(**(params or {}))
    except TypeError as exc:
        raise ValueError(f"invalid params for strategy '{name}': {exc}") from exc


class StrategyBacktestEngine:
    """Long-only, single-position rule-based backtest engine over daily bars."""

    @classmethod
    def run(
        cls,
        *,
        bars: Sequence[PriceBarLike],
        strategy: TradingStrategy,
        config: StrategyBacktestConfig,
    ) -> Dict[str, Any]:
        if len(bars) < 2:
            return {
                "status": "insufficient_data",
                "final_equity": config.initial_capital,
                "open_position": False,
                "current_signal": "hold",
                "last_close": None,
                "last_date": None,
                "open_trade": None,
                "trades": [],
                "equity_curve": [],
                "metrics": {},
            }

        closes = [b.close for b in bars]
        if any(c is None for c in closes):
            raise ValueError("bars contain a missing close price")

        signals = strategy.generate_signals(closes)

        cash = config.initial_capital
        shares = 0.0
        entry_price: Optional[float] = None
        entry_date: Any = None
        trades: List[Dict[str, Any]] = []
        equity_curve: List[Dict[str, Any]] = []

        for i, bar in enumerate(bars):
            price = bar.close

            if shares > 0 and entry_price is not None:
                exit_reason = None
                exit_price = None
                if config.stop_loss_pct is not None:
                    stop_price = entry_price * (1 - config.stop_loss_pct / 100)
                    if bar.low is not None and bar.low <= stop_price:
                        exit_reason = "stop_loss"
                        exit_price = stop_price
                if exit_reason is None and config.take_profit_pct is not None:
                    take_price = entry_price * (1 + config.take_profit_pct / 100)
                    if bar.high is not None and bar.high >= take_price:
                        exit_reason = "take_profit"
                        exit_price = take_price
                if exit_reason is not None:
                    cash += shares * exit_price * (1 - config.commission_rate)
                    trades.append(
                        cls._make_trade(entry_date, entry_price, bar.date, exit_price, exit_reason)
                    )
                    shares = 0.0
                    entry_price = None
                    entry_date = None

            signal = signals[i] if i < len(signals) else "hold"

            if signal == "buy" and shares == 0:
                investable_cash = cash * (1 - config.commission_rate)
                shares = investable_cash / price
                cash = 0.0
                entry_price = price
                entry_date = bar.date
            elif signal == "sell" and shares > 0:
                cash += shares * price * (1 - config.commission_rate)
                trades.append(cls._make_trade(entry_date, entry_price, bar.date, price, "signal"))
                shares = 0.0
                entry_price = None
                entry_date = None

            equity_curve.append({"date": bar.date, "equity": cash + shares * price})

        final_equity = cash + shares * closes[-1]
        metrics = cls._compute_metrics(
            initial_capital=config.initial_capital,
            final_equity=final_equity,
            trades=trades,
            equity_curve=equity_curve,
        )

        open_trade = None
        if shares > 0 and entry_price is not None:
            last_close = closes[-1]
            open_trade = {
                "entry_date": entry_date,
                "entry_price": entry_price,
                "last_close": last_close,
                "unrealized_return_pct": (last_close - entry_price) / entry_price * 100,
                "stop_loss_price": (
                    entry_price * (1 - config.stop_loss_pct / 100) if config.stop_loss_pct is not None else None
                ),
                "take_profit_price": (
                    entry_price * (1 + config.take_profit_pct / 100) if config.take_profit_pct is not None else None
                ),
            }

        return {
            "status": "completed",
            "final_equity": final_equity,
            "open_position": shares > 0,
            "current_signal": signals[-1] if signals else "hold",
            "last_close": closes[-1],
            "last_date": bars[-1].date,
            "open_trade": open_trade,
            "trades": trades,
            "equity_curve": equity_curve,
            "metrics": metrics,
        }

    @staticmethod
    def _make_trade(entry_date, entry_price, exit_date, exit_price, exit_reason) -> Dict[str, Any]:
        return {
            "entry_date": entry_date,
            "entry_price": entry_price,
            "exit_date": exit_date,
            "exit_price": exit_price,
            "exit_reason": exit_reason,
            "return_pct": (exit_price - entry_price) / entry_price * 100,
        }

    @staticmethod
    def _compute_metrics(
        *,
        initial_capital: float,
        final_equity: float,
        trades: List[Dict[str, Any]],
        equity_curve: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        total_return_pct = (
            (final_equity - initial_capital) / initial_capital * 100 if initial_capital else None
        )

        num_trades = len(trades)
        wins = [t for t in trades if t["return_pct"] > 0]
        win_rate_pct = round(len(wins) / num_trades * 100, 2) if num_trades else None
        avg_trade_return_pct = (
            round(sum(t["return_pct"] for t in trades) / num_trades, 4) if num_trades else None
        )

        peak: Optional[float] = None
        max_drawdown_pct = 0.0
        for point in equity_curve:
            equity = point["equity"]
            if peak is None or equity > peak:
                peak = equity
            if peak:
                drawdown = (peak - equity) / peak * 100
                if drawdown > max_drawdown_pct:
                    max_drawdown_pct = drawdown

        sharpe_ratio = None
        if len(equity_curve) > 1:
            daily_returns = []
            for i in range(1, len(equity_curve)):
                prev = equity_curve[i - 1]["equity"]
                curr = equity_curve[i]["equity"]
                if prev:
                    daily_returns.append((curr - prev) / prev)
            if len(daily_returns) > 1:
                mean_r = sum(daily_returns) / len(daily_returns)
                variance = sum((r - mean_r) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
                std_r = math.sqrt(variance)
                if std_r > 0:
                    sharpe_ratio = round(mean_r / std_r * math.sqrt(252), 4)

        return {
            "total_return_pct": round(total_return_pct, 4) if total_return_pct is not None else None,
            "num_trades": num_trades,
            "win_rate_pct": win_rate_pct,
            "avg_trade_return_pct": avg_trade_return_pct,
            "max_drawdown_pct": round(max_drawdown_pct, 4),
            "sharpe_ratio": sharpe_ratio,
        }
