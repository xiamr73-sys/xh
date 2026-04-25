#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import tempfile
import asyncio
import unittest

from binance_futures_monitor.spot_inflow_multi_exchange_monitor import (
    MonitorConfig,
    MultiExchangeSpotInflowMonitor,
    RankingRow,
    build_direct_markets,
    parse_direct_trades,
    parse_exchanges,
    parse_quote_whitelist,
    parse_symbols,
    resolve_spot_pairs,
)


class _FakeExchange:
    def __init__(self):
        self.markets = {
            "BTC/USDT": {"spot": True, "active": True, "base": "BTC", "quote": "USDT", "symbol": "BTC/USDT"},
            "ETH/USDT": {"spot": True, "active": True, "base": "ETH", "quote": "USDT", "symbol": "ETH/USDT"},
            "BTC/USDT:USDT": {
                "spot": False,
                "active": True,
                "base": "BTC",
                "quote": "USDT",
                "symbol": "BTC/USDT:USDT",
            },
        }


class TestSpotInflowMultiExchangeMonitor(unittest.TestCase):
    def test_parse_symbols(self):
        symbols = parse_symbols("BTCUSDT, eth/usdt,INVALID")
        self.assertEqual(symbols, ("BTC/USDT", "ETH/USDT"))

    def test_parse_symbols_all(self):
        symbols = parse_symbols("all")
        self.assertEqual(symbols, ("__ALL_SYMBOLS__",))

    def test_parse_quote_whitelist_all(self):
        quotes = parse_quote_whitelist("all")
        self.assertEqual(quotes, tuple())

    def test_parse_exchanges_all_respects_max(self):
        exchanges = parse_exchanges("all", 5)
        self.assertGreaterEqual(len(exchanges), 1)
        self.assertLessEqual(len(exchanges), 5)

    def test_resolve_spot_pairs(self):
        resolved = resolve_spot_pairs(
            "binance",
            _FakeExchange(),
            ("BTC/USDT", "ETH/USDT", "SOL/USDT"),
            ("USDT",),
        )
        self.assertIn("BTC/USDT", resolved)
        self.assertIn("ETH/USDT", resolved)
        self.assertNotIn("SOL/USDT", resolved)
        self.assertEqual(resolved["BTC/USDT"][0], "BTC/USDT")

    def test_resolve_spot_pairs_all_mode(self):
        resolved = resolve_spot_pairs(
            "binance",
            _FakeExchange(),
            ("__ALL_SYMBOLS__",),
            ("USDT",),
        )
        self.assertIn("BTC/USDT", resolved)
        self.assertIn("ETH/USDT", resolved)

    def test_korea_quote_fallback(self):
        class _KrExchange:
            def __init__(self):
                self.markets = {
                    "BTC/KRW": {"spot": True, "active": True, "base": "BTC", "quote": "KRW", "symbol": "BTC/KRW"},
                    "ETH/KRW": {"spot": True, "active": True, "base": "ETH", "quote": "KRW", "symbol": "ETH/KRW"},
                }

        resolved = resolve_spot_pairs("upbit", _KrExchange(), ("BTC/USDT", "ETH/USDT"), ("KRW", "USDT"))
        self.assertIn("BTC/USDT", resolved)
        self.assertEqual(resolved["BTC/USDT"][0], "BTC/KRW")
        self.assertEqual(resolved["BTC/USDT"][1], "KRW")

    def test_ingest_and_alert(self):
        cfg = MonitorConfig(
            exchanges=("binance",),
            symbols=("BTC/USDT",),
            include_aggregate=True,
            include_per_exchange=True,
            window_sec=120.0,
            min_net_inflow_usdt=800.0,
            min_increment_usdt=300.0,
            min_quote_volume_usdt=400.0,
            min_buy_ratio=0.55,
            min_zscore=0.0,
            alert_cooldown_sec=60.0,
        )
        monitor = MultiExchangeSpotInflowMonitor(cfg)

        # Warmup baseline.
        for i in range(5):
            monitor.ingest_trade("binance", "BTC/USDT", ts_ms=1_000 + i * 1_000, quote_value=150.0, is_taker_buy=True)
            monitor.evaluate_scope("ALL:BTCUSDT", now_ms=2_000 + i * 1_000)

        # Burst to trigger.
        monitor.ingest_trade("binance", "BTC/USDT", ts_ms=10_000, quote_value=600.0, is_taker_buy=True)
        alert = monitor.evaluate_scope("ALL:BTCUSDT", now_ms=10_100)
        self.assertIsNotNone(alert)
        assert alert is not None
        self.assertGreater(alert.increment, 300.0)

        # Cooldown blocks repeated alert.
        monitor.ingest_trade("binance", "BTC/USDT", ts_ms=11_000, quote_value=200.0, is_taker_buy=True)
        alert2 = monitor.evaluate_scope("ALL:BTCUSDT", now_ms=11_100)
        self.assertIsNone(alert2)

        # Per-exchange scope also receives data.
        ex_stats = monitor.states["BINANCE:BTCUSDT"].window.snapshot(now_ms=11_100)
        self.assertGreater(ex_stats.quote_volume, 0.0)

    def test_krw_normalization(self):
        cfg = MonitorConfig(exchanges=("upbit",), symbols=("BTC/USDT",), krw_per_usdt=1400.0)
        monitor = MultiExchangeSpotInflowMonitor(cfg)
        val = monitor._normalize_quote_to_usdt(1_400_000.0, "KRW")
        self.assertAlmostEqual(val, 1000.0, places=6)

    def test_filter_logic(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = MonitorConfig(
                exchanges=("binance",),
                symbols=("BTC/USDT",),
                ranking_db_file=f"{td}/rank.db",
                exclude_top_marketcap_n=20,
                exclude_stablecoins=True,
                require_binance_futures=True,
            )
            monitor = MultiExchangeSpotInflowMonitor(cfg)
            monitor._top_marketcap_excluded = {"BTC"}
            monitor._binance_futures_bases = {"ETH", "SOL"}
            self.assertTrue(monitor._should_exclude_base("BTC"))   # top mcap
            self.assertTrue(monitor._should_exclude_base("USDT"))  # stablecoin
            self.assertTrue(monitor._should_exclude_base("DOGE"))  # no futures
            self.assertFalse(monitor._should_exclude_base("ETH"))  # allowed

    def test_ranking_discord_compact_format(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = MonitorConfig(exchanges=("binance",), symbols=("BTC/USDT",), ranking_db_file=f"{td}/rank.db")
            monitor = MultiExchangeSpotInflowMonitor(cfg)
            rows = [
                RankingRow(
                    rank=1,
                    base_symbol="BTC",
                    coin_name="Bitcoin",
                    market_cap_usd=1_500_000_000_000.0,
                    fdv_usd=None,
                    net_inflow_usdt=2_000_000.0,
                    top_exchange="binance",
                    top_exchange_net_inflow_usdt=1_100_000.0,
                    growth_multiple=19.8,
                    history_points=48,
                )
            ]
            msg = monitor._format_ranking_discord(
                snapshot_ts=1_700_000_000,
                ranking_rows=rows,
                top_counts_24h={"BTC": 3},
                board="GLOBAL",
            )
            self.assertEqual(
                msg,
                "【总榜Top20】\n**🔥⭐️btcusdt⭐️/fdv:1500.00B/binance/19.8倍/3次**",
            )

    def test_cross_board_summary_format(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = MonitorConfig(exchanges=("binance",), symbols=("BTC/USDT",), ranking_db_file=f"{td}/rank.db")
            monitor = MultiExchangeSpotInflowMonitor(cfg)
            global_rows = [
                RankingRow(
                    rank=1,
                    base_symbol="BTC",
                    coin_name="Bitcoin",
                    market_cap_usd=None,
                    fdv_usd=None,
                    net_inflow_usdt=100.0,
                    top_exchange="BINANCE",
                    top_exchange_net_inflow_usdt=80.0,
                    growth_multiple=2.0,
                    history_points=10,
                ),
                RankingRow(
                    rank=2,
                    base_symbol="ETH",
                    coin_name="Ethereum",
                    market_cap_usd=None,
                    fdv_usd=None,
                    net_inflow_usdt=90.0,
                    top_exchange="OKX",
                    top_exchange_net_inflow_usdt=70.0,
                    growth_multiple=1.8,
                    history_points=10,
                ),
            ]
            korea_rows = [
                RankingRow(
                    rank=1,
                    base_symbol="ETH",
                    coin_name="Ethereum",
                    market_cap_usd=None,
                    fdv_usd=None,
                    net_inflow_usdt=120.0,
                    top_exchange="UPBIT",
                    top_exchange_net_inflow_usdt=100.0,
                    growth_multiple=3.0,
                    history_points=10,
                )
            ]
            msg = monitor._format_cross_board_summary_discord(global_rows=global_rows, korea_rows=korea_rows)
            self.assertEqual(
                msg,
                "【交叉汇总Top20】\n⭐️ethusdt⭐️/总榜#2/韩国榜#1",
            )

    def test_ranking_discord_no_highlight_when_growth_not_over_10x(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = MonitorConfig(exchanges=("binance",), symbols=("BTC/USDT",), ranking_db_file=f"{td}/rank.db")
            monitor = MultiExchangeSpotInflowMonitor(cfg)
            rows = [
                RankingRow(
                    rank=1,
                    base_symbol="ETH",
                    coin_name="Ethereum",
                    market_cap_usd=450_000_000_000.0,
                    fdv_usd=None,
                    net_inflow_usdt=1_000_000.0,
                    top_exchange="okx",
                    top_exchange_net_inflow_usdt=500_000.0,
                    growth_multiple=8.7,
                    history_points=48,
                )
            ]
            msg = monitor._format_ranking_discord(
                snapshot_ts=1_700_000_000,
                ranking_rows=rows,
                top_counts_24h={"ETH": 5},
                board="GLOBAL",
            )
            self.assertEqual(
                msg,
                "【总榜Top20】\n⭐️ethusdt⭐️/fdv:450.00B/okx/8.7倍/5次",
            )

    def test_korea_board_build_rows(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = MonitorConfig(
                exchanges=("binance", "upbit", "bithumb"),
                symbols=("BTC/USDT",),
                ranking_db_file=f"{td}/rank.db",
                require_binance_futures=False,
                exclude_top_marketcap_n=0,
                exclude_stablecoins=False,
                min_net_inflow_usdt=0.0,
                min_quote_volume_usdt=0.0,
            )
            monitor = MultiExchangeSpotInflowMonitor(cfg)
            monitor.ingest_trade("binance", "BTC/USDT", ts_ms=1_000, quote_value=100.0, is_taker_buy=True)
            monitor.ingest_trade("upbit", "BTC/USDT", ts_ms=1_000, quote_value=200.0, is_taker_buy=True)
            monitor.ingest_trade("bithumb", "BTC/USDT", ts_ms=1_000, quote_value=50.0, is_taker_buy=False)

            _, global_rows = asyncio.run(
                monitor._build_ranking_rows(snapshot_ts=2, board="GLOBAL")
            )
            _, korea_rows = asyncio.run(
                monitor._build_ranking_rows(
                    snapshot_ts=2,
                    board="KOREA",
                    exchange_filter={"UPBIT", "BITHUMB"},
                )
            )

            self.assertEqual(len(global_rows), 1)
            self.assertEqual(len(korea_rows), 1)
            self.assertAlmostEqual(global_rows[0].net_inflow_usdt, 250.0, places=6)
            self.assertAlmostEqual(korea_rows[0].net_inflow_usdt, 150.0, places=6)
            self.assertEqual(global_rows[0].top_exchange, "UPBIT")
            self.assertEqual(korea_rows[0].top_exchange, "UPBIT")

    def test_board_specific_db_isolation(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = MonitorConfig(
                exchanges=("binance",),
                symbols=("BTC/USDT",),
                ranking_db_file=f"{td}/rank.db",
                require_binance_futures=False,
                exclude_top_marketcap_n=0,
                exclude_stablecoins=False,
            )
            monitor = MultiExchangeSpotInflowMonitor(cfg)
            row = RankingRow(
                rank=1,
                base_symbol="BTC",
                coin_name="Bitcoin",
                market_cap_usd=1_500_000_000_000.0,
                fdv_usd=1_800_000_000_000.0,
                net_inflow_usdt=10.0,
                top_exchange="BINANCE",
                top_exchange_net_inflow_usdt=10.0,
                growth_multiple=2.0,
                history_points=48,
            )
            monitor._store_snapshot(1_000, [("BTC", 10.0, 100.0)], [row], board="GLOBAL")
            monitor._store_snapshot(1_000, [("BTC", 5.0, 80.0)], [row], board="KOREA")

            means_global = monitor._load_recent_24h_means(2_000, board="GLOBAL")
            means_korea = monitor._load_recent_24h_means(2_000, board="KOREA")
            counts_global = monitor._load_recent_24h_top_counts(2_000, 20, board="GLOBAL")
            counts_korea = monitor._load_recent_24h_top_counts(2_000, 20, board="KOREA")

            self.assertAlmostEqual(means_global["BTC"][0], 10.0, places=6)
            self.assertAlmostEqual(means_korea["BTC"][0], 5.0, places=6)
            self.assertEqual(counts_global.get("BTC"), 1)
            self.assertEqual(counts_korea.get("BTC"), 1)

    def test_pairs_per_cycle_for_exchange(self):
        cfg = MonitorConfig(
            exchanges=("binance", "upbit"),
            symbols=("BTC/USDT",),
            max_pairs_per_cycle=80,
            korea_max_pairs_per_cycle=20,
        )
        monitor = MultiExchangeSpotInflowMonitor(cfg)
        self.assertEqual(monitor._pairs_per_cycle_for_exchange("upbit"), 20)
        self.assertEqual(monitor._pairs_per_cycle_for_exchange("bithumb"), 20)
        self.assertEqual(monitor._pairs_per_cycle_for_exchange("binance"), 80)

    def test_build_direct_markets_upbit(self):
        payload = [
            {"market": "KRW-BTC"},
            {"market": "USDT-ETH"},
        ]
        markets = build_direct_markets("upbit", payload)
        self.assertIn("BTC/KRW", markets)
        self.assertEqual(markets["BTC/KRW"]["symbol"], "KRW-BTC")
        self.assertIn("ETH/USDT", markets)

    def test_build_direct_markets_bithumb(self):
        payload = {"status": "0000", "data": {"BTC": {}, "ETH": {}, "date": "123"}}
        markets = build_direct_markets("bithumb", payload)
        self.assertIn("BTC/KRW", markets)
        self.assertIn("ETH/KRW", markets)
        self.assertNotIn("DATE/KRW", markets)

    def test_parse_direct_trades_upbit(self):
        payload = [
            {
                "timestamp": 1775926346530,
                "trade_price": 108686000.0,
                "trade_volume": 0.001,
                "ask_bid": "BID",
                "sequential_id": 12345,
            }
        ]
        trades = parse_direct_trades("upbit", payload)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["side"], "buy")
        self.assertEqual(trades[0]["id"], "12345")

    def test_parse_direct_trades_bithumb(self):
        payload = {
            "status": "0000",
            "data": [
                {
                    "transaction_date": "2026-04-12 01:52:24",
                    "type": "bid",
                    "units_traded": "0.00015965",
                    "price": "108739000",
                    "total": "17360",
                }
            ],
        }
        trades = parse_direct_trades("bithumb", payload)
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["side"], "buy")
        self.assertEqual(trades[0]["cost"], 17360.0)

    def test_discord_webhook_candidates_with_fallback_hosts(self):
        url = "https://discord.com/api/webhooks/123/abc"
        out = MultiExchangeSpotInflowMonitor._build_discord_webhook_candidates(url)
        self.assertEqual(
            out,
            [
                "https://discord.com/api/webhooks/123/abc",
                "https://ptb.discord.com/api/webhooks/123/abc",
                "https://canary.discord.com/api/webhooks/123/abc",
            ],
        )

    def test_discord_webhook_candidates_non_discord_host(self):
        url = "https://example.com/hook"
        out = MultiExchangeSpotInflowMonitor._build_discord_webhook_candidates(url)
        self.assertEqual(out, [url])


if __name__ == "__main__":
    unittest.main()
