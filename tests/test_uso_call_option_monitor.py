# -*- coding: utf-8 -*-
"""
Unit tests for scripts.uso_call_option_monitor.

All yfinance/network access is mocked; no live network calls are made.
"""
import csv
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from scripts.uso_call_option_monitor import (
    OptionDataError,
    OptionSnapshot,
    append_csv,
    build_alert_content,
    evaluate_alert,
    fetch_call_option_snapshot,
    main,
    parse_topic_id_list,
    parse_uid_list,
    send_wxpusher,
)


def _make_calls_df():
    return pd.DataFrame(
        [
            {"strike": 190.0, "bid": 1.20, "ask": 1.40, "lastPrice": 1.30, "impliedVolatility": 0.50},
            {"strike": 200.0, "bid": 0.40, "ask": 0.50, "lastPrice": 0.45, "impliedVolatility": 0.38},
            {"strike": 210.0, "bid": 0.10, "ask": 0.20, "lastPrice": 0.15, "impliedVolatility": 0.55},
        ]
    )


class FetchCallOptionSnapshotTests(unittest.TestCase):
    def test_fetches_matching_strike(self):
        mock_chain = mock.Mock()
        mock_chain.calls = _make_calls_df()
        mock_ticker = mock.Mock()
        mock_ticker.options = ("2027-01-15",)
        mock_ticker.option_chain.return_value = mock_chain

        with mock.patch("scripts.uso_call_option_monitor.yf.Ticker", return_value=mock_ticker):
            snapshot = fetch_call_option_snapshot("USO", "2027-01-15", 200.0)

        self.assertEqual(snapshot.bid, 0.40)
        self.assertEqual(snapshot.ask, 0.50)
        self.assertAlmostEqual(snapshot.mid, 0.45)
        self.assertAlmostEqual(snapshot.implied_volatility, 0.38)
        mock_ticker.option_chain.assert_called_once_with("2027-01-15")

    def test_missing_expiry_raises(self):
        mock_ticker = mock.Mock()
        mock_ticker.options = ("2026-06-19",)

        with mock.patch("scripts.uso_call_option_monitor.yf.Ticker", return_value=mock_ticker):
            with self.assertRaises(OptionDataError):
                fetch_call_option_snapshot("USO", "2027-01-15", 200.0)

    def test_missing_strike_raises(self):
        mock_chain = mock.Mock()
        mock_chain.calls = _make_calls_df()
        mock_ticker = mock.Mock()
        mock_ticker.options = ("2027-01-15",)
        mock_ticker.option_chain.return_value = mock_chain

        with mock.patch("scripts.uso_call_option_monitor.yf.Ticker", return_value=mock_ticker):
            with self.assertRaises(OptionDataError):
                fetch_call_option_snapshot("USO", "2027-01-15", 999.0)

    def test_falls_back_to_last_price_when_no_bid_ask(self):
        calls = pd.DataFrame(
            [{"strike": 200.0, "bid": 0.0, "ask": 0.0, "lastPrice": 0.42, "impliedVolatility": 0.30}]
        )
        mock_chain = mock.Mock()
        mock_chain.calls = calls
        mock_ticker = mock.Mock()
        mock_ticker.options = ("2027-01-15",)
        mock_ticker.option_chain.return_value = mock_chain

        with mock.patch("scripts.uso_call_option_monitor.yf.Ticker", return_value=mock_ticker):
            snapshot = fetch_call_option_snapshot("USO", "2027-01-15", 200.0)

        self.assertEqual(snapshot.mid, 0.42)


class EvaluateAlertTests(unittest.TestCase):
    def _snapshot(self, mid, iv):
        return OptionSnapshot(
            ticker="USO", expiry="2027-01-15", strike=200.0, bid=mid, ask=mid, mid=mid, implied_volatility=iv
        )

    def test_triggers_on_mid_price(self):
        triggered, reason = evaluate_alert(self._snapshot(0.55, 0.50), mid_threshold=0.55, iv_threshold=0.42)
        self.assertTrue(triggered)
        self.assertIn("中间价", reason)

    def test_triggers_on_iv(self):
        triggered, reason = evaluate_alert(self._snapshot(0.80, 0.42), mid_threshold=0.55, iv_threshold=0.42)
        self.assertTrue(triggered)
        self.assertIn("隐含波动率", reason)

    def test_no_trigger(self):
        triggered, reason = evaluate_alert(self._snapshot(0.80, 0.50), mid_threshold=0.55, iv_threshold=0.42)
        self.assertFalse(triggered)
        self.assertEqual(reason, "")

    def test_triggers_on_both(self):
        triggered, reason = evaluate_alert(self._snapshot(0.40, 0.30), mid_threshold=0.55, iv_threshold=0.42)
        self.assertTrue(triggered)
        self.assertIn("中间价", reason)
        self.assertIn("隐含波动率", reason)


class AppendCsvTests(unittest.TestCase):
    def test_creates_header_then_appends(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "sub" / "monitor.csv"
            row = {
                "date": "2026-07-05",
                "ticker": "USO",
                "expiry": "2027-01-15",
                "strike": 200.0,
                "bid": 0.4,
                "ask": 0.5,
                "mid": 0.45,
                "implied_volatility": 0.38,
                "alert_triggered": True,
                "alert_reason": "中间价 0.4500 <= 阈值 0.55",
            }
            append_csv(csv_path, row)
            append_csv(csv_path, {**row, "date": "2026-07-06"})

            with csv_path.open(encoding="utf-8") as f:
                rows = list(csv.DictReader(f))

            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["date"], "2026-07-05")
            self.assertEqual(rows[1]["date"], "2026-07-06")


class SendWxpusherTests(unittest.TestCase):
    def test_skips_without_app_token(self):
        result = send_wxpusher("content", "summary", "", ["uid1"], [])
        self.assertFalse(result)

    def test_skips_without_recipients(self):
        result = send_wxpusher("content", "summary", "token", [], [])
        self.assertFalse(result)

    def test_sends_successfully(self):
        mock_response = mock.Mock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {"code": 1000}

        with mock.patch("scripts.uso_call_option_monitor.requests.post", return_value=mock_response) as mock_post:
            result = send_wxpusher("content", "summary", "token", ["uid1"], [42])

        self.assertTrue(result)
        payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(payload["appToken"], "token")
        self.assertEqual(payload["uids"], ["uid1"])
        self.assertEqual(payload["topicIds"], [42])

    def test_handles_error_response(self):
        mock_response = mock.Mock()
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {"code": 1001, "msg": "invalid token"}

        with mock.patch("scripts.uso_call_option_monitor.requests.post", return_value=mock_response):
            result = send_wxpusher("content", "summary", "token", ["uid1"], [])

        self.assertFalse(result)


class ParseHelpersTests(unittest.TestCase):
    def test_parse_uid_list(self):
        self.assertEqual(parse_uid_list("uid1, uid2 ,uid3"), ["uid1", "uid2", "uid3"])
        self.assertEqual(parse_uid_list(""), [])
        self.assertEqual(parse_uid_list(None), [])

    def test_parse_topic_id_list(self):
        self.assertEqual(parse_topic_id_list("1,2, 3"), [1, 2, 3])
        self.assertEqual(parse_topic_id_list("1,x,3"), [1, 3])
        self.assertEqual(parse_topic_id_list(None), [])


class BuildAlertContentTests(unittest.TestCase):
    def test_content_includes_key_fields(self):
        snapshot = OptionSnapshot(
            ticker="USO", expiry="2027-01-15", strike=200.0, bid=0.4, ask=0.5, mid=0.45, implied_volatility=0.38
        )
        summary, content = build_alert_content(snapshot, "中间价 0.4500 <= 阈值 0.55", "2026-07-05")
        self.assertIn("USO", summary)
        self.assertIn("2027-01-15", content)
        self.assertIn("0.4500", content)
        self.assertIn("38.00%", content)


class MainFlowTests(unittest.TestCase):
    def test_dry_run_skips_csv_and_push(self):
        mock_chain = mock.Mock()
        mock_chain.calls = _make_calls_df()
        mock_ticker = mock.Mock()
        mock_ticker.options = ("2027-01-15",)
        mock_ticker.option_chain.return_value = mock_chain

        with mock.patch("scripts.uso_call_option_monitor.yf.Ticker", return_value=mock_ticker), \
             mock.patch("scripts.uso_call_option_monitor.setup_env"), \
             mock.patch("scripts.uso_call_option_monitor.append_csv") as mock_append, \
             mock.patch("scripts.uso_call_option_monitor.send_wxpusher") as mock_send:
            exit_code = main(["--dry-run"])

        self.assertEqual(exit_code, 0)
        mock_append.assert_not_called()
        mock_send.assert_not_called()

    def test_triggered_flow_writes_csv_and_pushes(self):
        mock_chain = mock.Mock()
        mock_chain.calls = _make_calls_df()
        mock_ticker = mock.Mock()
        mock_ticker.options = ("2027-01-15",)
        mock_ticker.option_chain.return_value = mock_chain

        with mock.patch("scripts.uso_call_option_monitor.yf.Ticker", return_value=mock_ticker), \
             mock.patch("scripts.uso_call_option_monitor.setup_env"), \
             mock.patch("scripts.uso_call_option_monitor.append_csv") as mock_append, \
             mock.patch("scripts.uso_call_option_monitor.send_wxpusher") as mock_send:
            exit_code = main(["--strike", "200", "--mid-threshold", "0.55", "--iv-threshold", "0.42"])

        self.assertEqual(exit_code, 0)
        mock_append.assert_called_once()
        csv_row = mock_append.call_args[0][1]
        self.assertTrue(csv_row["alert_triggered"])
        mock_send.assert_called_once()

    def test_unmatched_expiry_returns_error_code(self):
        mock_ticker = mock.Mock()
        mock_ticker.options = ("2026-06-19",)

        with mock.patch("scripts.uso_call_option_monitor.yf.Ticker", return_value=mock_ticker), \
             mock.patch("scripts.uso_call_option_monitor.setup_env"):
            exit_code = main(["--dry-run"])

        self.assertEqual(exit_code, 1)


if __name__ == "__main__":
    unittest.main()
