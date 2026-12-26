# -*- coding: utf-8 -*-
"""源适配器：日期解析与四个源的列表解析（全部用真实响应快照）。"""
from __future__ import annotations

import json
import re

import pytest

from policy_radar.sources import (
    ClsLive,
    GenericList,
    GovZuixin,
    MofPolicy,
    NdrcRules,
    PbcOmo,
    SinaLive,
    WscnLive,
    _cls_sign,
    date_from_text,
    date_from_url,
)


class TestDateFromUrl:
    @pytest.mark.parametrize("url,expected", [
        ("/zcfb/202610/t20261022_1408298.html", "2026-10-22"),
        ("/125469/2026102009480530002/index.html", "2026-10-20"),
        ("http://jkw.mof.gov.cn/zhengcefabu/202610/t20261014_4002838.htm", "2026-10-14"),
    ])
    def test_various_formats(self, url, expected):
        assert date_from_url(url) == expected

    @pytest.mark.parametrize("url", [
        "https://www.gov.cn/zhengce/content_7083930.htm",
        "",
        None,
    ])
    def test_no_date(self, url):
        assert date_from_url(url or "") is None

    def test_invalid_month_day(self):
        # 2026-99-99 不该被当成合法日期
        assert date_from_url("/x/20269999/index.html") is None


class TestDateFromText:
    @pytest.mark.parametrize("text,expected", [
        ("2026-10-15", "2026-10-15"),
        ("发布于 2026年10月8日", "2026-10-08"),
        ("2026/9/30", "2026-09-30"),
    ])
    def test_formats(self, text, expected):
        assert date_from_text(text) == expected

    def test_missing(self):
        assert date_from_text("没有日期") is None


class TestGovZuixin:
    def test_parse_real_feed(self, read):
        items = GovZuixin().parse(read("gov_list.json"))
        assert len(items) > 100
        assert all(i.url.startswith("http") for i in items)
        assert all(i.title for i in items)

    def test_first_item_shape(self, read):
        first = GovZuixin().parse(read("gov_list.json"))[0]
        assert first.source_id == "gov_zuixin"
        assert first.group == "国务院"
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", first.published_at)

    def test_empty_list(self):
        assert GovZuixin().parse("[]") == []

    def test_skips_entries_without_url(self):
        payload = '[{"TITLE":"有标题","URL":"https://a.gov.cn/1.htm","DOCRELPUBTIME":"2026-10-01"},' \
                  '{"TITLE":"没链接","URL":"","DOCRELPUBTIME":"2026-10-01"}]'
        assert len(GovZuixin().parse(payload)) == 1


class TestMofPolicy:
    def test_parse(self, read):
        items = MofPolicy().parse(read("mof_list.html"))
        assert len(items) >= 5
        assert all(i.url.startswith("http") for i in items)
        assert all(len(i.title) >= 10 for i in items)

    def test_dates_recovered(self, read):
        items = MofPolicy().parse(read("mof_list.html"))
        dated = [i for i in items if i.published_at]
        assert len(dated) >= 5
        assert all(re.fullmatch(r"20\d{2}-\d{2}-\d{2}", i.published_at) for i in dated)


class TestPbcOmo:
    def test_parse(self, read):
        items = PbcOmo().parse(read("pbc_list.html"))
        assert len(items) >= 5
        assert all(i.url.endswith("/index.html") for i in items)

    def test_dates_and_titles(self, read):
        items = PbcOmo().parse(read("pbc_list.html"))
        assert all(i.published_at for i in items)
        assert any("公开市场业务公告" in i.title for i in items)


class TestNdrcRules:
    def test_parse(self, read):
        items = NdrcRules().parse(read("ndrc_list.html"))
        assert len(items) >= 10
        assert all("ndrc.gov.cn" in i.url for i in items)

    def test_doc_no_extracted(self, read):
        items = NdrcRules().parse(read("ndrc_list.html"))
        with_doc = [i for i in items if i.doc_no]
        assert with_doc, "应至少识别出一个『2026年第N号令』"
        assert all("年第" in i.doc_no for i in with_doc)

    def test_group(self, read):
        assert all(i.group == "部委" for i in NdrcRules().parse(read("ndrc_list.html")))


GENERIC_HTML = """
<html><body>
  <div class="nav">
    <a href="/index.html">网站首页</a>
    <a href="/about/index.html">关于我们</a>
  </div>
  <ul class="list">
    <li><a href="/a/202611/t20261104_1.html">中国人民银行决定下调再贷款利率</a>
        <span>2026-11-04</span></li>
    <li><a href="/a/202611/t20261103_2.html">中国人民银行行长会见外方代表</a>
        <span>2026-11-03</span></li>
  </ul>
</body></html>
"""


class TestGenericList:
    def _src(self, **kw):
        return GenericList("pbc_news", "央行新闻", "部委",
                           "https://www.pbc.gov.cn/news/", **kw)

    def test_requires_nearby_date(self):
        items = self._src().parse(GENERIC_HTML)
        # 导航链接没有日期，应被排除
        assert len(items) == 2
        assert all(i.published_at for i in items)

    def test_absolute_urls(self):
        for item in self._src().parse(GENERIC_HTML):
            assert item.url.startswith("https://www.pbc.gov.cn/")

    def test_policy_filter(self):
        items = self._src(require=("通知", "决定")).parse(GENERIC_HTML)
        assert [i.title for i in items] == ["中国人民银行决定下调再贷款利率"]

    def test_no_filter_keeps_all(self):
        assert len(self._src().parse(GENERIC_HTML)) == 2

    def test_date_from_url_when_no_sibling_date(self):
        html = ('<html><body><ul><li>'
                '<a href="/x/20261015/t20261015_9.html">某政策文件印发通知</a>'
                '</li></ul></body></html>')
        items = self._src().parse(html)
        assert items[0].published_at == "2026-10-15"


def wscn_item(item_id: int, text: str, ts: int = 1793788488):
    return {"id": item_id, "content_text": text, "display_time": ts,
            "uri": f"https://wallstreetcn.com/livenews/{item_id}"}


def wscn_payload(items: list[dict]) -> str:
    return json.dumps({"data": {"items": items}}, ensure_ascii=False)


class TestWscnLive:
    def _parse(self, items):
        return WscnLive().parse_pages([wscn_payload(items)])

    def test_keeps_policy(self):
        got = self._parse([wscn_item(1, "国家发改委印发《招标投标领域公共信用信息目录》。")])
        assert len(got) == 1
        assert got[0].trust == "media"
        assert "国家发改委" in got[0].title

    def test_drops_company_announcement(self):
        got = self._parse([wscn_item(
            1, "某科技公告，公司控股股东收到中国证监会立案告知书，涉及信息披露违规。")])
        assert got == []

    def test_drops_meeting(self):
        got = self._parse([wscn_item(
            1, "商务部部长王文涛会见挪威工商大臣米尔塞特，双方就经贸关系交换意见。")])
        assert got == []

    def test_drops_foreign_lead(self):
        got = self._parse([wscn_item(
            1, "巴西财政部长表示，不考虑调整现有财政政策框架。")])
        assert got == []

    def test_keeps_overseas_macro_and_tariff(self):
        got = self._parse([
            wscn_item(1, "美联储宣布维持联邦基金利率目标区间不变，鲍威尔称降息需看通胀数据。"),
            wscn_item(2, "美国商务部宣布将多家中国企业列入半导体出口管制实体清单。"),
            wscn_item(3, "特朗普表示将对进口商品加征新一轮关税。"),
        ])
        assert len(got) == 3

    def test_drops_broker_lottery_holiday_and_hightech_noise(self):
        got = self._parse([
            wscn_item(1, "光大期货：黄金聚焦通胀数据验证，美联储利率预期扰动市场。"),
            wscn_item(2, "财政部公布2026年11月份全国彩票销售情况。"),
            wscn_item(3, "永冠新材公告称全资子公司通过高新技术企业认定，获税务总局备案。"),
            wscn_item(4, "国务院办公厅发布关于2027年部分节假日休市安排的通知。"),
        ])
        assert got == []

    def test_drops_market_chatter(self):
        got = self._parse([wscn_item(
            1, "科创50指数半日涨0.85%，半导体芯片股集体反弹，政策预期升温。")])
        assert got == []

    def test_dedupes_same_title(self):
        text = "国家发改委印发《生态产品总值核算规范》，明确核算方法。"
        got = self._parse([wscn_item(1, text, 1793788488),
                           wscn_item(2, text + "（更新）", 1793788400)])
        assert len(got) == 1

    def test_dedupes_across_pages_by_id(self):
        item = wscn_item(7, "国务院印发《关于促进就业的意见》，提出多项举措。")
        got = WscnLive().parse_pages([wscn_payload([item]), wscn_payload([item])])
        assert len(got) == 1

    def test_published_date_from_timestamp(self):
        got = self._parse([wscn_item(1, "国务院印发《关于促进就业的意见》。",
                                     ts=1793788488)])
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", got[0].published_at)

    def test_long_lead_not_truncated(self):
        # 曾经砍到 42 字，A 级列表全是半句话
        body = "国家发改委印发《招标投标领域公共信用信息目录》，" + "明确各项要求" * 12 + "。"
        got = self._parse([wscn_item(1, body)])
        assert len(got[0].title) > 42
        assert got[0].title.endswith("明确各项要求")

    def test_prefers_native_title_merges_more_and_skips_calendar(self):
        cal_item = wscn_item(1, "美联储公布利率决议，维持联邦基金利率不变。")
        cal_item["is_calendar"] = True
        rich_item = wscn_item(2, "国家发改委印发算力基础设施建设行动方案，明确阶段性目标。")
        rich_item["title"] = "发改委印发算力行动方案"
        rich_item["content_more"] = "<p>补充细则：2027年智算规模再提升。</p>"
        rich_item["score"] = 2
        rich_item["channels"] = ["global-channel", "a-stock-channel", "bond-channel"]

        got = self._parse([cal_item, rich_item])
        assert len(got) == 1
        assert got[0].title == "发改委印发算力行动方案"
        assert "补充细则：2027年智算规模再提升。" in got[0]._full
        assert got[0].source_tags == "A股,债市"
        assert got[0].importance == 2


class TestSinaLive:
    def test_filters_stock_noise_and_extracts_bracket_title(self):
        payload = json.dumps({
            "result": {"data": {"feed": {"list": [
                {"id": 1, "create_time": "2026-11-27 15:40:00",
                 "rich_text": "【艾罗能源：控股股东增持计划时间过半】艾罗能源公告，尚未实施增持。",
                 "docurl": ""},
                {"id": 2, "create_time": "2026-11-27 15:42:00",
                 "rich_text": "【五部门印发技工教育发展意见】人力资源社会保障部、财政部等五部门联合印发意见，部署相关工作。",
                 "docurl": "https://finance.sina.com.cn/roll/2026-11-27/doc-1.shtml"},
            ]}}}
        }, ensure_ascii=False)
        items = SinaLive().parse_pages([payload])
        assert len(items) == 1
        assert items[0].source_id == "sina_live"
        assert items[0].trust == "media"
        assert items[0].title == "五部门印发技工教育发展意见"
        assert items[0].published_at == "2026-11-27"
        assert items[0].url == "https://finance.sina.com.cn/roll/2026-11-27/doc-1.shtml"

    def test_fallback_url_when_docurl_empty(self):
        payload = json.dumps({
            "result": {"data": {"feed": {"list": [
                {"id": 99, "create_time": "2026-11-27 15:00:00",
                 "rich_text": "中国人民银行决定下调存款准备金率0.5个百分点。",
                 "docurl": ""},
            ]}}}
        }, ensure_ascii=False)
        items = SinaLive().parse_pages([payload])
        assert len(items) == 1
        assert items[0].url == "https://finance.sina.com.cn/7x24/?id=99"

    def test_filters_noise_tags_and_keeps_macro_tags(self):
        payload = json.dumps({
            "result": {"data": {"feed": {"list": [
                {"id": 1, "create_time": "2026-12-22 10:00:00",
                 "rich_text": "【华泰证券：储能及电网设备需求增长空间有望打开】发改委政策推动。",
                 "tag": [{"name": "观点"}, {"name": "市场"}], "docurl": ""},
                {"id": 2, "create_time": "2026-12-22 10:01:00",
                 "rich_text": "美联储公布利率决议，维持利率不变。",
                 "tag": [{"name": "宏观"}], "ext": '{"needCalender": true}', "docurl": ""},
                {"id": 3, "create_time": "2026-12-22 10:02:00",
                 "rich_text": "【央行下调再贷款利率】中国人民银行决定下调支农支小再贷款利率0.25个百分点。",
                 "tag": [{"name": "央行"}, {"name": "焦点"}, {"name": "市场"}],
                 "ext": '{"docurl": "https://finance.sina.com.cn/roll/doc-3.shtml"}',
                 "docurl": ""},
            ]}}}
        }, ensure_ascii=False)
        items = SinaLive().parse_pages([payload])
        assert len(items) == 1
        assert items[0].title == "央行下调再贷款利率"
        assert items[0].source_tags == "央行,焦点,市场"
        assert items[0].importance == 2
        assert items[0].url == "https://finance.sina.com.cn/roll/doc-3.shtml"


class TestClsLive:
    def test_sign_is_deterministic_sha1_then_md5(self):
        import hashlib

        params = {"os": "web", "app": "CailianpressWeb", "rn": "50", "sv": "8.4.6"}
        expected_qs = "app=CailianpressWeb&os=web&rn=50&sv=8.4.6"
        expected = hashlib.md5(
            hashlib.sha1(expected_qs.encode("utf-8")).hexdigest().encode("utf-8")
        ).hexdigest()
        assert _cls_sign(params) == expected
        # 顺序无关
        assert _cls_sign(dict(reversed(list(params.items())))) == expected

    def test_filters_ads_calendar_and_noise_and_extracts_fields(self):
        from datetime import datetime

        ts = int(datetime(2026, 12, 26, 10, 0, 0).timestamp())
        payload = json.dumps({
            "errno": 0,
            "data": {"roll_data": [
                {"id": 1, "ctime": ts, "level": "B", "is_ad": 1,
                 "title": "国务院印发广告测试意见",
                 "content": "国务院印发广告测试意见，这是广告。"},
                {"id": 2, "ctime": ts, "level": "A", "invest_calendar": {"id": 9},
                 "title": "美联储公布利率决议",
                 "content": "美联储公布利率决议，维持利率不变。"},
                {"id": 3, "ctime": ts, "level": "C",
                 "title": "某公司涨停",
                 "content": "某公司股票涨停，机构买入。"},
                {"id": 4, "ctime": ts, "level": "A",
                 "invest_calendar": {"id": 0, "data_id": 0},
                 "title": "央行宣布降准0.5个百分点",
                 "content": "【央行宣布降准0.5个百分点】财联社12月26日电，中国人民银行决定下调存款准备金率0.5个百分点。",
                 "subjects": [{"subject_name": "央行"}, {"subject_name": "宏观"}, {"subject_name": "央行"}],
                 "shareurl": "https://api3.cls.cn/share/article/4"},
                {"id": 5, "ctime": ts, "level": "B",
                 "title": "财政部印发消费补贴方案",
                 "content": "财政部出台以旧换新补贴实施细则，扩大支持范围。",
                 "subjects": [{"subject_name": "消费"}]},
                {"id": 6, "ctime": ts, "level": "C",
                 "title": "工信部发布算力试点通知",
                 "content": "工信部发布算力基础设施建设试点名单通知。",
                 "subjects": []},
            ]},
        }, ensure_ascii=False)
        items = ClsLive().parse_pages([payload])
        assert len(items) == 3
        assert items[0].source_id == "cls_live"
        assert items[0].trust == "media"
        assert items[0].title == "央行宣布降准0.5个百分点"
        assert items[0].published_at == "2026-12-26"
        assert items[0].url == "https://www.cls.cn/detail/4"
        assert items[0].source_tags == "央行,宏观"
        assert items[0].importance == 3
        assert "下调存款准备金率0.5个百分点" in items[0]._full
        assert items[1].importance == 2
        assert items[2].importance == 1

    def test_title_fallback_and_cross_page_dedup(self):
        ts = 1798269091
        page1 = json.dumps({"data": {"roll_data": [
            {"id": 10, "ctime": ts, "level": "C", "title": "",
             "content": "【国务院印发促进消费意见】国务院印发意见，部署扩大内需举措。"},
            {"id": 11, "ctime": ts, "level": "C", "title": "",
             "content": "发改委发布新能源并网试点方案。后续细则待出。"},
        ]}}, ensure_ascii=False)
        page2 = json.dumps({"data": {"roll_data": [
            {"id": 10, "ctime": ts, "level": "C", "title": "",
             "content": "【国务院印发促进消费意见】国务院印发意见，部署扩大内需举措。"},
        ]}}, ensure_ascii=False)
        items = ClsLive().parse_pages([page1, page2])
        assert len(items) == 2
        assert items[0].title == "国务院印发促进消费意见"
        assert items[1].title == "发改委发布新能源并网试点方案"

    def test_fetch_paginates_with_refresh_type_and_sign(self):
        import time as _time

        now = int(_time.time())
        calls: list[dict] = []

        class FakeResp:
            def __init__(self, url: str, body: dict):
                self.url = url
                self.status_code = 200
                self.content = json.dumps(body).encode("utf-8")

            def json(self):
                return json.loads(self.content.decode("utf-8"))

        class FakeClient:
            def get(self, url, params=None, headers=None):
                calls.append({"url": url, "params": dict(params or {}), "headers": dict(headers or {})})
                if len(calls) == 1:
                    return FakeResp(url, {"data": {"roll_data": [
                        {"id": 1, "ctime": now - 100},
                        {"id": 2, "ctime": now - 3600},
                    ]}})
                return FakeResp(url, {"data": {"roll_data": [
                    {"id": 3, "ctime": now - 30 * 3600},
                ]}})

        fetched = ClsLive().fetch(FakeClient())
        assert len(fetched) == 2
        assert len(calls) == 2
        # 第 1 页无 last_time，但带 sign 和 Referer
        assert "last_time" not in calls[0]["params"]
        assert "refresh_type" not in calls[0]["params"]
        assert calls[0]["headers"]["Referer"] == "https://www.cls.cn/telegraph"
        p0_raw = {k: v for k, v in calls[0]["params"].items() if k != "sign"}
        assert calls[0]["params"]["sign"] == _cls_sign(p0_raw)
        # 第 2 页带 refresh_type=1、last_time=上一页最小 ctime 和对应 sign
        assert calls[1]["params"]["refresh_type"] == "1"
        assert calls[1]["params"]["last_time"] == str(now - 3600)
        p1_raw = {k: v for k, v in calls[1]["params"].items() if k != "sign"}
        assert calls[1]["params"]["sign"] == _cls_sign(p1_raw)
