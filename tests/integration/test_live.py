# -*- coding: utf-8 -*-
"""集成测试：真实网络 + 真实模型。

默认不跑（pytest.ini 里 -m "not integration"）。要跑：

    python -m pytest -m integration -v

这几条测试的失败含义和单元测试不同：
它们红，通常不是代码错，而是"今天源挂了"或"模型配置变了"——
这正是要监控的东西。
"""
from __future__ import annotations

from datetime import date, timedelta

import httpx
import pytest

from policy_radar import config, daily, interpret, store
from policy_radar.extract import extract
from policy_radar.sources import SOURCES, GovZuixin, MofPolicy, NdrcRules, PbcOmo

pytestmark = pytest.mark.integration


def fetch(url: str) -> str:
    with httpx.Client(follow_redirects=True, timeout=config.TIMEOUT,
                      headers=config.HEADERS) as client:
        resp = client.get(url)
    assert resp.status_code == 200, f"{url} 返回 {resp.status_code}"
    return daily.decode(resp.content)


class TestLiveSources:
    @pytest.mark.parametrize("source_cls", [GovZuixin, MofPolicy, PbcOmo, NdrcRules])
    def test_source_returns_items(self, source_cls):
        src = source_cls()
        items = src.parse(fetch(src.url))
        assert len(items) > 0, f"{src.name} 解析出 0 条，页面结构可能变了"
        assert all(i.url.startswith("http") for i in items)
        assert all(i.title for i in items)

    @pytest.mark.parametrize("source_cls", [GovZuixin, MofPolicy, PbcOmo, NdrcRules])
    def test_source_is_alive(self, source_cls):
        """源的"最新一条"不该停在很久以前——这是静默断流的探测器。"""
        src = source_cls()
        dated = [i.published_at for i in src.parse(fetch(src.url)) if i.published_at]
        assert dated, f"{src.name} 一条日期都解析不出来"
        cutoff = (date.today() - timedelta(days=90)).isoformat()
        assert max(dated) >= cutoff, f"{src.name} 最新条目停在 {max(dated)}"


class TestLiveDetail:
    def test_gov_detail_has_body(self):
        items = GovZuixin().parse(fetch(GovZuixin().url))
        item = items[0]
        _title, body, _att = extract(fetch(item.url), "gov_zuixin", item.url)
        assert len(body) > 200, f"《{item.title}》正文只有 {len(body)} 字"

    def test_attachment_link_is_absolute(self):
        """发改委的法规常在 PDF 附件里，附件 URL 必须能直接下载。"""
        items = NdrcRules().parse(fetch(NdrcRules().url))
        for item in items[:5]:
            _t, _b, attachments = extract(fetch(item.url), "ndrc_rules", item.url)
            for a in attachments:
                assert a["url"].startswith("https://www.ndrc.gov.cn/"), a


class TestLiveLLM:
    """一次真实调用，控制在几百 token。"""

    BODY = ("中国人民银行公开市场业务操作室公告：为保持银行体系流动性充裕，"
            "2026年10月20日中国人民银行以固定利率、数量招标方式开展了2000亿元"
            "7天期逆回购操作，中标利率为1.40%。特此公告。")

    def _item(self):
        return {"id": 0, "title": "中国人民银行公开市场业务交易公告",
                "doc_no": None, "published_at": date.today().isoformat(),
                "body": self.BODY, "url": "https://example.gov.cn/x",
                "source_name": "中国人民银行"}

    def test_config_present(self):
        cfg = interpret.load_llm_config()
        assert cfg["key"], "未找到 GLM_API_KEY（china-macro-report/.env 或 .env）"
        assert cfg["model"], "未找到 GLM_MODEL"

    def test_brief_call(self):
        cfg = interpret.load_llm_config()
        if not cfg["key"]:
            pytest.skip("未配置模型")
        system, user = interpret.build_brief_prompt(self._item())
        content, usage = interpret.call_llm(cfg, system, user,
                                            timeout=120, max_tokens=600)
        assert len(content) > 80, f"模型输出过短：{content[:100]}"
        assert usage.get("total_tokens", 0) > 0
        assert usage["total_tokens"] < 20000, "输入被意外放大，检查 prompt 截断"

    def test_citation_check_runs_on_real_output(self):
        cfg = interpret.load_llm_config()
        if not cfg["key"]:
            pytest.skip("未配置模型")
        system, user = interpret.build_brief_prompt(self._item())
        content, _usage = interpret.call_llm(cfg, system, user,
                                             timeout=120, max_tokens=600)
        stats = interpret.verify_quotes(content, self.BODY)
        # 引号里的话应当多数能在原文找到；全错说明模型在编
        assert stats["ratio"] >= 0.5, f"引号核对 {stats}"


class TestLivePipeline:
    def test_collect_all_sources_into_temp_db(self, conn):
        results = daily.collect(conn, days=7)
        assert len(results) == len(SOURCES)
        errors = [r for r in results if r["status"] == "error"]
        assert not errors, f"以下源抓取失败：{errors}"
        assert sum(r["new"] for r in results) >= 0
        assert store.total_count(conn) >= 0

    def test_site_builds_from_live_data(self, conn, tmp_path, monkeypatch):
        from policy_radar import site

        daily.collect(conn, days=30)
        monkeypatch.setattr(site, "OUT", tmp_path / "index.html")
        path = site.build(days=30)
        html = path.read_text(encoding="utf-8")
        assert "政策雷达" in html
        assert 'id="data"' in html
        assert path.stat().st_size > 5000
