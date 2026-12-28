# -*- coding: utf-8 -*-
"""采集编排：用假的 HTTP 客户端跑通 collect()，覆盖四种源状态。

不联网——httpx.Client 被替换成返回固定内容的假类。
"""
from __future__ import annotations

from datetime import date

import pytest

from policy_radar import daily, store
from policy_radar.sources import Link, Source


class FakeResponse:
    def __init__(self, url: str, content: bytes, status_code: int = 200):
        self.url = url
        self.content = content
        self.status_code = status_code


class FakeClient:
    """把任何 GET 变成固定响应；url 里带 boom 就抛异常。"""

    def __init__(self, content: bytes = b"<html><p>ok</p></html>"):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, url, **kw):
        if "boom" in url:
            raise RuntimeError("connection reset")
        return FakeResponse(url, self.content)


class FakeSource(Source):
    kind = "html"

    def __init__(self, items=None, url="http://example.gov.cn/list"):
        self.id = "fake"
        self.name = "假源"
        self.group = "部委"
        self.url = url
        self._items = items

    def parse(self, text):
        if self._items is None:
            # 用今天，否则会掉出 collect 的回看窗口
            return [Link(self.id, self.group, "关于X的意见",
                         "http://example.gov.cn/1.htm", date.today().isoformat())]
        return self._items


@pytest.fixture
def fake_env(monkeypatch):
    def _apply(source, content=b"<html><p>ok</p></html>"):
        monkeypatch.setattr(daily.httpx, "Client", lambda **kw: FakeClient(content))
        monkeypatch.setattr(daily, "SOURCES", [source])
    return _apply


class TestCollect:
    def test_ok_status_and_insert(self, conn, fake_env):
        fake_env(FakeSource())
        results = daily.collect(conn, 7)
        assert results[0]["status"] == "ok"
        assert results[0]["parsed"] == 1
        assert results[0]["new"] == 1
        assert store.total_count(conn) == 1

    def test_second_run_is_idempotent(self, conn, fake_env):
        fake_env(FakeSource())
        daily.collect(conn, 7)
        results = daily.collect(conn, 7)
        assert results[0]["new"] == 0
        assert store.total_count(conn) == 1

    def test_empty_means_structure_changed(self, conn, fake_env):
        fake_env(FakeSource(items=[]))
        results = daily.collect(conn, 7)
        assert results[0]["status"] == "empty"
        assert "0 条" in results[0]["note"]

    def test_stale_when_latest_is_old(self, conn, fake_env):
        old = [Link("fake", "部委", "很老的意见", "http://example.gov.cn/2.htm", "2020-01-01")]
        fake_env(FakeSource(items=old))
        results = daily.collect(conn, 7)
        assert results[0]["status"] == "stale"
        assert results[0]["latest"] == "2020-01-01"

    def test_network_error_is_captured_not_raised(self, conn, fake_env):
        fake_env(FakeSource(url="http://example.gov.cn/boom"))
        results = daily.collect(conn, 7)
        assert results[0]["status"] == "error"
        assert "connection reset" in results[0]["note"]

    def test_health_row_written(self, conn, fake_env):
        fake_env(FakeSource())
        daily.collect(conn, 7)
        rows = store.health_rows(conn, date.today().isoformat())
        assert len(rows) == 1
        assert rows[0]["status"] == "ok"


class TestDecode:
    def test_utf8(self):
        assert daily.decode("中文".encode("utf-8")) == "中文"

    def test_gb18030_fallback(self):
        assert daily.decode("中文".encode("gb18030")) == "中文"

    def test_never_raises(self):
        assert isinstance(daily.decode(b"\xff\xfe\x00bad"), str)


class TestOfficialLookup:
    def test_extract_query_prefers_book_title(self):
        from policy_radar.enrich import extract_query
        q = extract_query("国家发改委等印发《生态产品总值核算规范》，提出……")
        assert q == "生态产品总值核算规范"

    def test_extract_query_strips_media_prefix(self):
        from policy_radar.enrich import extract_query
        q = extract_query("记者今天了解到，国务院修改废止部分行政法规。")
        assert q == "国务院修改废止部分行政法规"

    def test_lookup_official_bodies_updates_db(self, conn, monkeypatch, tmp_path):
        from policy_radar import config, enrich
        monkeypatch.setattr(config, "RAW", tmp_path / "raw")

        link = Link("wscn_live", "媒体", "国务院印发《关于促进消费的若干意见》",
                    "https://wallstreetcn.com/livenews/1", date.today().isoformat(),
                    trust="media", _full="简短快讯。")
        store.upsert_news(conn, "华尔街见闻·直播", [link])
        row = conn.execute("select * from news_items").fetchone()

        search_json = {
            "searchVO": {
                "listVO": [{
                    "title": "国务院印发《<em>关于促进消费的若干意见</em>》",
                    "url": "https://www.gov.cn/zhengce/content/202611/content_1.htm",
                }]
            }
        }
        detail_html = (
            '<html><body><div id="UCAP-CONTENT">'
            + "<p>" + ("促进消费政策措施原文内容。" * 25) + "</p>"
            + "</div></body></html>"
        ).encode("utf-8")

        class LookupClient:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def get(self, url, **kw):
                if "search-gov/data" in url:
                    return type("R", (), {
                        "status_code": 200, "url": url,
                        "json": staticmethod(lambda: search_json),
                    })()
                return FakeResponse(url, detail_html)

        monkeypatch.setattr(enrich.httpx, "Client", lambda **kw: LookupClient())
        updated = enrich.lookup_official_bodies(conn, [row], quiet=True)
        assert row["id"] in updated
        refreshed = store.get_item(conn, row["id"])
        assert len(refreshed["body"]) >= 200


class TestDedupMedia:
    def test_skips_cross_source_duplicate_media_title(self, conn):
        today = date.today().isoformat()
        first = Link("wscn_live", "媒体", "五部门联合印发关于推进技工教育高质量特色发展的意见",
                     "https://wallstreetcn.com/livenews/1", today, trust="media", _full="全文")
        store.upsert_news(conn, "华尔街见闻·直播", [first])

        dup = Link("sina_live", "媒体", "五部门印发关于推进技工教育高质量特色发展的意见",
                   "https://finance.sina.com.cn/7x24/?id=2", today, trust="media", _full="全文")
        unique = Link("sina_live", "媒体", "央行宣布开展新一期中期借贷便利操作",
                      "https://finance.sina.com.cn/7x24/?id=3", today, trust="media", _full="全文")

        kept = daily.dedup_media(conn, [dup, unique], today)
        assert [x.url for x in kept] == [unique.url]


class TestDailyStocksIntegration:
    def test_daily_main_syncs_stocks_unless_disabled(self, tmp_path, monkeypatch):
        from policy_radar import config, site, stocks

        monkeypatch.setattr(config, "ROOT", tmp_path)
        monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
        monkeypatch.setattr(config, "MACRO_DB_PATH", tmp_path / "macro.db")
        monkeypatch.setattr(config, "RAW", tmp_path / "raw")
        monkeypatch.setattr(config, "ARCHIVE", tmp_path / "archive")
        monkeypatch.setattr(site, "OUT", tmp_path / "site" / "index.html")
        monkeypatch.setattr(daily, "collect", lambda conn, days: [])

        conn = store.connect()
        store.upsert_watchlist(conn, "600519", "贵州茅台", "SH", "gssh0600519")
        conn.close()

        called = []
        monkeypatch.setattr(stocks, "sync_stocks", lambda *a, **kw: called.append(kw) or [])

        monkeypatch.setattr("sys.argv", ["daily", "--no-llm", "--no-stocks", "--no-macro"])
        assert daily.main() == 0
        assert called == []
        assert (tmp_path / "site" / "index.html").exists()

        monkeypatch.setattr("sys.argv", ["daily", "--no-llm", "--no-macro"])
        assert daily.main() == 0
        assert len(called) == 1

    def test_daily_main_syncs_macro_and_passes_non_daily_updates_to_notify(self, tmp_path, monkeypatch):
        from policy_radar import config, macro, notify, site

        monkeypatch.setattr(config, "ROOT", tmp_path)
        monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
        monkeypatch.setattr(config, "MACRO_DB_PATH", tmp_path / "macro.db")
        monkeypatch.setattr(config, "RAW", tmp_path / "raw")
        monkeypatch.setattr(config, "ARCHIVE", tmp_path / "archive")
        monkeypatch.setattr(site, "OUT", tmp_path / "site" / "index.html")
        monkeypatch.setattr(daily, "collect", lambda conn, days: [])

        sync_calls = []
        notify_calls = []
        monkeypatch.setattr(
            macro,
            "sync",
            lambda **kw: (sync_calls.append(kw) or {
                "ok": 2,
                "failed": 0,
                "analyzed": ["cpi"],
                "updated": [
                    {"slug": "cpi", "frequency": "monthly"},
                    {"slug": "usd_cny", "frequency": "daily"},
                ],
            }),
        )
        monkeypatch.setattr(
            notify,
            "push",
            lambda brief, **kw: (notify_calls.append(kw) or {"ok": True, "provider": "pushplus"}),
        )

        monkeypatch.setattr("sys.argv", ["daily", "--no-llm", "--no-stocks", "--no-macro"])
        assert daily.main() == 0
        assert sync_calls == []

        monkeypatch.setattr("sys.argv", ["daily", "--no-llm", "--no-stocks", "--notify"])
        assert daily.main() == 0
        assert len(sync_calls) == 1
        assert len(notify_calls) == 1
        assert [x["slug"] for x in notify_calls[0]["macro_updates"]] == ["cpi"]


class TestDailyHeadlineCoverage:
    def test_generate_daily_headline_prefers_s_falls_back_to_a_and_skips_empty_day(
        self, conn, monkeypatch
    ):
        from policy_radar import interpret

        calls = []

        def fake_make_headline(cfg, items, briefs=None, max_chars=1200, tier="S", max_a_items=12):
            calls.append((tier, [x["id"] for x in items]))
            return {"headline": f"{tier}级核心判断", "why": "理由", "basis": tier}, {}

        monkeypatch.setattr(interpret, "make_headline", fake_make_headline)

        s_day = "2026-12-26"
        a_day = "2026-12-27"
        b_day = "2026-12-28"
        store.upsert_news(conn, "政府网", [
            Link("gov_zuixin", "国务院", "重磅S政策", "https://example.com/s", s_day),
            Link("wscn_live", "媒体", "重点A快讯", "https://example.com/a", a_day, trust="media"),
            Link("wscn_live", "媒体", "例行B公告", "https://example.com/b", b_day, trust="media"),
        ])
        rows = {r["url"]: r for r in conn.execute("select * from news_items").fetchall()}
        s_row = rows["https://example.com/s"]
        a_row = rows["https://example.com/a"]
        b_row = rows["https://example.com/b"]
        graded = [(s_row, "S"), (a_row, "A"), (b_row, "B")]
        briefs = {s_row["id"]: "这是S级完整解读。"}

        # S 级优先
        res_s = daily.generate_daily_headline(conn, {"key": "k"}, s_day, graded, briefs, quiet=True)
        assert res_s["basis"] == "S"
        assert res_s["headline"] == "S级核心判断"

        # 无 S 级时用当日 A 级兜底，且重复调用命中缓存
        res_a1 = daily.generate_daily_headline(conn, {"key": "k"}, a_day, graded, briefs, quiet=True)
        res_a2 = daily.generate_daily_headline(conn, {"key": "k"}, a_day, graded, briefs, quiet=True)
        assert res_a1["basis"] == "A"
        assert res_a2 == res_a1
        assert len([c for c in calls if c[0] == "A"]) == 1

        # 仅 B 级日期返回空，不复用历史
        res_b = daily.generate_daily_headline(conn, {"key": "k"}, b_day, graded, briefs, quiet=True)
        assert res_b == {}

    def test_backfill_missing_headlines_fills_only_uncovered_days(self, conn, monkeypatch):
        from policy_radar import interpret

        called_days = []

        def fake_make_headline(cfg, items, briefs=None, max_chars=1200, tier="S", max_a_items=12):
            called_days.append(items[0]["published_at"][:10])
            return {"headline": f"{items[0]['published_at'][:10]} 判断", "why": "理由", "basis": tier}, {}

        monkeypatch.setattr(interpret, "make_headline", fake_make_headline)

        d1, d2, d3 = "2026-12-25", "2026-12-26", "2026-12-27"
        store.upsert_news(conn, "媒体", [
            Link("wscn_live", "媒体", "政策1", "https://example.com/1", d1, trust="media"),
            Link("wscn_live", "媒体", "政策2", "https://example.com/2", d2, trust="media"),
            Link("wscn_live", "媒体", "政策3", "https://example.com/3", d3, trust="media"),
        ])
        rows = conn.execute("select * from news_items order by published_at").fetchall()
        graded = [(r, "A") for r in rows]
        store.save_digest(conn, d2, "exists", '{"headline": "已有判断", "basis": "A"}')

        filled = daily.backfill_missing_headlines(conn, {"key": "k"}, graded, {}, exclude_day=d3, quiet=True)
        assert filled == 1
        assert called_days == [d1]
        assert store.get_digest_for_date(conn, d1)["headline"] == f"{d1} 判断"
        assert store.get_digest_for_date(conn, d2)["headline"] == "已有判断"
        assert store.get_digest_for_date(conn, d3) is None
