# USO 看涨期权监控脚本

独立工具，与主分析流程（`main.py`）和现有通知渠道（`src/notification_sender/`）无耦合，
用于每日盯盘 USO 指定到期日/行权价的看涨期权报价，触发阈值时通过 WxPusher 推送微信提醒。

## 功能

1. 通过 `yfinance` 拉取 USO 指定到期日的看涨期权链，取指定行权价的 `bid`/`ask`/中间价（`(bid+ask)/2`）和隐含波动率（IV）。
2. 当中间价 `<=` 阈值（默认 `0.55`）**或** IV `<=` 阈值（默认 `0.42`，即 42%）时，判定为触发。
3. 无论是否触发，当日快照都会追加写入 CSV（默认 `data/uso_call_option_monitor.csv`）。
4. 触发时通过 [WxPusher](https://wxpusher.zjiecode.com/) 推送文本消息到微信；未配置 WxPusher 时会跳过推送但仍写 CSV。

脚本：`scripts/uso_call_option_monitor.py`
测试：`tests/test_uso_call_option_monitor.py`（全部使用 mock，不发起真实网络请求）

## 快速开始

```bash
# 使用默认参数：USO / 到期日 2027-01-15 / 行权价 200 / 中间价阈值 0.55 / IV 阈值 0.42
python scripts/uso_call_option_monitor.py

# 自定义参数
python scripts/uso_call_option_monitor.py \
  --ticker USO --expiry 2027-01-15 --strike 200 \
  --mid-threshold 0.55 --iv-threshold 0.42

# 仅打印结果，不写 CSV、不推送（用于验证配置和网络连通性）
python scripts/uso_call_option_monitor.py --dry-run
```

## 配置项（`.env`）

详见 `.env.example` 中 "USO 看涨期权监控脚本" 段落：

| 变量 | 说明 | 是否必填 |
| --- | --- | --- |
| `WXPUSHER_APP_TOKEN` | WxPusher 应用 Token（[WxPusher 后台](https://wxpusher.zjiecode.com/admin/)创建应用后获取） | 需要推送时必填 |
| `WXPUSHER_UIDS` | 接收提醒的微信用户 UID，逗号分隔 | 与 `WXPUSHER_TOPIC_IDS` 至少配置一个 |
| `WXPUSHER_TOPIC_IDS` | 接收提醒的 WxPusher 主题 ID，逗号分隔 | 与 `WXPUSHER_UIDS` 至少配置一个 |
| `USO_MONITOR_CSV_PATH` | CSV 存档路径，默认 `data/uso_call_option_monitor.csv` | 否 |

未配置 `WXPUSHER_APP_TOKEN` 或收件人（UID/主题）时，脚本会记录警告日志并跳过推送，不会中断执行、不影响 CSV 写入。

## CSV 字段

`date, ticker, expiry, strike, bid, ask, mid, implied_volatility, alert_triggered, alert_reason`

首次写入时自动生成表头；此后每次运行追加一行。

## Windows 任务计划配置

使用 `scripts/schedule-uso-monitor-task.ps1` 注册每日定时任务：

```powershell
# 预览将要注册的配置，不实际创建任务
powershell -ExecutionPolicy Bypass -File scripts\schedule-uso-monitor-task.ps1 -DryRun

# 实际注册：每天本地时间 16:35 运行一次
powershell -ExecutionPolicy Bypass -File scripts\schedule-uso-monitor-task.ps1 -Time 16:35
```

**时区提醒**：`-Time` 使用本机所在时区的本地时间。美股常规交易时段收盘时间为
`16:00 America/New_York`，若本机时区不是美东时间，需自行换算为对应本地时间；
美国夏令时（3 月）/冬令时（11 月）切换前后，换算结果会相差 1 小时，需要重新核对。

任务创建后可用以下命令验证/管理：

```powershell
schtasks /query /tn USOCallOptionMonitor /v /fo list
schtasks /run /tn USOCallOptionMonitor        # 立即手动触发一次，验证是否可正常执行
schtasks /delete /tn USOCallOptionMonitor /f  # 删除该计划任务
```

## 验证情况与已知限制

- 单元测试（19 项，覆盖期权匹配、中间价兜底、阈值触发/不触发、CSV 追加、WxPusher 请求体和错误处理、CLI 主流程）已本地跑通：`python -m pytest tests/test_uso_call_option_monitor.py`。
- **未验证**：本仓库当前开发环境的出站网络策略不允许访问 Yahoo Finance（`fc.yahoo.com` 等）和 WxPusher 域名，因此未能进行真实的 `yfinance` 拉取和 WxPusher 真实推送验证。首次在你本机/服务器上使用前，建议先执行一次 `--dry-run` 确认能正常拉到期权数据，再配置好 WxPusher 后不带 `--dry-run` 跑一次确认能收到微信推送。
- 若 2027-01-15 该到期日或行权价 200 在某个交易日缺少报价（例如尚未挂牌、临近到期或流动性问题），脚本会记录错误日志并以非零退出码结束，不会写入 CSV，也不会产生误报推送。
