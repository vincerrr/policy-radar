# -*- coding: utf-8 -*-
"""宏观经济指标子包单元测试（完全离线）。"""
from __future__ import annotations

from datetime import date

from policy_radar import macro
from policy_radar.macro import calendar, fetcher, indicators
from policy_radar.macro import store as macro_store


class TestFormatting:
    def test_format_secondary_converts_yi_to_wan_yi(self):
        assert indicators.format_secondary_value(334192.9, "亿元") == "33.42 万亿元"
        assert indicators.format_secondary_value(12.34, "%") == "12.34 %"

    def test_format_delta_converts_rate_to_bp(self):
        assert indicators.format_delta(-0.1, "level_rate", "个基点") == "-10 个基点"
        assert indicators.format_delta(0.25, "yoy", "个百分点") == "+0.25 个百分点"

    def test_enrich_indicator_sets_delta_and_secondary(self):
        raw = {
            "slug": "lpr_1y",
            "category": "货币",
            "unit": "%",
            "frequency": "monthly",
            "value_type": "level_rate",
            "delta_unit": "个基点",
            "latest_value": 3.0,
            "prev_value": 3.1,
            "secondary": {"label": "绝对值", "unit": "亿元", "display": "text", "latest_value": 200000},
        }
        enriched = indicators.enrich_indicator(raw)
        assert enriched["frequency_zh"] == "月度"
        assert enriched["delta_dir"] == "down"
        assert enriched["delta_arrow"] == "↓"
        assert enriched["delta_display"] == "-10 个基点"
        assert enriched["secondary_text"] == "绝对值：20.00 万亿元"

    def test_enrich_indicator_updated_date_priority_and_fallback(self):
        with_rel = indicators.enrich_indicator({
            "latest_release_date": "2026-12-21T09:00:00",
            "latest_created_at": "2026-12-22 02:30:00",
        })
        assert with_rel["updated_date"] == "2026-12-21"

        fallback_created = indicators.enrich_indicator({
            "latest_release_date": "",
            "latest_created_at": "2026-12-22 02:30:00",
        })
        assert fallback_created["updated_date"] == "2026-12-22"

        empty = indicators.enrich_indicator({})
        assert empty["updated_date"] == ""


class TestStoreAndCalendar:
    def test_store_crud_secondary_and_offline_snapshot(self, tmp_db_path):
        conn = macro_store.connect()
        try:
            gdp = indicators.get_indicator("gdp")
            assert gdp is not None
            ind_id = macro_store.ensure_indicator(conn, gdp)
            macro_store.save_data_point(conn, ind_id, "2025-Q4", 5.0, "quarterly", "2026-01-17")
            dp_id = macro_store.save_data_point(conn, ind_id, "2026-Q1", 5.2, "quarterly", "2026-04-16")
            macro_store.save_analysis(conn, ind_id, dp_id, "GDP 解读", "test-model")
            macro_store.save_secondary(conn, "gdp", {
                "label": "绝对值", "unit": "亿元", "display": "text",
                "latest_value": 334192.9, "latest_date": "2026-Q1", "history": [],
            })

            snap = macro_store.export_snapshot(conn, from_date=date(2026, 4, 20))
            gdp_item = next(x for x in snap["indicators"] if x["slug"] == "gdp")
            assert gdp_item["latest_value"] == 5.2
            assert gdp_item["delta_dir"] == "up"
            assert gdp_item["analysis_text"] == "GDP 解读"
            assert gdp_item["secondary_text"] == "绝对值：33.42 万亿元"
            assert len(snap["release_calendar"]["months"]) == 2
        finally:
            conn.close()

    def test_newly_released_on_skips_daily(self, tmp_db_path):
        conn = macro_store.connect()
        try:
            today = date.today().isoformat()
            cpi = indicators.get_indicator("cpi")
            fx = indicators.get_indicator("usd_cny")
            assert cpi and fx
            cid = macro_store.ensure_indicator(conn, cpi)
            fid = macro_store.ensure_indicator(conn, fx)
            macro_store.save_data_point(conn, cid, "2026-11", 0.5, "monthly", today)
            macro_store.save_data_point(conn, fid, today, 710.2, "daily", today)

            released = macro_store.newly_released_on(conn, today, include_daily=False)
            assert [x["slug"] for x in released] == ["cpi"]
            released_all = macro_store.newly_released_on(conn, today, include_daily=True)
            assert {x["slug"] for x in released_all} == {"cpi", "usd_cny"}
        finally:
            conn.close()

    def test_release_calendar_months_grid_and_colors(self):
        snap = {
            "indicators": [
                {"slug": "cpi", "latest_date": "2026-11", "history": []},
                {"slug": "usd_cny", "latest_date": "2026-12-20", "history": []},
            ]
        }
        cal = calendar.build_release_calendar_months(snap, from_date=date(2026, 12, 1))
        assert len(cal["months"]) == 2
        assert cal["months"][0]["title"] == "2026年 12月"
        assert len(cal["daily_indicators"]) == 1
        assert cal["daily_indicators"][0]["slug"] == "usd_cny"
        events = [
            ev
            for wk in cal["months"][0]["weeks"]
            for cell in wk
            if not cell["empty"]
            for ev in cell["indicators"]
        ]
        assert any(ev["slug"] == "cpi" and ev["category_color"] == "#3b82f6" for ev in events)


class TestSync:
    def test_sync_idempotent_and_isolates_errors(self, tmp_db_path, monkeypatch):
        calls = {"llm": 0}

        def fake_fetch(key):
            if key == "ppi":
                raise RuntimeError("upstream down")
            return fetcher.FetchResult(
                latest=fetcher.IndicatorData(key, "2026-11", 0.6, "monthly", "2026-12-10"),
                history=[
                    fetcher.IndicatorData(key, "2026-10", 0.4, "monthly", "2026-11-10"),
                    fetcher.IndicatorData(key, "2026-11", 0.6, "monthly", "2026-12-10"),
                ],
            )

        def fake_analyze(ind, latest_value, latest_date, **kw):
            calls["llm"] += 1
            return f"{ind.short_name} 解读", "mock-model"

        monkeypatch.setattr(fetcher, "fetch_indicator", fake_fetch)
        monkeypatch.setattr(fetcher, "fetch_secondary", lambda slug: None)
        monkeypatch.setattr(macro.analyzer, "analyze", fake_analyze)

        res1 = macro.sync(slugs=["cpi", "ppi"], cfg={"key": "k", "model": "m", "base": "https://x"}, quiet=True)
        assert res1["ok"] == 1
        assert res1["failed"] == 1
        assert [x["slug"] for x in res1["updated"]] == ["cpi"]
        assert res1["analyzed"] == ["cpi"]
        assert calls["llm"] == 1

        # 第二次无变化，应跳过 LLM 且 updated 为空
        res2 = macro.sync(slugs=["cpi"], cfg={"key": "k", "model": "m", "base": "https://x"}, quiet=True)
        assert res2["ok"] == 1
        assert res2["updated"] == []
        assert res2["analyzed"] == []
        assert calls["llm"] == 1


class TestFetcherCompat:
    def test_prefers_new_akshare_names_and_falls_back(self, monkeypatch):
        import pandas as pd

        fetcher.reset_cache()
        called = []

        class NewAk:
            def macro_china_industrial_value_added(self):
                called.append("new_ind")
                return pd.DataFrame([
                    {"月份": "2026年11月份", "同比增长": 4.8, "累计增长": 5.1, "发布时间": "2026-12-15"},
                ])

            def fx_central_parity_safe(self):
                called.append("new_fx")
                return pd.DataFrame([
                    {"欧元": 750.0, "日期": "2026-12-25", "美元": 672.5},
                ])

            def interest_rate_lpr_em(self):
                called.append("new_lpr")
                # 乱序列顺序，验证按列名取值不会错位
                return pd.DataFrame([
                    {"EXTRA": "x", "5年期以上LPR": 3.5, "日期": "2026-12-21", "1年期LPR": 3.0},
                ])

            def macro_china_money_supply_em(self):
                called.append("new_money")
                return pd.DataFrame([
                    {
                        "月份": "2026年11月份",
                        "货币和准货币(M2)-数量(亿元)": 3000000.0,
                        "货币和准货币(M2)-同比增长": 7.1,
                        "货币(M1)-数量(亿元)": 650000.0,
                        "货币(M1)-同比增长": 4.2,
                    }
                ])

        monkeypatch.setattr(fetcher, "_ak", lambda: NewAk())
        assert fetcher.fetch_indicator("industrial_production").latest.value == 4.8
        fx = fetcher.fetch_indicator("usd_cny").latest
        assert fx.date == "2026-12-25" and fx.value == 672.5
        lpr = fetcher.fetch_indicator("lpr_1y").latest
        assert lpr.date == "2026-12-21" and lpr.value == 3.0
        assert fetcher.fetch_indicator("m2").latest.value == 7.1
        assert fetcher.fetch_indicator("m1").latest.value == 4.2
        assert fetcher.fetch_indicator("m1_m2_scissor").latest.value == -2.9
        assert called == ["new_ind", "new_fx", "new_lpr", "new_money"]

        class LegacyAk:
            def macro_china_gyzjz(self):
                called.append("old_ind")
                return pd.DataFrame([["2026年10月份", 4.6]])

        fetcher.reset_cache()
        monkeypatch.setattr(fetcher, "_ak", lambda: LegacyAk())
        assert fetcher.fetch_indicator("industrial_production").latest.value == 4.6
        assert "old_ind" in called
