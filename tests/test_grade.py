# -*- coding: utf-8 -*-
"""分级规则与 S 级上限。"""
from __future__ import annotations

from policy_radar import interpret, store
from policy_radar.grade import MAX_S, cap, grade, grade_with_llm, grade_with_llm_meta
from policy_radar.sources import Link


def item(source_id: str, title: str, published: str = "2026-10-22", **kw):
    row = {"source_id": source_id, "title": title,
           "published_at": published, "id": kw.get("id", id(title))}
    row.update(kw)
    return row


class TestGrade:
    def test_gov_opinion_is_s(self):
        assert grade(item("gov_zuixin", "中共中央 国务院关于发展新质生产力的意见")) == "S"

    def test_gov_plan_is_s(self):
        assert grade(item("gov_zuixin", "中办国办印发《文化遗产保护传承“十五五”规划》")) == "S"

    def test_gov_reply_is_a(self):
        # 批复不属于 S 级关键词
        assert grade(item("gov_zuixin", "国务院关于《国家残疾预防行动计划》的批复")) == "A"

    def test_pbc_routine_announcement_is_b(self):
        assert grade(item("pbc_omo", "中国人民银行公开市场业务公告［2026］第10号")) == "B"

    def test_pbc_policy_action_is_s(self):
        assert grade(item("pbc_omo", "中国人民银行决定下调存款准备金率")) == "S"
        assert grade(item("pbc_omo", "关于调整再贷款利率的通知")) == "S"

    def test_pbc_news_policy_is_s(self):
        assert grade(item("pbc_news", "中国人民银行决定上调金融机构外汇存款准备金率")) == "S"

    def test_pbc_news_operation_result_is_a(self):
        # 操作结果公告是对既有政策的执行，不是政策变化
        assert grade(item("pbc_news", "证券、基金、保险公司互换便利操作结果公告")) == "A"

    def test_pbc_news_meeting_is_a(self):
        assert grade(item("pbc_news", "中国人民银行行长潘功胜会见阿曼中央银行行长")) == "A"

    def test_ndrc_interview_is_b(self):
        assert grade(item("ndrc_rules",
                          "国家发展改革委有关负责同志就《对外投资管理办法》答记者问")) == "B"
    def test_ndrc_decree_is_a(self):
        assert grade(item("ndrc_rules", "《对外投资管理办法》 2026年第49号令")) == "A"

    def test_mof_is_a(self):
        assert grade(item("mof_policy", "财政部 税务总局关于调整部分税收政策的公告")) == "A"

    def test_unknown_source_defaults_b(self):
        assert grade(item("some_new_source", "随便一个标题")) == "B"

    def test_media_is_never_s(self):
        # 媒体只做发现，没有原文就不该进 S 级
        assert grade(item("wscn_live", "国务院印发《关于促进就业的意见》")) == "A"
        assert grade(item("sina_live", "国务院印发《关于促进就业的意见》")) == "A"
        assert grade(item("cls_live", "国务院印发《关于促进就业的意见》")) == "A"


class TestCap:
    def _make(self, n: int):
        return [item("gov_zuixin", f"关于第{i}项工作的意见",
                     published=f"2026-10-{10 + i:02d}") for i in range(n)]

    def test_under_limit_untouched(self):
        graded = cap(self._make(2))
        assert [g for _i, g in graded] == ["S", "S"]

    def test_over_limit_demotes_oldest(self):
        graded = cap(self._make(5))
        assert sum(1 for _i, g in graded if g == "S") == MAX_S
        assert sum(1 for _i, g in graded if g == "A") == 2

    def test_keeps_newest(self):
        items = self._make(5)
        graded = cap(items)
        # 顺序按原列表，不保证排序；只校验"留下的是哪三条"
        kept = {i["published_at"] for i, g in graded if g == "S"}
        assert kept == {"2026-10-12", "2026-10-13", "2026-10-14"}
        assert "2026-10-10" not in kept  # 最早那条被降级

    def test_empty(self):
        assert cap([]) == []


class TestGradeWithLLM:
    def test_maps_s_a_b_d_grades(self, monkeypatch):
        items = [
            item("wscn_live", "央行宣布降准0.5个百分点", id=1),
            item("wscn_live", "工信部印发算力基础设施专项政策", id=2),
            item("wscn_live", "发改委就新能源试点答记者问", id=3),
            item("wscn_live", "市场监管总局公布燃气安全典型案例", id=4),
            item("wscn_live", "某券商首席称明年降准可期", id=5),
        ]
        fake_resp = (
            '{"items": ['
            '{"id": 1, "is_relevant_policy": true, "impact": 5, "topic": "宏观货币", "reason": "全面降准"},'
            '{"id": 2, "is_relevant_policy": true, "impact": 4, "topic": "AI/算力/半导体", "reason": "专项政策"},'
            '{"id": 3, "is_relevant_policy": true, "impact": 3, "topic": "新能源/电力", "reason": "答记者问"},'
            '{"id": 4, "is_relevant_policy": true, "impact": 2, "topic": "其他", "reason": "执法案例"},'
            '{"id": 5, "is_relevant_policy": false, "impact": 4, "topic": "宏观货币", "reason": "机构观点"}'
            ']}'
        )
        monkeypatch.setattr(interpret, "call_llm", lambda *a, **kw: (fake_resp, {}))

        graded = dict((it["id"], g) for it, g in grade_with_llm(items, {"key": "k"}))
        assert graded == {1: "S", 2: "A", 3: "B", 4: "D", 5: "D"}

    def test_allows_zero_s_when_max_impact_is_4(self, monkeypatch):
        items = [
            item("wscn_live", "部委发布消费以旧换新配套方案", id=1),
            item("wscn_live", "医保局调整部分药品支付标准", id=2),
        ]
        fake_resp = (
            '{"items": ['
            '{"id": 1, "is_relevant_policy": true, "impact": 4},'
            '{"id": 2, "is_relevant_policy": true, "impact": 3}'
            ']}'
        )
        monkeypatch.setattr(interpret, "call_llm", lambda *a, **kw: (fake_resp, {}))

        graded = dict((it["id"], g) for it, g in grade_with_llm(items, {"key": "k"}))
        assert graded == {1: "A", 2: "B"}
        assert "S" not in graded.values()

    def test_only_ungraded_skips_dropped_d_items(self, monkeypatch):
        items = [
            item("wscn_live", "已丢弃噪音", id=1, grade="D"),
            item("wscn_live", "待评新政策", id=2, grade=None),
        ]
        seen_prompts = []

        def fake_call(cfg, sys_prompt, user_prompt, **kw):
            seen_prompts.append(user_prompt)
            return '{"items": [{"id": 2, "is_relevant_policy": true, "impact": 4}]}', {}

        monkeypatch.setattr(interpret, "call_llm", fake_call)
        graded = dict((it["id"], g) for it, g in grade_with_llm(items, {"key": "k"}, only_ungraded=True))
        assert graded == {1: "D", 2: "A"}
        assert len(seen_prompts) == 1
        assert "id=1" not in seen_prompts[0]
        assert "id=2" in seen_prompts[0]

    def test_batches_over_30_items(self, monkeypatch):
        import json as _json
        items = [item("wscn_live", f"政策{i}", id=i) for i in range(1, 36)]
        calls = []

        def fake_call(cfg, sys_prompt, user_prompt, **kw):
            calls.append(user_prompt)
            import re as _re
            ids = [int(x) for x in _re.findall(r"- id=(\d+)", user_prompt)]
            return _json.dumps({
                "items": [{"id": x, "is_relevant_policy": True, "impact": 4} for x in ids]
            }), {}

        monkeypatch.setattr(interpret, "call_llm", fake_call)
        graded = grade_with_llm(items, {"key": "k"})
        assert len(calls) == 2
        assert len(graded) == 35
        assert all(g == "A" for _it, g in graded)

    def test_caps_s_by_impact_desc(self, monkeypatch):
        items = [item("wscn_live", f"政策{i}", id=i, published="2026-11-05") for i in range(1, 6)]
        fake_resp = (
            '{"items": ['
            '{"id": 1, "is_relevant_policy": true, "impact": 4},'
            '{"id": 2, "is_relevant_policy": true, "impact": 5},'
            '{"id": 3, "is_relevant_policy": true, "impact": 4},'
            '{"id": 4, "is_relevant_policy": true, "impact": 5},'
            '{"id": 5, "is_relevant_policy": true, "impact": 5},'
            '{"id": 6, "is_relevant_policy": true, "impact": 5}'
            ']}'
        )
        items.append(item("wscn_live", "政策6", id=6, published="2026-11-06"))
        monkeypatch.setattr(interpret, "call_llm", lambda *a, **kw: (fake_resp, {}))

        graded = dict((it["id"], g) for it, g in grade_with_llm(items, {"key": "k"}))
        assert sum(1 for v in graded.values() if v == "S") == MAX_S
        assert graded[6] == "S"
        assert graded[1] == "A" and graded[3] == "A"

    def test_fallback_on_llm_error(self, monkeypatch):
        items = [item("wscn_live", "某快讯", id=1)]
        monkeypatch.setattr(interpret, "call_llm",
                            lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("boom")))
        graded = grade_with_llm(items, {"key": "k"})
        assert graded[0][1] == "A"

    def test_grade_with_llm_meta_passes_hints_and_persists_topic_reason(self, conn, monkeypatch):
        link = Link(
            "sina_live", "媒体", "央行下调LPR利率", "https://example.com/lpr",
            "2026-12-22", trust="media", source_tags="央行,焦点", importance=2,
            _full="中国人民银行宣布下调LPR利率10个基点。",
        )
        store.upsert_news(conn, "新浪财经·7x24", [link])
        row = conn.execute("select * from news_items").fetchone()
        seen_prompts = []

        def fake_call(cfg, sys_prompt, user_prompt, **kw):
            seen_prompts.append(user_prompt)
            return (
                '{"items": [{"id": %d, "is_relevant_policy": true, "impact": 5,'
                ' "topic": "宏观货币", "reason": "LPR下调10bp，直接降低实体融资成本"}]}' % row["id"],
                {},
            )

        monkeypatch.setattr(interpret, "call_llm", fake_call)
        res = grade_with_llm_meta([row], {"key": "k"})
        assert "标签：央行,焦点" in seen_prompts[0]
        assert "媒体重要度：2" in seen_prompts[0]
        it, g, meta = res[0]
        assert g == "S"
        assert meta == {"topic": "宏观货币", "reason": "LPR下调10bp，直接降低实体融资成本"}
        store.set_grade(conn, it["id"], g, topic=meta["topic"], reason=meta["reason"])
        saved = store.get_item(conn, it["id"])
        assert saved["topic"] == "宏观货币"
        assert saved["grade_reason"] == "LPR下调10bp，直接降低实体融资成本"

    def test_regrade_clears_stale_s_digest_when_demoted_to_a_and_keeps_a_digest(self, conn, monkeypatch):
        import json as _json
        from datetime import date, timedelta
        from policy_radar.grade import regrade_db

        d_demoted = (date.today() - timedelta(days=1)).isoformat()
        d_keep_a = (date.today() - timedelta(days=2)).isoformat()
        d_empty = (date.today() - timedelta(days=3)).isoformat()

        l1 = Link("wscn_live", "媒体", "政策一", "https://example.com/1", d_demoted, trust="media")
        l2 = Link("wscn_live", "媒体", "政策二", "https://example.com/2", d_keep_a, trust="media")
        l3 = Link("wscn_live", "媒体", "噪音三", "https://example.com/3", d_empty, trust="media")
        store.upsert_news(conn, "华尔街见闻·直播", [l1, l2, l3])
        r1 = conn.execute("select id from news_items where url=?", (l1.url,)).fetchone()["id"]
        r2 = conn.execute("select id from news_items where url=?", (l2.url,)).fetchone()["id"]
        r3 = conn.execute("select id from news_items where url=?", (l3.url,)).fetchone()["id"]

        # d_demoted 有旧 S 级判断（无 basis 或 basis="S"）和一条有效 A 级判断
        store.save_digest(conn, d_demoted, "old-s", _json.dumps({"headline": "旧S判断"}))
        store.save_digest(conn, d_demoted, "valid-a", _json.dumps({"headline": "新A判断", "basis": "A"}))
        store.save_digest(conn, d_keep_a, "only-a", _json.dumps({"headline": "保留A判断", "basis": "A"}))
        store.save_digest(conn, d_empty, "stale-empty", _json.dumps({"headline": "应清理"}))

        def fake_call(cfg, sys_prompt, user_prompt, **kw):
            items_out = []
            if f"id={r1}" in user_prompt:
                items_out.append({"id": r1, "is_relevant_policy": True, "impact": 4})
            if f"id={r2}" in user_prompt:
                items_out.append({"id": r2, "is_relevant_policy": True, "impact": 4})
            if f"id={r3}" in user_prompt:
                items_out.append({"id": r3, "is_relevant_policy": False, "impact": 1})
            return _json.dumps({"items": items_out}), {}

        monkeypatch.setattr(interpret, "call_llm", fake_call)
        res = regrade_db(conn, days=7, cfg={"key": "k"})
        assert res["cleared_digests"] == 2
        assert store.get_digest(conn, d_demoted, "old-s") is None
        assert store.get_digest(conn, d_demoted, "valid-a") is not None
        assert store.get_digest(conn, d_keep_a, "only-a") is not None
        assert store.get_digest_for_date(conn, d_empty) is None
