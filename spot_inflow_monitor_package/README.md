# 现货流入增量监控打包版

这个目录是可直接恢复运行的“12交易所现货净流入 Top20 监控”打包内容。

## 包含内容
- `binance_futures_monitor/spot_inflow_multi_exchange_monitor.py`：主程序
- `tests/test_spot_inflow_multi_exchange_monitor.py`：核心单测
- `scripts/start_monitor.sh`：启动脚本
- `scripts/stop_monitor.sh`：停止脚本
- `scripts/status_monitor.sh`：状态检查脚本
- `RECOVERY_GUIDE.md`：恢复指南（完整流程）

## 快速启动
```bash
cd spot_inflow_monitor_package
export DISCORD_WEBHOOK_URL='你的webhook'
bash scripts/start_monitor.sh
```

## 停止
```bash
bash scripts/stop_monitor.sh
```
