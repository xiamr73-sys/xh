#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -d .venv ]; then
  python3 -m venv .venv
fi

source .venv/bin/activate
pip install -U pip >/dev/null
pip install -r requirements.txt

mkdir -p data/logs

if [ -f data/logs/spot_inflow_monitor.pid ] && kill -0 "$(cat data/logs/spot_inflow_monitor.pid)" 2>/dev/null; then
  echo "monitor already running pid=$(cat data/logs/spot_inflow_monitor.pid)"
  exit 0
fi

: "${DISCORD_WEBHOOK_URL:?Please export DISCORD_WEBHOOK_URL first}"

nohup python3 -u -m binance_futures_monitor.spot_inflow_multi_exchange_monitor \
  --exchanges binance,bybit,okx,coinbase,kraken,kucoin,bitget,gateio,mexc,htx,upbit,bithumb \
  --include-korea-exchanges false \
  --symbols all \
  --quote-whitelist USDT,USD,USDC,FDUSD,KRW \
  --window-sec 1800 \
  --ranking-interval-sec "${SPOT_INFLOW_RANKING_INTERVAL_SEC:-1800}" \
  --ranking-push-top-n "${SPOT_INFLOW_RANKING_PUSH_TOP_N:-20}" \
  --ranking-db-top-n "${SPOT_INFLOW_RANKING_DB_TOP_N:-100}" \
  --exclude-top-marketcap-n "${SPOT_INFLOW_EXCLUDE_TOP_MCAP_N:-20}" \
  --exclude-stablecoins "${SPOT_INFLOW_EXCLUDE_STABLECOINS:-true}" \
  --require-binance-futures "${SPOT_INFLOW_REQUIRE_BINANCE_FUTURES:-true}" \
  --ranking-db-file data/logs/spot_inflow_rankings.db \
  --max-pairs-per-cycle 80 \
  --korea-max-pairs-per-cycle 20 \
  --exchange-timeout-ms 30000 \
  --exchange-start-jitter-sec 0.4 \
  --poll-interval-sec 2.5 \
  --krw-per-usdt 1400 \
  --min-net-inflow-usdt 0 \
  --min-quote-volume-usdt 0 \
  --discord-retry-max 3 \
  --discord-min-interval-sec 0.25 \
  --discord-webhook-url "$DISCORD_WEBHOOK_URL" \
  > data/logs/spot_inflow_monitor.out 2>&1 &

echo $! > data/logs/spot_inflow_monitor.pid
echo "started pid=$(cat data/logs/spot_inflow_monitor.pid)"
