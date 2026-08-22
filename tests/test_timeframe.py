# -*- coding: utf-8 -*-
"""Unit tests for daily->weekly bar resampling."""

import unittest
from dataclasses import dataclass
from datetime import date

from src.core.timeframe import resample_daily_bars_to_weekly


@dataclass
class Bar:
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float


class ResampleToWeeklyTestCase(unittest.TestCase):
    def test_groups_by_iso_week(self):
        # Mon 2024-01-01 .. Fri 2024-01-05 is one ISO week; Mon 2024-01-08 starts the next.
        bars = [
            Bar(date(2024, 1, 1), open=10, high=11, low=9, close=10.5, volume=100),
            Bar(date(2024, 1, 2), open=10.5, high=12, low=10, close=11.5, volume=110),
            Bar(date(2024, 1, 3), open=11.5, high=11.8, low=11, close=11.2, volume=90),
            Bar(date(2024, 1, 4), open=11.2, high=11.9, low=10.8, close=11.7, volume=95),
            Bar(date(2024, 1, 5), open=11.7, high=13, low=11.6, close=12.8, volume=130),
            Bar(date(2024, 1, 8), open=12.8, high=13.2, low=12.5, close=13.0, volume=80),
        ]
        weekly = resample_daily_bars_to_weekly(bars)
        self.assertEqual(len(weekly), 2)

        week1 = weekly[0]
        self.assertEqual(week1.date, date(2024, 1, 5))  # last trading day seen in that week
        self.assertEqual(week1.open, 10)  # first day's open
        self.assertEqual(week1.high, 13)  # max high across the week
        self.assertEqual(week1.low, 9)  # min low across the week
        self.assertEqual(week1.close, 12.8)  # last day's close
        self.assertEqual(week1.volume, 100 + 110 + 90 + 95 + 130)

        week2 = weekly[1]
        self.assertEqual(week2.date, date(2024, 1, 8))
        self.assertEqual(week2.open, 12.8)
        self.assertEqual(week2.close, 13.0)
        self.assertEqual(week2.volume, 80)

    def test_holiday_gap_within_a_week_stays_one_bar(self):
        # A Tuesday-only trading week (Mon holiday) is still a single weekly bar.
        bars = [
            Bar(date(2024, 1, 2), open=10, high=10.5, low=9.8, close=10.2, volume=50),
            Bar(date(2024, 1, 3), open=10.2, high=10.8, low=10.0, close=10.6, volume=60),
        ]
        weekly = resample_daily_bars_to_weekly(bars)
        self.assertEqual(len(weekly), 1)
        self.assertEqual(weekly[0].open, 10)
        self.assertEqual(weekly[0].close, 10.6)
        self.assertEqual(weekly[0].volume, 110)

    def test_empty_input(self):
        self.assertEqual(resample_daily_bars_to_weekly([]), [])

    def test_single_bar(self):
        bars = [Bar(date(2024, 1, 1), open=10, high=11, low=9, close=10.5, volume=100)]
        weekly = resample_daily_bars_to_weekly(bars)
        self.assertEqual(len(weekly), 1)
        self.assertEqual(weekly[0].open, 10)
        self.assertEqual(weekly[0].close, 10.5)

    def test_none_volume_does_not_crash(self):
        bars = [
            Bar(date(2024, 1, 1), open=10, high=11, low=9, close=10.5, volume=None),
            Bar(date(2024, 1, 2), open=10.5, high=12, low=10, close=11.5, volume=None),
        ]
        weekly = resample_daily_bars_to_weekly(bars)
        self.assertEqual(len(weekly), 1)
        self.assertIsNone(weekly[0].volume)


if __name__ == "__main__":
    unittest.main()
