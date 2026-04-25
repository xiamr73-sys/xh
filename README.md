# xh - 现货监控打包仓库

本仓库用于存放现货流入监控程序的可恢复打包版本。

## 当前包
- 目录：`spot_inflow_monitor_package/`
- 压缩包：`spot_inflow_monitor_package_20260425.tar.gz`
- 恢复文档：`spot_inflow_monitor_package/RECOVERY_GUIDE.md`

## 一键恢复（简版）
```bash
tar -xzf spot_inflow_monitor_package_20260425.tar.gz
cd spot_inflow_monitor_package
export DISCORD_WEBHOOK_URL='你的webhook'
bash scripts/start_monitor.sh
```
