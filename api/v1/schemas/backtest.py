# -*- coding: utf-8 -*-
"""Backtest API schemas."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class BacktestRunRequest(BaseModel):
    code: Optional[str] = Field(None, description="仅回测指定股票")
    force: bool = Field(False, description="强制重新计算")
    eval_window_days: Optional[int] = Field(None, ge=1, le=120, description="评估窗口（交易日数）")
    min_age_days: Optional[int] = Field(None, ge=0, le=365, description="分析记录最小天龄（0=不限）")
    limit: int = Field(200, ge=1, le=2000, description="最多处理的分析记录数")


class BacktestRunResponse(BaseModel):
    processed: int = Field(..., description="候选记录数")
    saved: int = Field(..., description="写入回测结果数")
    completed: int = Field(..., description="完成回测数")
    insufficient: int = Field(..., description="数据不足数")
    errors: int = Field(..., description="错误数")


class BacktestResultItem(BaseModel):
    analysis_history_id: int
    code: str
    stock_name: Optional[str] = None
    analysis_date: Optional[str] = None
    eval_window_days: int
    engine_version: str
    eval_status: str
    evaluated_at: Optional[str] = None
    operation_advice: Optional[str] = None
    trend_prediction: Optional[str] = None
    position_recommendation: Optional[str] = None
    start_price: Optional[float] = None
    end_close: Optional[float] = None
    max_high: Optional[float] = None
    min_low: Optional[float] = None
    stock_return_pct: Optional[float] = None
    actual_return_pct: Optional[float] = None
    actual_movement: Optional[str] = None
    direction_expected: Optional[str] = None
    direction_correct: Optional[bool] = None
    outcome: Optional[str] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    hit_stop_loss: Optional[bool] = None
    hit_take_profit: Optional[bool] = None
    first_hit: Optional[str] = None
    first_hit_date: Optional[str] = None
    first_hit_trading_days: Optional[int] = None
    simulated_entry_price: Optional[float] = None
    simulated_exit_price: Optional[float] = None
    simulated_exit_reason: Optional[str] = None
    simulated_return_pct: Optional[float] = None


class BacktestResultsResponse(BaseModel):
    total: int
    page: int
    limit: int
    items: List[BacktestResultItem] = Field(default_factory=list)


class StrategyBacktestRequest(BaseModel):
    code: str = Field(..., description="股票代码，如 600519 / hk00700 / AAPL")
    strategy_name: str = Field(..., description="策略名称，如 ma_cross（均线金叉死叉）/ rsi（RSI 超买超卖）")
    strategy_params: Dict[str, Any] = Field(default_factory=dict, description="策略参数，随策略不同而不同")
    start_date: Optional[str] = Field(None, description="起始日期 YYYY-MM-DD（与 days 二选一）")
    end_date: Optional[str] = Field(None, description="结束日期 YYYY-MM-DD")
    days: int = Field(250, ge=30, le=3650, description="未指定 start_date 时回溯的交易日数")
    initial_capital: float = Field(100000.0, gt=0, description="初始资金")
    commission_rate: float = Field(0.0003, ge=0, le=0.05, description="单边手续费率")
    stop_loss_pct: Optional[float] = Field(None, gt=0, le=100, description="止损百分比，如 5 表示 -5%")
    take_profit_pct: Optional[float] = Field(None, gt=0, le=1000, description="止盈百分比，如 10 表示 +10%")
    timeframe: str = Field("daily", description="K 线周期：daily（日线）/ weekly（周线，由日线聚合得到）")


class StrategyTradeItem(BaseModel):
    entry_date: str
    entry_price: float
    exit_date: str
    exit_price: float
    exit_reason: str
    return_pct: float


class StrategyEquityPoint(BaseModel):
    date: str
    equity: float


class StrategyBacktestMetrics(BaseModel):
    total_return_pct: Optional[float] = None
    num_trades: int = 0
    win_rate_pct: Optional[float] = None
    avg_trade_return_pct: Optional[float] = None
    max_drawdown_pct: Optional[float] = None
    sharpe_ratio: Optional[float] = None


class StrategyOpenTrade(BaseModel):
    entry_date: str
    entry_price: float
    last_close: float
    unrealized_return_pct: float
    stop_loss_price: Optional[float] = None
    take_profit_price: Optional[float] = None


class StrategyBacktestResponse(BaseModel):
    status: str = Field(..., description="completed / insufficient_data / no_data")
    code: str
    data_source: Optional[str] = None
    strategy_name: str
    strategy_params: Dict[str, Any] = Field(default_factory=dict)
    timeframe: str = "daily"
    final_equity: Optional[float] = None
    open_position: Optional[bool] = None
    current_signal: Optional[str] = Field(None, description="最新一根 K 线的信号：buy / sell / hold")
    last_close: Optional[float] = None
    last_date: Optional[str] = None
    open_trade: Optional[StrategyOpenTrade] = None
    trades: List[StrategyTradeItem] = Field(default_factory=list)
    equity_curve: List[StrategyEquityPoint] = Field(default_factory=list)
    metrics: StrategyBacktestMetrics = Field(default_factory=StrategyBacktestMetrics)


class StrategySignalRequest(BaseModel):
    code: str = Field(..., description="股票代码，如 002428 / 600519 / hk00700 / AAPL")
    strategy_name: str = Field(..., description="策略名称，如 ma_cross / rsi")
    strategy_params: Dict[str, Any] = Field(default_factory=dict, description="策略参数")
    days: int = Field(250, ge=30, le=3650, description="用于计算指标的回溯交易日数")
    stop_loss_pct: Optional[float] = Field(None, gt=0, le=100, description="止损百分比，如 5 表示 -5%")
    take_profit_pct: Optional[float] = Field(None, gt=0, le=1000, description="止盈百分比，如 10 表示 +10%")
    timeframe: str = Field("daily", description="K 线周期：daily（日线）/ weekly（周线，由日线聚合得到）")


class StrategySignalResponse(BaseModel):
    status: str = Field(..., description="completed / insufficient_data / no_data")
    code: str
    data_source: Optional[str] = None
    strategy_name: str
    strategy_params: Dict[str, Any] = Field(default_factory=dict)
    timeframe: str = "daily"
    as_of_date: Optional[str] = None
    last_close: Optional[float] = None
    action: str = Field(..., description="buy_now / sell_now / hold_long / stay_flat / unknown")
    open_trade: Optional[StrategyOpenTrade] = None


class PerformanceMetrics(BaseModel):
    scope: str
    code: Optional[str] = None
    eval_window_days: int
    engine_version: str
    computed_at: Optional[str] = None

    total_evaluations: int
    completed_count: int
    insufficient_count: int
    long_count: int
    cash_count: int
    win_count: int
    loss_count: int
    neutral_count: int

    direction_accuracy_pct: Optional[float] = None
    win_rate_pct: Optional[float] = None
    neutral_rate_pct: Optional[float] = None
    avg_stock_return_pct: Optional[float] = None
    avg_simulated_return_pct: Optional[float] = None

    stop_loss_trigger_rate: Optional[float] = None
    take_profit_trigger_rate: Optional[float] = None
    ambiguous_rate: Optional[float] = None
    avg_days_to_first_hit: Optional[float] = None

    advice_breakdown: Dict[str, Any] = Field(default_factory=dict)
    diagnostics: Dict[str, Any] = Field(default_factory=dict)
