# -*- coding: utf-8 -*-
"""Strategy backtest service: wires the rule-based engine to market data.

Fetches historical daily bars via the existing multi-source
``DataFetcherManager`` (A股/港股/美股 failover already handled there) and
runs them through ``StrategyBacktestEngine``. Results are computed on the
fly and returned directly — nothing is persisted, so this has no impact on
the existing LLM-recommendation backtest tables/flows.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from src.core.strategy_backtest_engine import (
    StrategyBacktestConfig,
    StrategyBacktestEngine,
    build_strategy,
)
from src.core.timeframe import resample_daily_bars_to_weekly

logger = logging.getLogger(__name__)


class _Bar:
    __slots__ = ("date", "open", "high", "low", "close", "volume")

    def __init__(self, date, open_, high, low, close, volume):
        self.date = date
        self.open = open_
        self.high = high
        self.low = low
        self.close = close
        self.volume = volume


class StrategyBacktestService:
    def __init__(self, data_fetcher_manager: Optional[Any] = None):
        if data_fetcher_manager is not None:
            self._fetcher = data_fetcher_manager
        else:
            from data_provider import DataFetcherManager

            self._fetcher = DataFetcherManager()

    def run(
        self,
        *,
        code: str,
        strategy_name: str,
        strategy_params: Optional[Dict[str, Any]] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        days: int = 250,
        initial_capital: float = 100000.0,
        commission_rate: float = 0.0003,
        stop_loss_pct: Optional[float] = None,
        take_profit_pct: Optional[float] = None,
        timeframe: str = "daily",
    ) -> Dict[str, Any]:
        if timeframe not in ("daily", "weekly"):
            raise ValueError(f"unknown timeframe '{timeframe}', expected 'daily' or 'weekly'")

        strategy = build_strategy(strategy_name, strategy_params or {})

        df, source = self._fetcher.get_daily_data(
            code, start_date=start_date, end_date=end_date, days=days
        )
        if df is None or df.empty:
            return {
                "status": "no_data",
                "code": code,
                "data_source": source,
                "strategy_name": strategy_name,
                "strategy_params": strategy_params or {},
                "timeframe": timeframe,
                "final_equity": None,
                "open_position": False,
                "current_signal": "hold",
                "last_close": None,
                "last_date": None,
                "open_trade": None,
                "trades": [],
                "equity_curve": [],
                "metrics": {},
            }

        bars = [
            _Bar(
                date=row["date"],
                open_=row.get("open"),
                high=row.get("high"),
                low=row.get("low"),
                close=row["close"],
                volume=row.get("volume"),
            )
            for _, row in df.iterrows()
        ]

        if timeframe == "weekly":
            bars = resample_daily_bars_to_weekly(bars)

        for bar in bars:
            bar.date = self._format_date(bar.date)

        config = StrategyBacktestConfig(
            initial_capital=initial_capital,
            commission_rate=commission_rate,
            stop_loss_pct=stop_loss_pct,
            take_profit_pct=take_profit_pct,
        )
        result = StrategyBacktestEngine.run(bars=bars, strategy=strategy, config=config)
        result["code"] = code
        result["data_source"] = source
        result["strategy_name"] = strategy_name
        result["strategy_params"] = strategy_params or {}
        result["timeframe"] = timeframe
        return result

    def get_current_recommendation(
        self,
        *,
        code: str,
        strategy_name: str,
        strategy_params: Optional[Dict[str, Any]] = None,
        days: int = 250,
        stop_loss_pct: Optional[float] = None,
        take_profit_pct: Optional[float] = None,
        timeframe: str = "daily",
    ) -> Dict[str, Any]:
        """Run the strategy through the latest available bar and report today's action.

        This reuses ``run()`` end-to-end (same simulation, same rules) and
        only interprets its tail: whether a position was opened/closed on the
        most recent bar, or an existing position should simply be held.
        """
        result = self.run(
            code=code,
            strategy_name=strategy_name,
            strategy_params=strategy_params,
            days=days,
            stop_loss_pct=stop_loss_pct,
            take_profit_pct=take_profit_pct,
            timeframe=timeframe,
        )

        if result["status"] != "completed":
            return {
                "status": result["status"],
                "code": code,
                "data_source": result.get("data_source"),
                "strategy_name": strategy_name,
                "strategy_params": strategy_params or {},
                "timeframe": timeframe,
                "as_of_date": None,
                "last_close": None,
                "action": "unknown",
                "open_trade": None,
            }

        as_of_date = result["last_date"]
        last_close = result["last_close"]
        open_trade = result["open_trade"]
        trades = result["trades"]

        entered_today = bool(open_trade) and open_trade["entry_date"] == as_of_date
        exited_today = bool(trades) and trades[-1]["exit_date"] == as_of_date

        if entered_today:
            action = "buy_now"
        elif exited_today:
            action = "sell_now"
        elif result["open_position"]:
            action = "hold_long"
        else:
            action = "stay_flat"

        return {
            "status": "completed",
            "code": code,
            "data_source": result.get("data_source"),
            "strategy_name": strategy_name,
            "strategy_params": strategy_params or {},
            "timeframe": timeframe,
            "as_of_date": as_of_date,
            "last_close": last_close,
            "action": action,
            "open_trade": open_trade,
        }

    @staticmethod
    def _format_date(value: Any) -> str:
        if hasattr(value, "strftime"):
            return value.strftime("%Y-%m-%d")
        return str(value)
