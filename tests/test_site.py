# -*- coding: utf-8 -*-
"""静态网页生成：内联数据完整、可解析、转义正确。"""
from __future__ import annotations

from datetime import date, timedelta
import json
import re

from policy_radar import site, store
from policy_radar.sources import Link


def _days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()


def extract_data(html: str) -> dict:
    m = re.search(r'<script id="data" type="application/json">(.*?)</script>', html, re.S)
    assert m, "页面里没有内联数据块"
    return json.loads(m.group(1).replace("<\\/", "</"))


def seed(conn, title="关于X的意见", grade="S", brief="四段话", day: str | None = None):
    day = day or _days_ago(1)
    link = Link("gov_zuixin", "国务院", title, f"https://x/{abs(hash(title)) % 9999}.htm", day)
    store.upsert_news(conn, "政府网", [link])
    item = conn.execute("select * from news_items where url = ?", (link.url,)).fetchone()
    store.set_grade(conn, item["id"], grade)
    if brief:
        store.save_analysis(conn, item["id"], "m", "policy-v1-brief",
                            json.dumps({"text": brief}, ensure_ascii=False),
                            "", {}, {"total": 1, "cited": 1})
    return item


class TestBuild:
    def test_generates_parseable_data(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        seed(conn)
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")

        path = site.build(days=30)
        data = extract_data(path.read_text(encoding="utf-8"))

        assert data["days"]
        assert data["days"][0]["items"][0]["grade"] == "S"
        assert data["days"][0]["items"][0]["brief"] == "四段话"

    def test_brief_only_attached_to_s(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        seed(conn, title="某办法", grade="A", brief="不应出现")
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        data = extract_data(site.build(days=30).read_text(encoding="utf-8"))
        assert data["days"][0]["items"][0]["brief"] == ""

    def test_headline_included(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        day = _days_ago(1)
        seed(conn, day=day)
        store.save_digest(conn, day, "fp", json.dumps(
            {"headline": "一句话判断", "why": "补充"}, ensure_ascii=False))
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        data = extract_data(site.build(days=30).read_text(encoding="utf-8"))
        assert data["headline"]["headline"] == "一句话判断"

    def test_script_tag_in_title_escaped(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        seed(conn, title='危险</script><script>alert(1)</script>')
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        html = site.build(days=30).read_text(encoding="utf-8")
        # 数据块内部不能出现裸的 </script>
        block = html.split('id="data"')[1].split("</script>")[0]
        assert "</script>" not in block
        assert json.loads(block.split(">", 1)[1].replace("<\\/", "</"))["days"]

    def test_sorted_by_date_desc(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        old_day, new_day = _days_ago(20), _days_ago(5)
        seed(conn, title="旧", day=old_day)
        seed(conn, title="新", day=new_day)
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        data = extract_data(site.build(days=90).read_text(encoding="utf-8"))
        assert [d["date"] for d in data["days"]] == [new_day, old_day]

    def test_empty_db(self, tmp_db_path, tmp_path, monkeypatch):
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        data = extract_data(site.build(days=30).read_text(encoding="utf-8"))
        assert data["days"] == []
        assert data["total"] == 0
        assert data["stocks"] == {"watchlist": [], "items": []}

    def test_includes_watchlist_and_stock_items_and_escapes(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        store.upsert_watchlist(conn, "600519", "贵州茅台", "SH", "gssh0600519", "持仓")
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
                    "title": '2026年三季报</script><script>alert(1)</script>',
                    "summary": "",
                    "url": "https://static.cninfo.com.cn/q3.PDF",
                    "published_at": _days_ago(1),
                },
                {
                    "code": "600519",
                    "item_type": "news",
                    "category": "个股新闻",
                    "is_important": 0,
                    "source_id": "eastmoney_news",
                    "source_name": "财联社",
                    "title": "贵州茅台新闻快讯",
                    "summary": "摘要</script>",
                    "url": "http://finance.eastmoney.com/a/1.html",
                    "published_at": _days_ago(1) + " 10:00",
                },
            ],
        )
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        html = site.build(days=30).read_text(encoding="utf-8")
        block = html.split('id="data"')[1].split("</script>")[0]
        assert "</script>" not in block
        data = extract_data(html)
        assert len(data["stocks"]["watchlist"]) == 1
        assert data["stocks"]["watchlist"][0]["code"] == "600519"
        assert len(data["stocks"]["items"]) == 2
        assert data["stocks"]["items"][0]["is_important"] is True or data["stocks"]["items"][1]["is_important"] is True

    def test_digests_by_date_and_calendar_markup(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        d1, d2 = _days_ago(2), _days_ago(1)
        seed(conn, title="旧政策", day=d1)
        seed(conn, title="新政策", day=d2)
        store.save_digest(conn, d1, "fp1", json.dumps(
            {"headline": "昨天前判断", "why": "理由1"}, ensure_ascii=False))
        store.save_digest(conn, d2, "fp2", json.dumps(
            {"headline": "昨天判断", "why": "理由2"}, ensure_ascii=False))
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")

        html = site.build(days=30).read_text(encoding="utf-8")
        data = extract_data(html)
        assert data["headline"]["headline"] == "昨天判断"
        assert data["digests"][d1]["headline"] == "昨天前判断"
        assert data["digests"][d2]["headline"] == "昨天判断"
        for marker in ('id="calSidebar"', 'id="calDrawer"', 'id="calToggleBtn"'):
            assert marker in html

    def test_macro_snapshot_and_missing_db_fallback(self, tmp_db_path, tmp_path, monkeypatch):
        from policy_radar.macro import indicators
        from policy_radar.macro import store as macro_store

        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        # 无 macro.db 时安全降级为空结构
        html_empty = site.build(days=30).read_text(encoding="utf-8")
        data_empty = extract_data(html_empty)
        assert data_empty["macro"]["indicators"] == []

        # 有 macro.db 时正确导出并转义 </script>
        mconn = macro_store.connect()
        cpi = indicators.get_indicator("cpi")
        assert cpi is not None
        cid = macro_store.ensure_indicator(mconn, cpi)
        dp_id = macro_store.save_data_point(mconn, cid, "2026-11", 0.5, "monthly", _days_ago(1))
        macro_store.save_analysis(mconn, cid, dp_id, 'CPI 解读</script><script>alert(1)</script>', "m")
        mconn.close()

        html = site.build(days=30).read_text(encoding="utf-8")
        block = html.split('id="data"')[1].split("</script>")[0]
        assert "</script>" not in block
        data = extract_data(html)
        cpi_item = next(x for x in data["macro"]["indicators"] if x["slug"] == "cpi")
        assert cpi_item["latest_value"] == 0.5
        assert cpi_item["updated_date"] == _days_ago(1)
        assert "macro-card" in html
        assert "buildMacroChartSvg" in html
        assert "更新日期：" in html
        assert "macro-fresh-pill" in html

    def test_d_grade_items_excluded_from_site(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        d1 = _days_ago(1)
        seed(conn, title="保留的政策A", grade="A", day=d1)
        seed(conn, title="被丢弃的噪音D", grade="D", day=d1)
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")

        html = site.build(days=30).read_text(encoding="utf-8")
        data = extract_data(html)
        assert data["total"] == 1
        titles = [it["title"] for day in data["days"] for it in day["items"]]
        assert titles == ["保留的政策A"]
        assert "被丢弃的噪音D" not in html

    def test_exports_topic_reason_and_source_tags(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        d1 = _days_ago(1)
        seed(conn, title="工信部算力政策", grade="A", day=d1)
        row = conn.execute("select id from news_items").fetchone()
        conn.execute(
            "update news_items set topic=?, grade_reason=?, source_tags=?, importance=? where id=?",
            ("AI/算力/半导体", "明确智算中心建设目标，利好算力产业链", "宏观,焦点", 2, row["id"]),
        )
        conn.commit()
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")

        html = site.build(days=30).read_text(encoding="utf-8")
        data = extract_data(html)
        it = data["days"][0]["items"][0]
        assert it["topic"] == "AI/算力/半导体"
        assert it["reason"] == "明确智算中心建设目标，利好算力产业链"
        assert it["source_tags"] == "宏观,焦点"
        assert it["importance"] == 2
        assert "topic-pill" in html
        assert "grade-reason" in html
        assert "摘要：" in html

    def test_mobile_responsive_markers(self, tmp_db_path, tmp_path, monkeypatch):
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        html = site.build(days=30).read_text(encoding="utf-8")
        for marker in (
            ".macro-mobile-nav",
            "touchstart",
            "overflow-x:clip",
            "grid-template-columns:repeat(3,minmax(0,1fr))",
        ):
            assert marker in html

    def test_expand_full_text_uses_clean_toggle(self, tmp_db_path, tmp_path, monkeypatch):
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        html = site.build(days=30).read_text(encoding="utf-8")
        for marker in ("body-collapsible", "body-preview", "body-full", "body-toggle", "收起全文"):
            assert marker in html
        assert '<details class="more">' not in html

    def test_headline_exports_date_and_a_basis_marker(self, tmp_db_path, tmp_path, monkeypatch):
        conn = store.connect()
        day = _days_ago(1)
        seed(conn, title="A级精选政策", grade="A", day=day)
        store.save_digest(
            conn,
            day,
            "fp-a",
            json.dumps({"headline": "基于A级的核心判断", "why": "关注落地。", "basis": "A"}, ensure_ascii=False),
        )
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        html = site.build(days=30).read_text(encoding="utf-8")
        data = extract_data(html)
        assert data["headline_date"] == day
        assert data["headline"]["basis"] == "A"
        assert "headline-basis" in html
        assert "A 级精选" in html
