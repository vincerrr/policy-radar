# -*- coding: utf-8 -*-
"""A 股自选股模块单元测试：全离线，HTTP 全部使用假响应。"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import pytest

from policy_radar import stocks, store


class _Resp:
    def __init__(self, status_code: int = 200, json_data=None, text: str = ""):
        self.status_code = status_code
        self._json = json_data
        self.text = text

    def json(self):
        return self._json


class _FakeStockClient:
    def __init__(self, search_rows=None, ann_pages=None, news_jsonp: str = ""):
        self.search_rows = search_rows if search_rows is not None else []
        self.ann_pages = ann_pages if ann_pages is not None else {}
        self.news_jsonp = news_jsonp
        self.calls: list[tuple[str, str]] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def post(self, url, data=None, **kw):
        self.calls.append(("POST", url))
        if "topSearch" in url:
            return _Resp(200, json_data=self.search_rows)
        if "hisAnnouncement" in url:
            page = int((data or {}).get("pageNum") or 1)
            payload = self.ann_pages.get(page, {"announcements": [], "hasMore": False})
            return _Resp(200, json_data=payload)
        raise AssertionError(f"Unexpected POST {url}")

    def get(self, url, params=None, **kw):
        self.calls.append(("GET", url))
        if "eastmoney" in url:
            return _Resp(200, text=self.news_jsonp)
        raise AssertionError(f"Unexpected GET {url}")


class TestCodeAndExchange:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("600519", "600519"),
            (" sh600519 ", "600519"),
            ("600519.SH", "600519"),
            ("SZ000858", "000858"),
            ("300750.sz", "300750"),
            ("920047.BJ", "920047"),
        ],
    )
    def test_normalize_code(self, raw, expected):
        assert stocks.normalize_code(raw) == expected

    @pytest.mark.parametrize("bad", ["", "12345", "abcdef", "6005199", "US600519"])
    def test_normalize_code_invalid(self, bad):
        with pytest.raises(ValueError):
            stocks.normalize_code(bad)

    def test_infer_exchange(self):
        assert stocks.infer_exchange("600519") == "SH"
        assert stocks.infer_exchange("688981") == "SH"
        assert stocks.infer_exchange("000858") == "SZ"
        assert stocks.infer_exchange("300750") == "SZ"
        assert stocks.infer_exchange("920047") == "BJ"
        assert stocks.infer_exchange("430047") == "BJ"


class TestResolveStock:
    def test_prefers_active_a_share(self):
        client = _FakeStockClient(
            search_rows=[
                {"code": "600519", "category": "B股", "delisted": "false",
                 "orgId": "other", "zwjc": "其他"},
                {"code": "600519", "category": "A股", "delisted": "false",
                 "orgId": "gssh0600519", "zwjc": "贵州茅台"},
            ]
        )
        info = stocks.resolve_stock(client, "SH600519")
        assert info == {
            "code": "600519",
            "name": "贵州茅台",
            "exchange": "SH",
            "org_id": "gssh0600519",
        }

    def test_delisted_raises(self):
        client = _FakeStockClient(
            search_rows=[
                {"code": "430047", "category": "A股", "delisted": "true",
                 "orgId": "9900006121", "zwjc": "诺思兰德"}
            ]
        )
        with pytest.raises(ValueError, match="已退市或已变更代码"):
            stocks.resolve_stock(client, "430047")

    def test_not_found_raises(self):
        client = _FakeStockClient(search_rows=[])
        with pytest.raises(ValueError, match="未找到"):
            stocks.resolve_stock(client, "600000")


class TestClassifyAnnouncement:
    def test_earnings_and_excludes_meeting_notice(self):
        assert stocks.classify_announcement("贵州茅台2026年第三季度报告") == ("业绩财报", 1)
        assert stocks.classify_announcement("关于2026年年度业绩预告的公告") == ("业绩财报", 1)
        # 业绩说明会通知不是财报正文，应归为常规公告
        assert stocks.classify_announcement("关于召开2026年第三季度业绩说明会的公告") == ("常规公告", 0)

    def test_major_events(self):
        for title in (
            "关于回购公司A股股份进展的公告",
            "2026年中期利润分配方案公告",
            "控股股东增持股份计划公告",
            "关于收到中国证监会立案告知书的公告",
            "关于签署重大合同的公告",
            "关于签订刚果（金）港口、内河港口基础设施及运输服务合作备忘录的公告",
        ):
            assert stocks.classify_announcement(title) == ("重大事项", 1)

    def test_regular(self):
        assert stocks.classify_announcement("第五届董事会2026年度第八次会议决议公告") == ("常规公告", 0)
        assert stocks.classify_announcement("关于变更签字注册会计师的公告") == ("常规公告", 0)


class TestFetchersAndDedup:
    def test_fetch_announcements_pagination_and_cleaning(self):
        ts_ms = int(datetime(2026, 12, 3, 19, 30, tzinfo=timezone(timedelta(hours=8))).timestamp() * 1000)
        client = _FakeStockClient(
            ann_pages={
                1: {
                    "hasMore": True,
                    "announcements": [
                        {
                            "announcementTitle": "<em>贵州茅台</em>2026年中期利润分配方案公告",
                            "announcementTime": ts_ms,
                            "adjunctUrl": "finalpage/2026-12-03/1225692801.PDF",
                        }
                    ],
                },
                2: {
                    "hasMore": False,
                    "announcements": [
                        {
                            "announcementTitle": "第五届董事会决议公告",
                            "announcementTime": ts_ms,
                            "adjunctUrl": "finalpage/2026-12-03/1225692802.PDF",
                        }
                    ],
                },
            }
        )
        stock = {"code": "600519", "name": "贵州茅台", "exchange": "SH", "org_id": "gssh0600519"}
        items = stocks.fetch_announcements(client, stock, days=7, max_pages=3)
        assert len(items) == 2
        assert items[0]["category"] == "重大事项"
        assert items[0]["is_important"] == 1
        assert items[0]["title"] == "贵州茅台2026年中期利润分配方案公告"
        assert items[0]["url"] == "https://static.cninfo.com.cn/finalpage/2026-12-03/1225692801.PDF"
        assert items[0]["published_at"] == "2026-12-03 19:30"
        assert items[1]["category"] == "常规公告"
        assert items[1]["is_important"] == 0

    def test_fetch_stock_news_filters_irrelevant_and_old(self):
        today = date.today().isoformat()
        old = (date.today() - timedelta(days=30)).isoformat()
        payload = {
            "code": 0,
            "result": {
                "cmsArticleWebOld": [
                    {
                        "date": f"{today} 10:33:00",
                        "title": "贵州茅台股价突破1500元/股",
                        "content": "12月4日，贵州茅台(600519)盘中走强。",
                        "mediaName": "证券时报网",
                        "url": "http://finance.eastmoney.com/a/1.html",
                    },
                    {
                        "date": f"{today} 09:00:00",
                        "title": "食品饮料ETF(515170)上涨1.2%",
                        "content": "该ETF重仓股包括五粮液等标的。",
                        "mediaName": "市场快讯",
                        "url": "http://finance.eastmoney.com/a/2.html",
                    },
                    {
                        "date": f"{old} 12:00:00",
                        "title": "贵州茅台一个月前的旧新闻",
                        "content": "600519历史新闻",
                        "mediaName": "财联社",
                        "url": "http://finance.eastmoney.com/a/3.html",
                    },
                ]
            },
        }
        client = _FakeStockClient(news_jsonp="cb(" + json.dumps(payload, ensure_ascii=False) + ")")
        stock = {"code": "600519", "name": "贵州茅台", "exchange": "SH", "org_id": "gssh0600519"}
        items = stocks.fetch_stock_news(client, stock, days=7)
        assert len(items) == 1
        assert items[0]["title"] == "贵州茅台股价突破1500元/股"
        assert items[0]["source_name"] == "证券时报网"
        assert items[0]["category"] == "个股新闻"

    def test_dedup_stock_news_preserves_announcements(self, conn):
        today = date.today().isoformat()
        store.upsert_watchlist(conn, "600519", "贵州茅台", "SH", "gssh0600519")
        store.upsert_stock_items(
            conn,
            [
                {
                    "code": "600519",
                    "item_type": "news",
                    "category": "个股新闻",
                    "is_important": 0,
                    "source_id": "eastmoney_news",
                    "source_name": "证券时报网",
                    "title": "贵州茅台截至11月底累计回购股份耗资超19亿元",
                    "summary": "摘要",
                    "url": "http://x/1",
                    "published_at": f"{today} 18:00",
                }
            ],
        )

        incoming = [
            {
                "code": "600519",
                "item_type": "announcement",
                "category": "重大事项",
                "is_important": 1,
                "source_id": "cninfo",
                "source_name": "巨潮资讯",
                "title": "贵州茅台截至11月底累计回购股份耗资超19亿元",
                "url": "https://static.cninfo.com.cn/a.PDF",
                "published_at": today,
            },
            {
                "code": "600519",
                "item_type": "news",
                "category": "个股新闻",
                "is_important": 0,
                "source_id": "eastmoney_news",
                "source_name": "财联社",
                "title": "贵州茅台截至11月底累计回购股份耗资19亿元",
                "url": "http://x/2",
                "published_at": f"{today} 18:05",
            },
        ]
        kept = stocks.dedup_stock_news(conn, "600519", incoming, today)
        assert [x["item_type"] for x in kept] == ["announcement"]


class TestStoreAndCLI:
    def test_watchlist_crud_and_purge(self, conn):
        assert store.upsert_watchlist(conn, "600519", "贵州茅台", "SH", "gssh0600519", "核心")
        assert not store.upsert_watchlist(conn, "600519", "贵州茅台", "SH", "gssh0600519", "")
        wl = store.list_watchlist(conn)
        assert len(wl) == 1
        assert wl[0]["note"] == "核心"

        store.upsert_stock_items(
            conn,
            [
                {
                    "code": "600519",
                    "item_type": "announcement",
                    "category": "业绩财报",
                    "is_important": 1,
                    "source_id": "cninfo",
                    "source_name": "巨潮资讯",
                    "title": "2026年三季报",
                    "url": "https://static.cninfo.com.cn/1.PDF",
                    "published_at": date.today().isoformat(),
                }
            ],
        )
        assert store.remove_watchlist(conn, "600519", purge=False)
        assert store.list_watchlist(conn, active_only=True) == []
        assert len(store.list_watchlist(conn, active_only=False)) == 1

        assert store.remove_watchlist(conn, "600519", purge=True)
        assert store.list_watchlist(conn, active_only=False) == []
        assert conn.execute("select count(*) from stock_items").fetchone()[0] == 0

    def test_cli_add_list_sync_remove(self, tmp_db_path, tmp_path, monkeypatch, capsys):
        from policy_radar import site

        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        today = date.today().isoformat()
        ts_ms = int(datetime.now(timezone(timedelta(hours=8))).timestamp() * 1000)
        client = _FakeStockClient(
            search_rows=[
                {"code": "600519", "category": "A股", "delisted": "false",
                 "orgId": "gssh0600519", "zwjc": "贵州茅台"}
            ],
            ann_pages={
                1: {
                    "hasMore": False,
                    "announcements": [
                        {
                            "announcementTitle": "贵州茅台2026年年度业绩快报",
                            "announcementTime": ts_ms,
                            "adjunctUrl": "finalpage/2026-12-04/123.PDF",
                        }
                    ],
                }
            },
            news_jsonp="cb(" + json.dumps({
                "code": 0,
                "result": {
                    "cmsArticleWebOld": [
                        {
                            "date": f"{today} 10:00:00",
                            "title": "贵州茅台发布业绩快报",
                            "content": "贵州茅台(600519)公布快报",
                            "mediaName": "财联社",
                            "url": "http://finance.eastmoney.com/a/99.html",
                        }
                    ]
                },
            }, ensure_ascii=False) + ")",
        )
        monkeypatch.setattr(stocks, "_make_client", lambda: client)

        assert stocks.main(["add", "SH600519", "--note", "观察"]) == 0
        assert (tmp_path / "index.html").exists()

        assert stocks.main(["list"]) == 0
        out = capsys.readouterr().out
        assert "贵州茅台" in out
        assert "600519.SH" in out

        assert stocks.main(["sync", "--days", "7"]) == 0
        assert stocks.main(["remove", "600519"]) == 0


class TestWatchlistFile:
    def test_missing_file_is_noop(self, conn, tmp_path):
        assert stocks.sync_watchlist_file(conn, tmp_path / "missing.txt") == []

    def test_parse_and_sync_add_update_remove(self, conn, tmp_path):
        wl_file = tmp_path / "watchlist.txt"
        wl_file.write_text(
            "# 注释\n\n600519 白酒龙头 # 行内注释\nbad_code\n",
            encoding="utf-8",
        )
        assert stocks.parse_watchlist_file(wl_file) == [("600519", "白酒龙头")]

        client = _FakeStockClient(
            search_rows=[
                {"code": "600519", "category": "A股", "delisted": "false",
                 "orgId": "gssh0600519", "zwjc": "贵州茅台"}
            ]
        )
        added = stocks.sync_watchlist_file(conn, wl_file, client=client)
        assert added == ["600519"]
        rows = store.list_watchlist(conn)
        assert len(rows) == 1 and rows[0]["note"] == "白酒龙头"

        # 更新备注
        wl_file.write_text("600519 新备注\n", encoding="utf-8")
        assert stocks.sync_watchlist_file(conn, wl_file, client=client) == []
        assert store.get_watchlist_stock(conn, "600519")["note"] == "新备注"

        # 从文件删除后，库中自动软停用
        wl_file.write_text("# 清空\n", encoding="utf-8")
        stocks.sync_watchlist_file(conn, wl_file, client=client)
        assert store.list_watchlist(conn, active_only=True) == []
        assert store.get_watchlist_stock(conn, "600519")["active"] == 0
