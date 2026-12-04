# -*- coding: utf-8 -*-
"""正文提取：容器识别、JS 剔除、附件抽取。"""
from __future__ import annotations

from policy_radar.extract import extract


class TestGovDetail:
    def test_body_extracted(self, read):
        title, body, attachments = extract(
            read("gov_detail.html"), "gov_zuixin", "https://www.gov.cn/x.htm")
        assert len(body) > 3000, "政府网正文应在 3000 字以上"
        assert "科技创新" in body
        assert attachments == []

    def test_script_not_in_body(self, read):
        _t, body, _a = extract(read("gov_detail.html"), "gov_zuixin",
                               "https://www.gov.cn/x.htm")
        # 老模板的 JS 曾被抓成正文，这里守住
        assert "function goSearch" not in body
        assert "var jdFlag" not in body
        assert "document.write" not in body

    def test_paragraphs_joined(self, read):
        _t, body, _a = extract(read("gov_detail.html"), "gov_zuixin",
                               "https://www.gov.cn/x.htm")
        assert "\n\n" in body, "多段正文应以空行分隔"

    def test_title_cleaned(self, read):
        title, _b, _a = extract(read("gov_detail.html"), "gov_zuixin",
                                "https://www.gov.cn/x.htm")
        assert "中国政府网" not in title


class TestNdrcDetail:
    def test_attachment_found(self, read):
        _t, _body, attachments = extract(
            read("ndrc_detail.html"), "ndrc_rules",
            "https://www.ndrc.gov.cn/xxgk/zcfb/fzggwl/202610/t20261022_1408298.html")
        assert len(attachments) == 1
        assert attachments[0]["url"].startswith("https://www.ndrc.gov.cn/")
        assert attachments[0]["url"].endswith(".pdf")

    def test_body_short_but_present(self, read):
        _t, body, _a = extract(read("ndrc_detail.html"), "ndrc_rules",
                               "https://www.ndrc.gov.cn/x.html")
        # 令正文很短，但必须是中文正文，不能是 JS
        assert "发展改革委" in body or "办法" in body
        assert "var " not in body


class TestOtherSources:
    def test_pbc(self, read):
        _t, body, _a = extract(read("pbc_detail.html"), "pbc_omo",
                               "https://www.pbc.gov.cn/x.html")
        assert "中国人民银行" in body
        assert len(body) > 20

    def test_mof(self, read):
        _t, body, _a = extract(read("mof_detail.html"), "mof_policy",
                               "http://www.mof.gov.cn/x.htm")
        assert len(body) > 80


class TestFallback:
    def test_unknown_source_uses_generic(self, read):
        _t, body, _a = extract(read("gov_detail.html"), "unknown_source",
                               "https://www.gov.cn/x.htm")
        assert len(body) > 1000, "未知源也应能靠通用选择器兜底"

    def test_empty_html(self):
        title, body, attachments = extract("<html><body></body></html>")
        assert title == ""
        assert body == ""
        assert attachments == []

    def test_broken_html_does_not_raise(self):
        _t, body, _a = extract("<div><p>未闭合")
        assert isinstance(body, str)
