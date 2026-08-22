# -*- coding: utf-8 -*-
"""Unit tests for the rule-based strategy backtest engine."""

import unittest
from dataclasses import dataclass
from datetime import date, timedelta
from typing import List, Optional

from src.core.strategy_backtest_engine import (
    MACrossStrategy,
    RSIStrategy,
    StrategyBacktestConfig,
    StrategyBacktestEngine,
    available_strategies,
    build_strategy,
)


@dataclass
class Bar:
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float


def make_bars(closes: List[float], highs: Optional[List[float]] = None, lows: Optional[List[float]] = None):
    start = date(2024, 1, 1)
    highs = highs or [c * 1.001 for c in closes]
    lows = lows or [c * 0.999 for c in closes]
    return [
        Bar(date=start + timedelta(days=i), open=c, high=highs[i], low=lows[i], close=c, volume=1000)
        for i, c in enumerate(closes)
    ]


class MACrossStrategyTestCase(unittest.TestCase):
    def test_invalid_periods_rejected(self):
        with self.assertRaises(ValueError):
            MACrossStrategy(fast_period=0, slow_period=10)
        with self.assertRaises(ValueError):
            MACrossStrategy(fast_period=10, slow_period=5)

    def test_golden_cross_generates_buy(self):
        strategy = MACrossStrategy(fast_period=2, slow_period=4)
        closes = [10, 9, 8, 7, 9, 11, 13, 15]
        signals = strategy.generate_signals(closes)
        self.assertIn("buy", signals)

    def test_death_cross_generates_sell(self):
        strategy = MACrossStrategy(fast_period=2, slow_period=4)
        closes = [7, 9, 11, 13, 12, 10, 8, 6]
        signals = strategy.generate_signals(closes)
        self.assertIn("sell", signals)


class RSIStrategyTestCase(unittest.TestCase):
    def test_invalid_thresholds_rejected(self):
        with self.assertRaises(ValueError):
            RSIStrategy(period=14, oversold=70, overbought=30)
        with self.assertRaises(ValueError):
            RSIStrategy(period=0)

    def test_oversold_recovery_generates_buy(self):
        strategy = RSIStrategy(period=3, oversold=30, overbought=70)
        # Sharp decline (drives RSI low) then a bounce (RSI recovers).
        closes = [100, 95, 90, 85, 80, 84, 88, 92]
        signals = strategy.generate_signals(closes)
        self.assertIn("buy", signals)

    def test_overbought_reversal_generates_sell(self):
        strategy = RSIStrategy(period=3, oversold=30, overbought=70)
        closes = [80, 85, 90, 95, 100, 96, 92, 88]
        signals = strategy.generate_signals(closes)
        self.assertIn("sell", signals)


class StrategyRegistryTestCase(unittest.TestCase):
    def test_available_strategies_lists_builtin(self):
        self.assertEqual(available_strategies(), ["ma_cross", "rsi"])

    def test_build_strategy_unknown_name_raises(self):
        with self.assertRaises(ValueError):
            build_strategy("does_not_exist", {})

    def test_build_strategy_invalid_params_raises(self):
        with self.assertRaises(ValueError):
            build_strategy("ma_cross", {"fast_period": 20, "slow_period": 5})

    def test_build_strategy_valid(self):
        strategy = build_strategy("rsi", {"period": 10})
        self.assertIsInstance(strategy, RSIStrategy)
        self.assertEqual(strategy.period, 10)


class StrategyBacktestEngineTestCase(unittest.TestCase):
    def test_insufficient_data(self):
        bars = make_bars([100])
        result = StrategyBacktestEngine.run(
            bars=bars,
            strategy=MACrossStrategy(fast_period=2, slow_period=4),
            config=StrategyBacktestConfig(),
        )
        self.assertEqual(result["status"], "insufficient_data")
        self.assertEqual(result["trades"], [])

    def test_missing_close_raises(self):
        bars = make_bars([100, 101])
        bars[1].close = None
        with self.assertRaises(ValueError):
            StrategyBacktestEngine.run(
                bars=bars,
                strategy=MACrossStrategy(fast_period=2, slow_period=4),
                config=StrategyBacktestConfig(),
            )

    def test_golden_cross_then_death_cross_round_trip(self):
        strategy = MACrossStrategy(fast_period=2, slow_period=4)
        closes = [10, 9, 8, 7, 9, 11, 13, 15, 14, 12, 10, 8]
        bars = make_bars(closes)
        result = StrategyBacktestEngine.run(
            bars=bars, strategy=strategy, config=StrategyBacktestConfig(initial_capital=100000, commission_rate=0.0)
        )
        self.assertEqual(result["status"], "completed")
        self.assertGreaterEqual(len(result["trades"]), 1)
        self.assertEqual(len(result["equity_curve"]), len(bars))
        for trade in result["trades"]:
            self.assertIn(trade["exit_reason"], ("signal", "stop_loss", "take_profit"))

    def test_stop_loss_triggers_before_signal_exit(self):
        strategy = MACrossStrategy(fast_period=2, slow_period=3)
        # Golden cross fires at index 4 (entry price 14), then price craters,
        # which should trip the stop-loss well before any death-cross sell signal.
        closes = [12, 10, 8, 11, 14, 3, 2, 1]
        bars = make_bars(closes)
        result = StrategyBacktestEngine.run(
            bars=bars,
            strategy=strategy,
            config=StrategyBacktestConfig(initial_capital=100000, commission_rate=0.0, stop_loss_pct=5.0),
        )
        self.assertTrue(any(t["exit_reason"] == "stop_loss" for t in result["trades"]))

    def test_take_profit_triggers(self):
        strategy = MACrossStrategy(fast_period=2, slow_period=3)
        # Same golden cross at index 4 (entry price 14), then price rallies hard.
        closes = [12, 10, 8, 11, 14, 30, 40, 50]
        bars = make_bars(closes)
        result = StrategyBacktestEngine.run(
            bars=bars,
            strategy=strategy,
            config=StrategyBacktestConfig(initial_capital=100000, commission_rate=0.0, take_profit_pct=10.0),
        )
        self.assertTrue(any(t["exit_reason"] == "take_profit" for t in result["trades"]))

    def test_metrics_present_and_consistent(self):
        strategy = MACrossStrategy(fast_period=2, slow_period=4)
        closes = [10, 9, 8, 7, 9, 11, 13, 15, 14, 12, 10, 8, 6, 8, 10]
        bars = make_bars(closes)
        result = StrategyBacktestEngine.run(
            bars=bars, strategy=strategy, config=StrategyBacktestConfig(initial_capital=100000, commission_rate=0.001)
        )
        metrics = result["metrics"]
        self.assertIn("total_return_pct", metrics)
        self.assertIn("max_drawdown_pct", metrics)
        self.assertIn("sharpe_ratio", metrics)
        self.assertEqual(metrics["num_trades"], len(result["trades"]))
        self.assertGreaterEqual(metrics["max_drawdown_pct"], 0.0)
        expected_return = (result["final_equity"] - 100000) / 100000 * 100
        self.assertAlmostEqual(metrics["total_return_pct"], expected_return, places=4)

    def test_no_signals_holds_cash_flat_equity(self):
        strategy = MACrossStrategy(fast_period=50, slow_period=100)
        closes = [100 + i * 0.01 for i in range(30)]
        bars = make_bars(closes)
        result = StrategyBacktestEngine.run(
            bars=bars, strategy=strategy, config=StrategyBacktestConfig(initial_capital=100000, commission_rate=0.0)
        )
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["final_equity"], 100000)
        self.assertFalse(result["open_position"])
        self.assertIsNone(result["open_trade"])
        self.assertEqual(result["current_signal"], "hold")

    def test_open_trade_reported_when_position_still_open_at_end(self):
        # Golden cross at index 4 (entry price 14, see test_stop_loss_triggers_before_signal_exit),
        # then price keeps rising with no death cross and no stop/take-profit configured.
        strategy = MACrossStrategy(fast_period=2, slow_period=3)
        closes = [12, 10, 8, 11, 14, 16, 18, 20]
        bars = make_bars(closes)
        result = StrategyBacktestEngine.run(
            bars=bars,
            strategy=strategy,
            config=StrategyBacktestConfig(initial_capital=100000, commission_rate=0.0, stop_loss_pct=5.0),
        )
        self.assertTrue(result["open_position"])
        self.assertIsNotNone(result["open_trade"])
        open_trade = result["open_trade"]
        self.assertEqual(open_trade["entry_price"], 14)
        self.assertEqual(open_trade["last_close"], closes[-1])
        self.assertAlmostEqual(open_trade["unrealized_return_pct"], (20 - 14) / 14 * 100, places=6)
        self.assertAlmostEqual(open_trade["stop_loss_price"], 14 * 0.95, places=6)
        self.assertIsNone(open_trade["take_profit_price"])
        self.assertEqual(result["last_close"], closes[-1])
        self.assertEqual(result["last_date"], bars[-1].date)

    def test_current_signal_reflects_last_bar(self):
        strategy = MACrossStrategy(fast_period=2, slow_period=3)
        closes = [12, 10, 8, 11, 14, 16, 18, 20]
        bars = make_bars(closes)
        result = StrategyBacktestEngine.run(
            bars=bars, strategy=strategy, config=StrategyBacktestConfig(initial_capital=100000, commission_rate=0.0)
        )
        strategy_signals = strategy.generate_signals(closes)
        self.assertEqual(result["current_signal"], strategy_signals[-1])


if __name__ == "__main__":
    unittest.main()
