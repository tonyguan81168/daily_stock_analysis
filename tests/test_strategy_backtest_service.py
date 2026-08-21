# -*- coding: utf-8 -*-
"""Unit tests for StrategyBacktestService (data-provider wiring, no network)."""

import unittest
from datetime import datetime, timedelta

import pandas as pd

from src.services.strategy_backtest_service import StrategyBacktestService


class _FakeDataFetcherManager:
    """Stand-in for DataFetcherManager returning canned OHLCV data offline."""

    def __init__(self, df: pd.DataFrame, source: str = "fake_source"):
        self._df = df
        self._source = source
        self.last_call = None

    def get_daily_data(self, stock_code, start_date=None, end_date=None, days=30):
        self.last_call = {
            "stock_code": stock_code,
            "start_date": start_date,
            "end_date": end_date,
            "days": days,
        }
        return self._df, self._source


def _make_df(closes):
    start = datetime(2024, 1, 1)
    rows = []
    for i, close in enumerate(closes):
        rows.append(
            {
                "date": start + timedelta(days=i),
                "open": close,
                "high": close * 1.01,
                "low": close * 0.99,
                "close": close,
                "volume": 1000 + i,
            }
        )
    return pd.DataFrame(rows)


class StrategyBacktestServiceTestCase(unittest.TestCase):
    def test_run_completed_wires_bars_and_strategy(self):
        closes = [10, 9, 8, 7, 9, 11, 13, 15, 14, 12, 10, 8]
        fake = _FakeDataFetcherManager(_make_df(closes))
        service = StrategyBacktestService(data_fetcher_manager=fake)

        result = service.run(
            code="600519",
            strategy_name="ma_cross",
            strategy_params={"fast_period": 2, "slow_period": 4},
            days=len(closes),
            commission_rate=0.0,
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["code"], "600519")
        self.assertEqual(result["data_source"], "fake_source")
        self.assertEqual(result["strategy_name"], "ma_cross")
        self.assertEqual(len(result["equity_curve"]), len(closes))
        # Dates should be ISO strings, not pandas Timestamps.
        self.assertIsInstance(result["equity_curve"][0]["date"], str)
        self.assertEqual(fake.last_call["stock_code"], "600519")
        self.assertEqual(fake.last_call["days"], len(closes))

    def test_run_no_data_returns_no_data_status(self):
        fake = _FakeDataFetcherManager(pd.DataFrame())
        service = StrategyBacktestService(data_fetcher_manager=fake)

        result = service.run(code="AAPL", strategy_name="rsi")

        self.assertEqual(result["status"], "no_data")
        self.assertEqual(result["trades"], [])
        self.assertEqual(result["equity_curve"], [])

    def test_run_unknown_strategy_raises_before_fetching(self):
        fake = _FakeDataFetcherManager(_make_df([10, 11, 12]))
        service = StrategyBacktestService(data_fetcher_manager=fake)

        with self.assertRaises(ValueError):
            service.run(code="600519", strategy_name="not_a_strategy")

        self.assertIsNone(fake.last_call)


if __name__ == "__main__":
    unittest.main()
