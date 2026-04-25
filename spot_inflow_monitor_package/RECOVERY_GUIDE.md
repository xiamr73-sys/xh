# 恢复指南（Spot Inflow Monitor）

## 1. 目标
恢复“总榜 Top20 + 韩国榜 Top20 + 交叉汇总”的半小时推送监控，规则如下：
- 监控交易所：`binance,bybit,okx,coinbase,kraken,kucoin,bitget,gateio,mexc,htx,upbit,bithumb`
- 监控范围：所有币种现货
- 过滤规则：
  - 剔除市值 Top20
  - 剔除稳定币
  - 剔除币安无合约币种
- 存储：每 30 分钟入库 Top100
- 推送：每 30 分钟推送 Top20（总榜/韩国榜/交叉汇总）

## 2. 环境要求
- Linux / macOS
- Python 3.9+
- 网络可访问交易所 API 与 Discord webhook

## 3. 部署步骤
```bash
cd spot_inflow_monitor_package
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

设置 webhook：
```bash
export DISCORD_WEBHOOK_URL='https://discord.com/api/webhooks/xxxx/yyyy'
```

启动：
```bash
bash scripts/start_monitor.sh
```

## 4. 运行检查
```bash
bash scripts/status_monitor.sh
```

关键文件：
- 运行日志：`data/logs/spot_inflow_monitor.out`
- 进程 PID：`data/logs/spot_inflow_monitor.pid`
- 排行数据库：`data/logs/spot_inflow_rankings.db`

## 5. 数据恢复
只要保留 `data/logs/spot_inflow_rankings.db`，历史快照即可恢复。
迁移时把该文件拷贝到新机器同路径即可。

## 6. 故障排查
- Discord 无消息：
  - 检查 `DISCORD_WEBHOOK_URL` 是否有效
  - 查看日志里 `discord route failed` / `gaierror` / `timeout`
- 韩国榜为空：
  - 查看日志中 `upbit/bithumb direct fetch failed`
  - 检查本机网络 TLS/DNS
- 进程无响应：
  - 先 `bash scripts/stop_monitor.sh`
  - 再 `bash scripts/start_monitor.sh`

## 7. 验证（建议）
```bash
python3 -m unittest tests.test_spot_inflow_multi_exchange_monitor -v
```
