# -*- coding: utf-8 -*-
"""
===================================
USO 看涨期权监控脚本
===================================

用途：
    每日拉取 USO 指定到期日/行权价的看涨期权快照（bid/ask/中间价/隐含波动率），
    当中间价或隐含波动率触发阈值时，通过 WxPusher 推送提醒到微信；
    无论是否触发提醒，当日快照都会追加写入 CSV 存档。

用法：
    python scripts/uso_call_option_monitor.py
    python scripts/uso_call_option_monitor.py --strike 200 --expiry 2027-01-15 \
        --mid-threshold 0.55 --iv-threshold 0.42
    python scripts/uso_call_option_monitor.py --dry-run   # 仅打印结果，不推送、不写 CSV

依赖环境变量（详见 .env.example，均可缺省，缺省时跳过推送但仍写 CSV）：
    WXPUSHER_APP_TOKEN   WxPusher 应用 Token
    WXPUSHER_UIDS        接收提醒的微信用户 UID，逗号分隔（与 WXPUSHER_TOPIC_IDS 至少配置一个）
    WXPUSHER_TOPIC_IDS   接收提醒的 WxPusher 主题 ID，逗号分隔
    USO_MONITOR_CSV_PATH 数据落盘 CSV 路径，默认 data/uso_call_option_monitor.csv

详见 docs/uso-call-option-monitor.md。
"""

import argparse
import csv
import logging
import os
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import List, Optional, Tuple

import requests
import yfinance as yf

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.config import setup_env  # noqa: E402

logger = logging.getLogger("uso_call_option_monitor")

WXPUSHER_SEND_URL = "https://wxpusher.zjiecode.com/api/send/message"

DEFAULT_TICKER = "USO"
DEFAULT_EXPIRY = "2027-01-15"
DEFAULT_STRIKE = 200.0
DEFAULT_MID_THRESHOLD = 0.55
DEFAULT_IV_THRESHOLD = 0.42
DEFAULT_CSV_PATH = "data/uso_call_option_monitor.csv"

CSV_FIELDS = [
    "date",
    "ticker",
    "expiry",
    "strike",
    "bid",
    "ask",
    "mid",
    "implied_volatility",
    "alert_triggered",
    "alert_reason",
]


class OptionDataError(RuntimeError):
    """期权数据获取失败"""


@dataclass
class OptionSnapshot:
    ticker: str
    expiry: str
    strike: float
    bid: float
    ask: float
    mid: float
    implied_volatility: float


def fetch_call_option_snapshot(ticker: str, expiry: str, strike: float) -> OptionSnapshot:
    """通过 yfinance 拉取指定到期日/行权价的看涨期权快照"""
    tk = yf.Ticker(ticker)

    available_expirations = tk.options
    if expiry not in available_expirations:
        raise OptionDataError(
            f"{ticker} 未找到到期日 {expiry} 的期权链；"
            f"可用到期日：{', '.join(available_expirations) or '无'}"
        )

    chain = tk.option_chain(expiry)
    calls = chain.calls
    matched = calls[calls["strike"] == strike]
    if matched.empty:
        available_strikes = sorted(calls["strike"].unique().tolist())
        raise OptionDataError(
            f"{ticker} {expiry} 未找到行权价 {strike} 的看涨期权；"
            f"可用行权价（部分）：{available_strikes[:10]}"
        )

    row = matched.iloc[0]
    bid = float(row.get("bid") or 0.0)
    ask = float(row.get("ask") or 0.0)
    iv = float(row.get("impliedVolatility") or 0.0)
    # bid/ask 均缺失（无报价）时，退化用最新成交价代替中间价
    mid = (bid + ask) / 2 if (bid > 0 and ask > 0) else float(row.get("lastPrice") or 0.0)

    return OptionSnapshot(
        ticker=ticker,
        expiry=expiry,
        strike=strike,
        bid=bid,
        ask=ask,
        mid=mid,
        implied_volatility=iv,
    )


def evaluate_alert(snapshot: OptionSnapshot, mid_threshold: float, iv_threshold: float) -> Tuple[bool, str]:
    """中间价 <= mid_threshold 或 IV <= iv_threshold 时触发提醒"""
    reasons: List[str] = []
    if snapshot.mid <= mid_threshold:
        reasons.append(f"中间价 {snapshot.mid:.4f} <= 阈值 {mid_threshold}")
    if snapshot.implied_volatility <= iv_threshold:
        reasons.append(f"隐含波动率 {snapshot.implied_volatility:.2%} <= 阈值 {iv_threshold:.0%}")
    return bool(reasons), "; ".join(reasons)


def append_csv(csv_path: Path, row: dict) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def build_alert_content(snapshot: OptionSnapshot, reason: str, snapshot_date: str) -> Tuple[str, str]:
    summary = f"USO {snapshot.expiry} C{snapshot.strike:.0f} 触发提醒"
    content = (
        "USO 看涨期权监控提醒\n"
        f"到期日：{snapshot.expiry}\n"
        f"行权价：{snapshot.strike:.0f}\n"
        f"Bid/Ask：{snapshot.bid:.4f} / {snapshot.ask:.4f}\n"
        f"中间价：{snapshot.mid:.4f}\n"
        f"隐含波动率：{snapshot.implied_volatility:.2%}\n"
        f"触发条件：{reason}\n"
        f"数据日期：{snapshot_date}"
    )
    return summary, content


def send_wxpusher(
    content: str,
    summary: str,
    app_token: str,
    uids: List[str],
    topic_ids: List[int],
    *,
    timeout_seconds: float = 10,
) -> bool:
    """通过 WxPusher 推送文本消息到微信"""
    if not app_token:
        logger.warning("WXPUSHER_APP_TOKEN 未配置，跳过推送")
        return False
    if not uids and not topic_ids:
        logger.warning("未配置 WXPUSHER_UIDS 或 WXPUSHER_TOPIC_IDS，跳过推送")
        return False

    payload = {
        "appToken": app_token,
        "content": content,
        "summary": summary[:100],
        "contentType": 1,
    }
    if uids:
        payload["uids"] = uids
    if topic_ids:
        payload["topicIds"] = topic_ids

    try:
        response = requests.post(WXPUSHER_SEND_URL, json=payload, timeout=timeout_seconds)
        response.raise_for_status()
        result = response.json()
        if result.get("code") == 1000:
            logger.info("WxPusher 推送成功")
            return True
        logger.error("WxPusher 返回错误: %s", result)
        return False
    except Exception as exc:
        logger.error("WxPusher 推送异常: %s", exc)
        return False


def parse_uid_list(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def parse_topic_id_list(raw: Optional[str]) -> List[int]:
    if not raw:
        return []
    result = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        try:
            result.append(int(item))
        except ValueError:
            logger.warning("忽略非法的 WXPUSHER_TOPIC_IDS 值: %s", item)
    return result


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="USO 看涨期权监控")
    parser.add_argument("--ticker", default=DEFAULT_TICKER, help="标的代码，默认 USO")
    parser.add_argument("--expiry", default=DEFAULT_EXPIRY, help="期权到期日 YYYY-MM-DD")
    parser.add_argument("--strike", type=float, default=DEFAULT_STRIKE, help="行权价")
    parser.add_argument("--mid-threshold", type=float, default=DEFAULT_MID_THRESHOLD, help="中间价告警阈值")
    parser.add_argument("--iv-threshold", type=float, default=DEFAULT_IV_THRESHOLD, help="隐含波动率告警阈值（如 0.42 表示 42%%）")
    parser.add_argument(
        "--csv-path",
        default=os.environ.get("USO_MONITOR_CSV_PATH", DEFAULT_CSV_PATH),
        help="CSV 存档路径",
    )
    parser.add_argument("--dry-run", action="store_true", help="仅打印结果，不推送、不写 CSV")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    setup_env()
    args = parse_args(argv)

    try:
        snapshot = fetch_call_option_snapshot(args.ticker, args.expiry, args.strike)
    except OptionDataError as exc:
        logger.error(str(exc))
        return 1

    triggered, reason = evaluate_alert(snapshot, args.mid_threshold, args.iv_threshold)
    today_str = date.today().isoformat()

    logger.info(
        "%s %s strike=%.2f bid=%.4f ask=%.4f mid=%.4f iv=%.2f%% 触发=%s",
        snapshot.ticker,
        snapshot.expiry,
        snapshot.strike,
        snapshot.bid,
        snapshot.ask,
        snapshot.mid,
        snapshot.implied_volatility * 100,
        triggered,
    )

    if args.dry_run:
        print(f"[dry-run] triggered={triggered} reason={reason}")
        return 0

    append_csv(
        Path(args.csv_path),
        {
            "date": today_str,
            "ticker": snapshot.ticker,
            "expiry": snapshot.expiry,
            "strike": snapshot.strike,
            "bid": snapshot.bid,
            "ask": snapshot.ask,
            "mid": round(snapshot.mid, 4),
            "implied_volatility": round(snapshot.implied_volatility, 6),
            "alert_triggered": triggered,
            "alert_reason": reason,
        },
    )

    if not triggered:
        logger.info("未触发阈值条件，跳过推送")
        return 0

    summary, content = build_alert_content(snapshot, reason, today_str)
    send_wxpusher(
        content,
        summary,
        os.environ.get("WXPUSHER_APP_TOKEN", ""),
        parse_uid_list(os.environ.get("WXPUSHER_UIDS")),
        parse_topic_id_list(os.environ.get("WXPUSHER_TOPIC_IDS")),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
