# -*- coding: utf-8 -*-
"""日报渲染：分级分区、源健康位置、空数据降级。"""
from __future__ import annotations

from datetime import date

from policy_radar.daily import _join, _health_block, render


def row(item_id: int, title: str, grade: str = "A", **kw):
    base = {"id": item_id, "title": title, "url": f"https://x/{item_id}",
            "source_name": "政府网", "published_at": "2026-10-21",
            "doc_no": None, "grade": grade}
    base.update(kw)
    return base


def result(status="ok", name="政府网", **kw):
    base = {"name": name, "status": status, "parsed": 10, "new": 1,
            "ms": 100, "note": "", "latest": "2026-10-21"}
    base.update(kw)
    return base


class TestRender:
    def test_section_order(self):
        graded = [(row(1, "关于X的意见", "S"), "S"),
                  (row(2, "某个办法", "A"), "A"),
                  (row(3, "例行公告", "B"), "B")]
        md = render(None, [result()], 7, graded, {1: "四段解读正文"}, None)
        assert md.index("## S 级") < md.index("## A 级") < md.index("B 级（1 条")

    def test_s_item_embeds_brief(self):
        graded = [(row(1, "关于X的意见", "S"), "S")]
        md = render(None, [result()], 7, graded, {1: "四段解读正文"}, None)
        assert "四段解读正文" in md

    def test_s_item_without_brief_is_marked(self):
        graded = [(row(1, "关于X的意见", "S"), "S")]
        md = render(None, [result()], 7, graded, {}, None)
        assert "_（未生成解读）_" in md

    def test_headline_at_top(self):
        graded = [(row(1, "关于X的意见", "S"), "S")]
        md = render(None, [result()], 7, graded, {1: "正文"},
                    {"headline": "今天最重要的事", "why": "因为很重要"})
        assert md.index("今天最重要的事") < md.index("## S 级")
        assert "因为很重要" in md

    def test_no_headline_when_absent(self):
        graded = [(row(1, "标题", "A"), "A")]
        md = render(None, [result()], 7, graded, {}, None)
        assert "> **" not in md

    def test_empty_window(self):
        md = render(None, [result()], 7, [], {}, None)
        assert "没有抓到任何条目" in md

    def test_health_is_last(self):
        graded = [(row(1, "标题", "A"), "A")]
        md = render(None, [result()], 7, graded, {}, None)
        assert md.rstrip().endswith("正常 · 最新条目 2026-10-21*")

    def test_b_items_collapsed(self):
        graded = [(row(9, "例行公告", "B"), "B")]
        md = render(None, [result()], 7, graded, {}, None)
        assert "<details>" in md and "</details>" in md

    def test_d_items_hidden_from_brief_and_count(self):
        graded = [
            (row(1, "保留政策", "A"), "A"),
            (row(2, "噪音快讯", "D"), "D"),
        ]
        md = render(None, [result()], 7, graded, {}, None)
        assert "保留政策" in md
        assert "噪音快讯" not in md
        assert "共 1 条（S 0 / A 1 / B 0）" in md

    def test_all_d_items_message(self):
        graded = [(row(1, "噪音快讯", "D"), "D")]
        md = render(None, [result()], 7, graded, {}, None)
        assert "没有达到关注标准" in md
        assert "噪音快讯" not in md

    def test_anomaly_expands_health_table(self):
        graded = [(row(1, "标题", "A"), "A")]
        md = render(None, [result("error", "财政部", note="超时", latest=None)], 7, graded, {}, None)
        assert "## 源健康" in md
        assert "需检查" in md
        assert "超时" in md


class TestJoin:
    def test_collapses_blank_lines(self):
        assert _join(["a", "", "", "", "b"]) == "a\n\nb"

    def test_keeps_single_blank(self):
        assert _join(["a", "", "b"]) == "a\n\nb"


class TestHealthBlock:
    def test_all_ok_single_line(self):
        lines = _health_block([result(), result(name="财政部")], [])
        assert "源 2/2 正常" in lines[2]
        assert "## 源健康" not in lines

    def test_flags_each_anomaly(self):
        bad = result("empty", "财政部")
        lines = _health_block([result(), bad], [bad])
        text = "\n".join(lines)
        assert "❌ empty" in text
        assert "财政部（empty）" in text
