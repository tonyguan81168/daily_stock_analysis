# -*- coding: utf-8 -*-
"""Bar timeframe resampling (pure logic, no pandas/network dependency).

Lets a caller turn a series of ascending daily bars into weekly bars so the
same ``StrategyBacktestEngine`` can evaluate a strategy on a coarser
timeframe (e.g. "周线做波段") without any change to the engine itself — a
weekly bar is just a ``PriceBarLike`` with a wider date step.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date as date_type
from typing import Any, List, Optional, Sequence

from src.core.strategy_backtest_engine import PriceBarLike


@dataclass
class ResampledBar:
    date: Any
    open: Optional[float]
    high: Optional[float]
    low: Optional[float]
    close: Optional[float]
    volume: Optional[float]


def resample_daily_bars_to_weekly(bars: Sequence[PriceBarLike]) -> List[ResampledBar]:
    """Aggregate ascending daily bars into one bar per ISO week.

    Each output bar uses the first bar's open, the max high, the min low,
    the last bar's close, and the summed volume within that week; its date
    is the last trading day seen in that week (not necessarily a Friday, to
    tolerate holidays). Bars must already be sorted ascending by date;
    a bar with a ``date`` attribute that isn't a ``date``/``datetime`` is
    left ungrouped (returned as its own bar) since no ISO week can be
    derived from it.
    """
    weekly: List[ResampledBar] = []
    current_key = None
    current: Optional[ResampledBar] = None

    for bar in bars:
        key = _week_key(bar.date)
        if key is None:
            if current is not None:
                weekly.append(current)
                current = None
                current_key = None
            weekly.append(
                ResampledBar(
                    date=bar.date, open=bar.open, high=bar.high, low=bar.low,
                    close=bar.close, volume=bar.volume,
                )
            )
            continue

        if key != current_key:
            if current is not None:
                weekly.append(current)
            current = ResampledBar(
                date=bar.date, open=bar.open, high=bar.high, low=bar.low,
                close=bar.close, volume=bar.volume,
            )
            current_key = key
        else:
            current.high = _max_optional(current.high, bar.high)
            current.low = _min_optional(current.low, bar.low)
            current.close = bar.close
            current.date = bar.date
            current.volume = _sum_optional(current.volume, bar.volume)

    if current is not None:
        weekly.append(current)

    return weekly


def _week_key(value: Any):
    d = value
    if hasattr(d, "date") and not isinstance(d, date_type):
        d = d.date()
    if not isinstance(d, date_type):
        return None
    iso = d.isocalendar()
    return (iso[0], iso[1])


def _max_optional(a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None:
        return b
    if b is None:
        return a
    return max(a, b)


def _min_optional(a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None:
        return b
    if b is None:
        return a
    return min(a, b)


def _sum_optional(a: Optional[float], b: Optional[float]) -> Optional[float]:
    if a is None and b is None:
        return None
    return (a or 0) + (b or 0)
