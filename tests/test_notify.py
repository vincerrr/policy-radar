# -*- coding: utf-8 -*-
"""微信推送：内容裁剪与三种通道的请求格式。不发真实请求。"""
from __future__ import annotations

import pytest

from policy_radar import notify

BRIEF = """# 2026-11-05 政策纪要

> **央行下调再贷款利率至 1%，支持比例提至 100%**

窗口 7 天 · 共 20 条（S 3 / A 10 / B 7）

## S 级

### 中国人民银行加力实施股票回购增持再贷款政策

自 2026 年 11 月 4 日起，利率下调 0.25 个百分点。

<details><summary>B 级（7 条）</summary>

- 一条不该出现在推送里的 B 级

</details>

---

*源 6/6 正常*
"""


class TestBuildPush:
    def test_title_has_date_and_headline(self):
        title, _body = notify.build_push(BRIEF)
        assert title.startswith("2026-11-05 政策纪要")
        assert "央行下调再贷款利率" in title

    def test_long_headline_truncated_in_title(self):
        long_brief = "# 2026-11-05 政策纪要\n\n> **" + "很长的判断" * 10 + "**\n"
        title, _ = notify.build_push(long_brief)
        assert title.endswith("…")
        assert len(title) < 60

    def test_details_block_removed(self):
        _title, body = notify.build_push(BRIEF)
        assert "<details>" not in body
        assert "不该出现在推送里" not in body

    def test_keeps_main_sections(self):
        _title, body = notify.build_push(BRIEF)
        assert "## S 级" in body
        assert "利率下调 0.25 个百分点" in body

    def test_truncates_long_body(self):
        _title, body = notify.build_push("# x\n\n" + "字" * 10000, limit=100)
        assert body.endswith("完整版见本地网页）")
        assert len(body) < 400

    def test_empty_input_does_not_crash(self):
        title, body = notify.build_push("")
        assert "政策纪要" in title
        assert body == ""


class FakeResponse:
    def __init__(self, payload=None, status=200):
        self.status_code = status
        self._payload = payload or {}
        self.text = "{}"

    def json(self):
        return self._payload


class Recorder:
    """替换 httpx.post，记录调用参数。"""

    def __init__(self, response):
        self.response = response
        self.calls = []

    def __call__(self, url, **kw):
        self.calls.append({"url": url, **kw})
        return self.response


class TestSend:
    def test_serverchan(self, monkeypatch):
        rec = Recorder(FakeResponse({"code": 0}))
        monkeypatch.setattr(notify.httpx, "post", rec)
        res = notify.send({"provider": "serverchan", "key": "SCT123"}, "标题", "正文")
        assert res["ok"] is True
        assert rec.calls[0]["url"] == "https://sctapi.ftqq.com/SCT123.send"
        assert rec.calls[0]["data"]["title"] == "标题"

    def test_serverchan_reports_business_error(self, monkeypatch):
        monkeypatch.setattr(notify.httpx, "post",
                            Recorder(FakeResponse({"code": 40001})))
        res = notify.send({"provider": "serverchan", "key": "k"}, "t", "b")
        assert res["ok"] is False

    def test_pushplus(self, monkeypatch):
        rec = Recorder(FakeResponse({"code": 200}))
        monkeypatch.setattr(notify.httpx, "post", rec)
        res = notify.send({"provider": "pushplus", "key": "tok"}, "标题", "正文")
        assert res["ok"] is True
        body = rec.calls[0]["json"]
        assert body["token"] == "tok"
        assert body["template"] == "markdown"

    def test_wecom(self, monkeypatch):
        rec = Recorder(FakeResponse({"errcode": 0}))
        monkeypatch.setattr(notify.httpx, "post", rec)
        res = notify.send({"provider": "wecom",
                           "webhook": "https://qyapi.weixin.qq.com/x"}, "标题", "正文")
        assert res["ok"] is True
        assert rec.calls[0]["json"]["msgtype"] == "markdown"

    def test_wecom_without_webhook_raises(self):
        with pytest.raises(RuntimeError, match="WECOM_WEBHOOK"):
            notify.send({"provider": "wecom", "webhook": ""}, "t", "b")

    def test_missing_key_raises(self):
        with pytest.raises(RuntimeError, match="NOTIFY_KEY"):
            notify.send({"provider": "serverchan", "key": ""}, "t", "b")

    def test_read_env_ignores_trailing_empty_override(self, tmp_path, monkeypatch):
        from policy_radar import config
        (tmp_path / ".env").write_text(
            "NOTIFY_PROVIDER=pushplus\nNOTIFY_KEY=abc123\nNOTIFY_KEY=\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(config, "ROOT", tmp_path)
        monkeypatch.delenv("NOTIFY_KEY", raising=False)
        cfg = notify.load_config()
        assert cfg["provider"] == "pushplus"
        assert cfg["key"] == "abc123"

    def test_pushplus_html_template_param(self, monkeypatch):
        rec = Recorder(FakeResponse({"code": 200}))
        monkeypatch.setattr(notify.httpx, "post", rec)
        res = notify.send({"provider": "pushplus", "key": "tok"}, "标题", "<div>html</div>", template="html")
        assert res["ok"] is True
        assert rec.calls[0]["json"]["template"] == "html"


class TestMobileHtmlPush:
    SAMPLE = """# 2026-12-03 政策纪要

> **国常会稳市信号明确**

*将提振市场信心，重点看配套落地。*

窗口 7 天 · 共 12 条（S 1 / A 10 / B 1）

## S 级

### 中共中央办公厅印发某<script>alert(1)</script>意见

*2026-12-02 · 华尔街见闻·直播 · [原文](https://wallstreetcn.com/livenews/1)*

第一段解读正文。

第二段传导路径。

## A 级

- **2026-12-03** [商务部召开例行新闻发布会并发布第四版《境外中资企业机构和人员安全管理指南》指出当前外部环境复杂严峻需要全方位统筹发展和安全](https://wallstreetcn.com/livenews/2) — *华尔街见闻·直播*
- **2026-12-02** [财政部通知](https://finance.sina.cn/1.html) — *新浪财经·7x24*

<details><summary>B 级</summary>

- 忽略条

</details>

---

*源 2/2 正常 · 最新条目 2026-12-03*
"""

    def test_parse_brief_extracts_sections(self):
        parsed = notify.parse_brief(self.SAMPLE)
        assert parsed["day"] == "2026-12-03"
        assert parsed["headline"] == "国常会稳市信号明确"
        assert parsed["why"] == "将提振市场信心，重点看配套落地。"
        assert len(parsed["s_items"]) == 1
        assert parsed["s_items"][0]["source"] == "华尔街见闻·直播"
        assert len(parsed["s_items"][0]["paras"]) == 2
        assert len(parsed["a_items"]) == 2

    def test_build_push_html_renders_cards_stocks_and_escapes(self):
        stocks = [
            {
                "code": "603871",
                "stock_name": "嘉友国际",
                "item_type": "announcement",
                "category": "重大事项",
                "is_important": 1,
                "source_name": "巨潮资讯",
                "title": "关于签订合作备忘录的公告",
                "url": "https://static.cninfo.com.cn/a.PDF",
                "published_at": "2026-11-13",
            }
        ]
        title, html_body = notify.build_push_html(
            self.SAMPLE,
            stock_items=stocks,
            site_url="https://example.com/radar",
            max_a=1,
        )
        assert "2026-12-03 政策纪要" in title
        assert "<script>" not in html_body
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_body
        assert "自选股重点动态" in html_body
        assert "嘉友国际 603871" in html_body
        assert "重大事项" in html_body
        assert "查看 PDF ›" in html_body
        assert "另有 1 条 A 级动态" in html_body
        assert "打开完整网页版 ›" in html_body
        # A 级长标题截断为普通黑字，不生成整段蓝字链接
        assert "…" in html_body
        assert "原文 ›" in html_body

    def test_push_routes_pushplus_to_html_and_serverchan_to_markdown(self, tmp_path, monkeypatch):
        brief = tmp_path / "brief.md"
        brief.write_text(self.SAMPLE, encoding="utf-8")

        rec_pp = Recorder(FakeResponse({"code": 200}))
        monkeypatch.setattr(notify.httpx, "post", rec_pp)
        res_pp = notify.push(brief, cfg={"provider": "pushplus", "key": "k", "site_url": ""}, stock_items=[])
        assert res_pp["ok"] is True
        assert res_pp["template"] == "html"
        assert rec_pp.calls[0]["json"]["template"] == "html"

        rec_sc = Recorder(FakeResponse({"code": 0}))
        monkeypatch.setattr(notify.httpx, "post", rec_sc)
        res_sc = notify.push(brief, cfg={"provider": "serverchan", "key": "SCT1"})
        assert res_sc["ok"] is True
        assert res_sc["template"] == "markdown"

    def test_build_push_html_macro_updates_optional_and_escaped(self):
        # 无新发布指标时不渲染区块
        _t0, html_none = notify.build_push_html(self.SAMPLE, macro_updates=[])
        assert "今日新发布宏观指标" not in html_none
        assert "新发布指标" not in html_none

        macro_items = [
            {
                "slug": "cpi",
                "short_name": "CPI",
                "category": "物价",
                "category_color": "#3b82f6",
                "latest_date": "2026-11",
                "latest_value_display": "0.50",
                "unit": "%",
                "delta_dir": "up",
                "delta_arrow": "↑",
                "delta_display": "+0.20 个百分点",
                "analysis_text": "物价温和回升<script>alert(1)</script>",
                "source_name": "国家统计局",
                "source_url": "https://www.stats.gov.cn/sj/zxfb/",
            }
        ]
        _t1, html_with = notify.build_push_html(self.SAMPLE, macro_updates=macro_items)
        assert "新发布指标 1" in html_with
        assert "今日新发布宏观指标" in html_with
        assert "CPI" in html_with
        assert "0.50" in html_with
        assert "+0.20 个百分点" in html_with
        assert "<script>" not in html_with
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_with

    def test_build_push_html_policy_meta_and_macro_updated_date(self):
        p_meta = {
            "https://wallstreetcn.com/livenews/1": {
                "topic": "宏观货币",
                "reason": "定调适度宽松",
            },
            "https://finance.sina.cn/1.html": {
                "topic": "财政政策",
                "reason": "扩大补贴范围<script>alert(2)</script>",
            },
        }
        macro_items = [
            {
                "slug": "cpi",
                "short_name": "CPI",
                "category": "物价",
                "category_color": "#3b82f6",
                "latest_date": "2026-11",
                "updated_date": "2026-12-24",
                "latest_value_display": "0.50",
                "unit": "%",
                "source_name": "国家统计局",
                "source_url": "https://www.stats.gov.cn/sj/zxfb/",
            }
        ]
        _t, html_body = notify.build_push_html(
            self.SAMPLE,
            macro_updates=macro_items,
            policy_meta=p_meta,
        )
        assert "宏观货币" in html_body
        assert "财政政策" in html_body
        assert "摘要：" in html_body
        assert "扩大补贴范围&lt;script&gt;alert(2)&lt;/script&gt;" in html_body
        assert "<script>" not in html_body
        assert "更新 2026-12-24" in html_body
