# -*- coding: utf-8 -*-
"""分级规则与 S 级上限。"""
from __future__ import annotations

from policy_radar import interpret
from policy_radar.grade import MAX_S, cap, grade, grade_with_llm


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
    def test_media_can_be_s_and_non_policy_is_b(self, monkeypatch):
        items = [
            item("wscn_live", "国务院印发《关于推动经济持续回升的若干意见》", id=1),
            item("wscn_live", "某券商首席称明年降准可期", id=2),
            item("wscn_live", "商务部发布行业标准公告", id=3),
        ]
        fake_resp = (
            '{"items": ['
            '{"id": 1, "is_official_policy": true, "impact": 5, "reason": "国务院重大政策"},'
            '{"id": 2, "is_official_policy": false, "impact": 4, "reason": "机构观点"},'
            '{"id": 3, "is_official_policy": true, "impact": 3, "reason": "一般标准"}'
            ']}'
        )
        monkeypatch.setattr(interpret, "call_llm", lambda *a, **kw: (fake_resp, {}))

        graded = dict((it["id"], g) for it, g in grade_with_llm(items, {"key": "k"}))
        assert graded == {1: "S", 2: "B", 3: "A"}

    def test_caps_s_by_impact_desc(self, monkeypatch):
        items = [item("wscn_live", f"政策{i}", id=i, published="2026-11-05") for i in range(1, 6)]
        fake_resp = (
            '{"items": ['
            '{"id": 1, "is_official_policy": true, "impact": 4},'
            '{"id": 2, "is_official_policy": true, "impact": 5},'
            '{"id": 3, "is_official_policy": true, "impact": 4},'
            '{"id": 4, "is_official_policy": true, "impact": 5},'
            '{"id": 5, "is_official_policy": true, "impact": 5}'
            ']}'
        )
        monkeypatch.setattr(interpret, "call_llm", lambda *a, **kw: (fake_resp, {}))

        graded = dict((it["id"], g) for it, g in grade_with_llm(items, {"key": "k"}))
        assert [k for k, v in graded.items() if v == "S"] == [2, 4, 5]
        assert graded[1] == "A" and graded[3] == "A"

    def test_fallback_on_llm_error(self, monkeypatch):
        items = [item("wscn_live", "某快讯", id=1)]
        monkeypatch.setattr(interpret, "call_llm",
                            lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("boom")))
        graded = grade_with_llm(items, {"key": "k"})
        assert graded[0][1] == "A"
