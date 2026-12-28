# -*- coding: utf-8 -*-
"""解读层：JSON 解析、引用校验、prompt 构造、渲染。不调网络。"""
from __future__ import annotations

import pytest

from policy_radar.interpret import (
    MAX_BODY_CHARS,
    _squash,
    build_brief_prompt,
    build_prompt,
    parse_json,
    render_brief,
    render_md,
    verify_claims,
    verify_numbers,
    verify_quotes,
)

BODY = ("中共中央办公厅 国务院办公厅关于推动科技创新和产业创新深度融合的意见\n\n"
        "坚持强化企业创新主体地位，完善激励创新的市场机制，推动创新资源向企业集聚。\n\n"
        "在量子科技、生物制造、氢能和核聚变能、脑机接口、具身智能、第六代移动通信等前沿领域，"
        "探索多元技术路线、典型应用场景、可行商业模式，加快推进前沿技术产业化商业化。")


class TestParseJson:
    def test_plain(self):
        assert parse_json('{"a": 1}') == {"a": 1}

    def test_fenced(self):
        assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}

    def test_with_prose_around(self):
        assert parse_json('好的，结果如下：\n{"a": 1}\n以上。') == {"a": 1}

    def test_nested(self):
        data = parse_json('{"claims": [{"text": "x", "quote": "y"}]}')
        assert data["claims"][0]["quote"] == "y"

    def test_garbage_raises(self):
        with pytest.raises(ValueError):
            parse_json("完全不是 JSON")


class TestSquash:
    def test_removes_all_whitespace(self):
        assert _squash("a b\n\tc　d") == "abcd"


class TestVerifyClaims:
    def test_exact_quote_passes(self):
        data = {"claims": [{"text": "t", "quote": "推动创新资源向企业集聚"}]}
        stats = verify_claims(data, BODY)
        assert stats == {"total": 1, "cited": 1, "invalid": 0, "ratio": 1.0}
        assert data["claims"][0]["verified"] is True

    def test_whitespace_difference_still_passes(self):
        data = {"claims": [{"text": "t", "quote": "推动 创新资源 向企业集聚"}]}
        assert verify_claims(data, BODY)["cited"] == 1

    def test_fabricated_quote_fails(self):
        data = {"claims": [{"text": "t", "quote": "这句原文里根本没有"}]}
        stats = verify_claims(data, BODY)
        assert stats["cited"] == 0
        assert stats["invalid"] == 1
        assert data["claims"][0]["verified"] is False

    def test_mixed_ratio(self):
        data = {"claims": [
            {"text": "a", "quote": "推动创新资源向企业集聚"},
            {"text": "b", "quote": "编造的一句话"},
        ]}
        stats = verify_claims(data, BODY)
        assert stats["total"] == 2
        assert stats["ratio"] == 0.5

    def test_empty_claims(self):
        stats = verify_claims({"claims": []}, BODY)
        assert stats["total"] == 0
        assert stats["ratio"] == 0.0


class TestVerifyQuotes:
    def test_counts_and_verifies(self):
        text = "文件提出“推动创新资源向企业集聚”，并强调「量子科技」。另有一句“原文没有这句”。"
        stats = verify_quotes(text, BODY)
        assert stats["total"] == 3
        assert stats["cited"] == 2

    def test_no_quotes_scores_perfect(self):
        assert verify_quotes("没有任何引号的段落。", BODY)["ratio"] == 1.0


class TestPrompts:
    def _item(self, **kw):
        base = {"title": "关于X的意见", "doc_no": None,
                "published_at": "2026-10-21", "body": BODY}
        base.update(kw)
        return base

    def test_structured_prompt_contains_title_and_body(self):
        _s, user = build_prompt(self._item())
        assert "关于X的意见" in user
        assert "推动创新资源向企业集聚" in user

    def test_prompt_truncates_long_body(self):
        # 用模板里不会出现的字符，避免把提示词本身的字也算进去
        _s, user = build_prompt(self._item(body="◆" * (MAX_BODY_CHARS + 3000)))
        assert user.count("◆") <= MAX_BODY_CHARS

    def test_brief_prompt_is_shorter_format(self):
        system, user = build_brief_prompt(self._item())
        assert "350-450" in system
        assert "关于X的意见" in user


class TestVerifyNumbers:
    BODY = "利率由4%上调至6%，幅度2个百分点，支持对象为21家银行，额度超2000亿元。"

    def test_all_numbers_present(self):
        stats = verify_numbers("由4%上调至6%，涉及21家银行。", self.BODY)
        assert stats["total"] == 3
        assert stats["found"] == 3
        assert stats["missing"] == []

    def test_missing_number_reported(self):
        stats = verify_numbers("额度上限为5000亿元。", self.BODY)
        assert "5000" in stats["missing"]
        assert stats["ratio"] < 1.0

    def test_no_numbers(self):
        stats = verify_numbers("文件没有给出具体数字。", self.BODY)
        assert stats["total"] == 0
        assert stats["ratio"] == 1.0

    def test_derived_number_flagged_not_raised(self):
        # 2 个百分点是 6-4 推出来的，原文有"2"，所以能命中；
        # 但纯派生值会进 missing，只作参考不拦截
        stats = verify_numbers("由4%上调至6%，即提高2个百分点。", self.BODY)
        assert stats["ratio"] == 1.0


class TestRender:
    def _item(self):
        return {"id": 1, "title": "关于X的意见", "url": "https://example.gov.cn/1.htm",
                "published_at": "2026-10-21", "body": BODY, "doc_no": None}

    def _data(self):
        return {
            "what_changed": "改变了 X",
            "policy_type": "产业政策",
            "issuer": "中共中央办公厅",
            "claims": [
                {"type": "fact", "text": "事实一", "quote": "推动创新资源向企业集聚",
                 "verified": True},
                {"type": "inference", "text": "推断一", "quote": "编造的", "verified": False},
            ],
            "mechanism": [{"step": 1, "from": "A", "to": "B"}],
            "affected": [{"target": "企业", "direction": "利好", "horizon": "中期",
                          "confidence": 0.7, "basis": "原文第2段"}],
            "different_from_last_time": "未提供历史对照",
            "uncertainties": ["口径未定"],
            "watch_next": ["看配套细则"],
            "confidence": "medium",
        }

    def test_render_md_sections(self):
        stats = {"total": 2, "cited": 1, "invalid": 1, "ratio": 0.5}
        md = render_md(self._item(), self._data(), stats, {"total_tokens": 100})
        for section in ("## 判断", "## 传导链", "## 影响", "## 与同类政策的不同",
                        "## 存疑", "## 接下来盯什么"):
            assert section in md
        assert "✓" in md and "✗ 引用未通过" in md
        assert "1/2" in md

    def test_render_brief(self):
        stats = {"total": 2, "cited": 2, "invalid": 0, "ratio": 1.0}
        md = render_brief(self._item(), "这是四段话的正文。", stats, {"total_tokens": 50})
        assert "关于X的意见" in md
        assert "这是四段话的正文。" in md
        assert "2/2" in md


class TestLoadLlmConfig:
    def test_reads_from_env_vars_without_dotenv(self, tmp_path, monkeypatch):
        from policy_radar import config, interpret

        monkeypatch.setattr(config, "ROOT", tmp_path)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("GLM_API_KEY", "sk-test-env")
        monkeypatch.setenv("GLM_MODEL", "k3")
        monkeypatch.setenv("GLM_API_BASE", "https://api.kimi.com/coding/v1")

        cfg = interpret.load_llm_config()
        assert cfg == {
            "key": "sk-test-env",
            "model": "k3",
            "base": "https://api.kimi.com/coding/v1",
        }


class TestMakeHeadline:
    def test_select_headline_a_items_ranks_and_caps(self):
        from policy_radar.interpret import select_headline_a_items

        items = [
            {"id": 1, "title": "普通媒体", "importance": 0, "trust": "media", "grade_reason": "", "published_at": "2026-12-28"},
            {"id": 2, "title": "有摘要媒体", "importance": 0, "trust": "media", "grade_reason": "利好算力", "published_at": "2026-12-28"},
            {"id": 3, "title": "官方政策", "importance": 0, "trust": "official", "grade_reason": "", "published_at": "2026-12-28"},
            {"id": 4, "title": "高重要度快讯", "importance": 2, "trust": "media", "grade_reason": "", "published_at": "2026-12-28"},
        ]
        selected = select_headline_a_items(items, limit=3)
        assert [x["id"] for x in selected] == [4, 3, 2]

    def test_make_headline_tier_a_uses_a_prompt_and_sets_basis(self, monkeypatch):
        from policy_radar import interpret

        seen = {}

        def fake_call(cfg, system, user, max_tokens=500):
            seen["system"] = system
            seen["user"] = user
            return '{"headline": "央行表态延续适度宽松取向", "why": "重点关注后续降准降息节奏。"}', {}

        monkeypatch.setattr(interpret, "call_llm", fake_call)
        items = [
            {
                "id": 10,
                "title": "央行例会强调实施适度宽松货币政策",
                "topic": "宏观货币",
                "source_name": "华尔街见闻·直播",
                "published_at": "2026-12-28",
                "grade_reason": "延续宽松基调，关注降准窗口",
                "body": "中国人民银行货币政策委员会召开例会，强调择机降准降息。",
                "trust": "media",
                "importance": 2,
            }
        ]
        data, _usage = interpret.make_headline({"key": "k"}, items, tier="A")
        assert seen["system"] == interpret.HEADLINE_A_SYSTEM
        assert "【宏观货币】央行例会强调实施适度宽松货币政策" in seen["user"]
        assert "摘要：延续宽松基调，关注降准窗口" in seen["user"]
        assert "择机降准降息" in seen["user"]
        assert data["basis"] == "A"
        assert data["headline"] == "央行表态延续适度宽松取向"

    def test_make_headline_tier_s_preserves_brief_behavior(self, monkeypatch):
        from policy_radar import interpret

        seen = {}

        def fake_call(cfg, system, user, max_tokens=500):
            seen["system"] = system
            seen["user"] = user
            return '{"headline": "国务院印发新规", "why": "影响全行业。"}', {}

        monkeypatch.setattr(interpret, "call_llm", fake_call)
        items = [{"id": 1, "title": "重磅意见"}]
        data, _usage = interpret.make_headline({"key": "k"}, items, briefs={1: "完整解读内容"})
        assert seen["system"] == interpret.HEADLINE_SYSTEM
        assert "完整解读内容" in seen["user"]
        assert data["basis"] == "S"


class TestCallLlm:
    def test_sets_low_reasoning_effort_only_for_gemini(self, monkeypatch):
        from policy_radar import interpret

        calls = []

        class FakeResp:
            status_code = 200
            text = ""

            def json(self):
                return {"choices": [{"finish_reason": "stop", "message": {"content": "OK"}}], "usage": {}}

        def fake_post(url, headers=None, json=None, timeout=180):
            calls.append((url, dict(json or {})))
            return FakeResp()

        monkeypatch.setattr(interpret.httpx, "post", fake_post)

        interpret.call_llm(
            {"key": "k", "model": "gemini-4-helium", "base": "https://generativelanguage.googleapis.com/v1beta/openai"},
            "sys", "user",
        )
        interpret.call_llm(
            {"key": "k", "model": "glm-4", "base": "https://open.bigmodel.cn/api/paas/v4"},
            "sys", "user",
        )
        assert calls[0][1]["reasoning_effort"] == "low"
        assert "reasoning_effort" not in calls[1][1]

    def test_empty_content_raises_clear_runtime_error(self, monkeypatch):
        from policy_radar import interpret

        class FakeResp:
            status_code = 200
            text = ""

            def json(self):
                return {"choices": [{"finish_reason": "length", "message": {"role": "assistant"}}]}

        monkeypatch.setattr(interpret.httpx, "post", lambda *a, **kw: FakeResp())
        with pytest.raises(RuntimeError, match="空内容"):
            interpret.call_llm(
                {"key": "k", "model": "gemini-4-helium", "base": "https://generativelanguage.googleapis.com/v1beta/openai"},
                "sys", "user", max_tokens=16,
            )
