# -*- coding: utf-8 -*-
"""存储层：幂等、迁移、查询、缓存。全部跑在临时库上。"""
from __future__ import annotations

import sqlite3

from policy_radar import config, store
from policy_radar.sources import Link


def link(url="https://example.gov.cn/1.htm", title="关于X的意见",
         published="2026-10-21", doc_no=None):
    return Link("gov_zuixin", "国务院", title, url, published, doc_no)


class TestNewsUpsert:
    def test_insert_then_dedupe(self, conn):
        assert store.upsert_news(conn, "政府网", [link()]) == 1
        assert store.upsert_news(conn, "政府网", [link()]) == 0
        assert store.total_count(conn) == 1

    def test_same_url_different_source_counts_twice(self, conn):
        a = link()
        b = Link("mof_policy", "部委", "关于X的意见", a.url, "2026-10-21")
        store.upsert_news(conn, "政府网", [a])
        store.upsert_news(conn, "财政部", [b])
        assert store.total_count(conn) == 2

    def test_doc_no_persisted(self, conn):
        store.upsert_news(conn, "发改委", [link(doc_no="2026年第49号令")])
        row = conn.execute("select doc_no from news_items").fetchone()
        assert row["doc_no"] == "2026年第49号令"

    def test_media_body_stored_at_insert(self, conn):
        # 媒体快讯自带正文，不该再让 enrich 去抓详情页
        media = Link("wscn_live", "媒体", "国务院印发某意见",
                     "https://wallstreetcn.com/livenews/1", "2026-11-04",
                     trust="media", _full="国务院印发某意见，提出多项举措。")
        store.upsert_news(conn, "见闻", [media])
        row = conn.execute("select trust, body from news_items").fetchone()
        assert row["trust"] == "media"
        assert row["body"].startswith("国务院印发")
        assert store.items_without_body(conn) == []


class TestRawStore:
    def test_file_written_and_registered(self, conn):
        path = store.save_raw(conn, "src", "https://x/1", 200, b"hello", "html")
        assert "raw" in path.replace("\\", "/")
        n = conn.execute("select count(*) from raw_documents").fetchone()[0]
        assert n == 1

    def test_same_content_deduped(self, conn):
        store.save_raw(conn, "src", "https://x/1", 200, b"hello", "html")
        store.save_raw(conn, "src", "https://x/2", 200, b"hello", "html")
        n = conn.execute("select count(*) from raw_documents").fetchone()[0]
        assert n == 1, "同内容同源只登记一次"


class TestQueries:
    def test_items_between_window(self, conn):
        store.upsert_news(conn, "政府网", [
            link(url="https://x/1", published="2026-10-01"),
            link(url="https://x/2", published="2026-10-20"),
            link(url="https://x/3", published="2026-10-25"),
        ])
        rows = store.items_between(conn, "2026-10-10", "2026-10-22")
        assert [r["url"] for r in rows] == ["https://x/2"]

    def test_undated_items_always_included(self, conn):
        store.upsert_news(conn, "政府网", [link(url="https://x/9", published=None)])
        rows = store.items_between(conn, "2026-10-01", "2026-10-02")
        assert len(rows) == 1

    def test_items_without_body(self, conn):
        store.upsert_news(conn, "政府网", [link(url="https://x/1")])
        assert len(store.items_without_body(conn)) == 1
        item = store.items_without_body(conn)[0]
        store.set_body(conn, item["id"], "正文" * 100)
        assert store.items_without_body(conn) == []

    def test_set_grade(self, conn):
        store.upsert_news(conn, "政府网", [link()])
        item = store.items_between(conn, "2026-01-01", "2026-12-31")[0]
        store.set_grade(conn, item["id"], "S")
        assert store.get_item(conn, item["id"])["grade"] == "S"


class TestAnalysisCache:
    def _prepare(self, conn):
        store.upsert_news(conn, "政府网", [link()])
        return store.items_between(conn, "2026-01-01", "2026-12-31")[0]

    def test_briefs_for_reads_text(self, conn):
        item = self._prepare(conn)
        store.save_analysis(conn, item["id"], "m", "policy-v1-brief",
                            '{"text": "四段话"}', "", {"total_tokens": 1},
                            {"total": 1, "cited": 1})
        assert store.briefs_for(conn, "policy-v1-brief")[item["id"]] == "四段话"

    def test_briefs_for_empty_when_missing(self, conn):
        self._prepare(conn)
        assert store.briefs_for(conn, "policy-v1-brief") == {}

    def test_structured_output_not_mistaken_for_brief(self, conn):
        item = self._prepare(conn)
        store.save_analysis(conn, item["id"], "m", "policy-v1",
                            '{"what_changed": "x"}', "medium", {}, {"total": 0, "cited": 0})
        # 结构化输出没有 text 字段，不该被当成 brief 正文
        assert store.briefs_for(conn, "policy-v1").get(item["id"]) == ""

    def test_pick_for_analysis_skips_analysed(self, conn):
        item = self._prepare(conn)
        store.set_body(conn, item["id"], "正文" * 200)
        assert store.pick_for_analysis(conn, "policy-v1-brief")["id"] == item["id"]
        store.save_analysis(conn, item["id"], "m", "policy-v1-brief",
                            '{"text": "x"}', "", {}, {})
        assert store.pick_for_analysis(conn, "policy-v1-brief") is None


class TestDigest:
    def test_roundtrip(self, conn):
        store.save_digest(conn, "2026-10-23", "abc", '{"headline": "判断"}')
        assert store.get_digest(conn, "2026-10-23", "abc") == '{"headline": "判断"}'
        assert store.get_digest(conn, "2026-10-23", "zzz") is None

    def test_latest_by_date(self, conn):
        store.save_digest(conn, "2026-10-22", "a", '{"headline": "旧"}')
        store.save_digest(conn, "2026-10-23", "b", '{"headline": "新"}')
        assert store.get_latest_digest(conn)["headline"] == "新"

    def test_broken_json_returns_none(self, conn):
        store.save_digest(conn, "2026-10-23", "a", "不是 JSON")
        assert store.get_digest_for_date(conn, "2026-10-23") is None

    def test_get_latest_digest_entry_returns_date_and_payload(self, conn):
        assert store.get_latest_digest_entry(conn) == (None, None)
        store.save_digest(conn, "2026-12-27", "a", '{"headline": "旧判断", "basis": "A"}')
        store.save_digest(conn, "2026-12-28", "b", '{"headline": "新判断", "basis": "A"}')
        d, payload = store.get_latest_digest_entry(conn)
        assert d == "2026-12-28"
        assert payload == {"headline": "新判断", "basis": "A"}


class TestMigration:
    def test_legacy_table_gets_new_columns(self, tmp_db_path):
        # 模拟旧版本建的表：没有 body / attachments / grade
        raw = sqlite3.connect(tmp_db_path)
        raw.executescript(
            "create table news_items ("
            " id integer primary key, source_id text, source_name text, group_name text,"
            " url text, title text, published_at text, doc_no text, first_seen text);"
        )
        raw.commit()
        raw.close()

        conn = store.connect()
        cols = {r[1] for r in conn.execute("pragma table_info(news_items)")}
        conn.close()
        assert {"body", "body_fetched_at", "attachments", "grade"} <= cols
