# -*- coding: utf-8 -*-
"""源适配器：每个源只做一件事 —— 把原始响应变成统一的 Link 列表。

设计约束（见设计文档 §3.2）：
- 只用 httpx + lxml，不引入浏览器；
- 解析失败不影响其他源；
- 日期从 URL 里取优先（比页面文本更稳），取不到再退回页面文本。
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urljoin

from lxml import html as LH

# 20261022 / t20261022_1408298 / 2026102009480530002 都能命中
DATE_IN_URL = re.compile(r"(20\d{2})(\d{2})(\d{2})")
DATE_TEXT = re.compile(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})")


@dataclass
class Link:
    """归一化后的条目。"""

    source_id: str
    group: str
    title: str
    url: str
    published_at: str | None = None
    doc_no: str | None = None
    trust: str = "official"  # official | media —— 媒体只当"发现器"，不当证据
    source_tags: str = ""    # 逗号分隔的原生标签/频道
    importance: int = 0      # 媒体重要度（见闻 score 1-3；新浪焦点/红字为 2，其余 1）
    _full: str = field(default="", repr=False)  # 媒体快讯全文，仅用于判重


@dataclass
class Fetched:
    """一次抓取的结果。分页源会返回多个。"""

    url: str
    status: int
    content: bytes
    ext: str = "html"


def clean(text: str | None) -> str:
    return " ".join((text or "").split())


def date_from_url(url: str) -> str | None:
    m = DATE_IN_URL.search(url or "")
    if not m:
        return None
    y, mo, d = m.groups()
    if 1 <= int(mo) <= 12 and 1 <= int(d) <= 31:
        return f"{y}-{mo}-{d}"
    return None


def date_from_text(text: str) -> str | None:
    m = DATE_TEXT.search(text or "")
    if not m:
        return None
    y, mo, d = m.groups()
    return f"{y}-{int(mo):02d}-{int(d):02d}"


class Source:
    """适配器基类。子类只需实现 parse()。"""

    id: str = ""
    name: str = ""
    group: str = ""
    url: str = ""
    kind: str = "html"  # html | json

    def parse(self, text: str) -> list[Link]:  # pragma: no cover - 抽象
        raise NotImplementedError

    # --- 抓取：默认一次 GET；分页源覆盖它 ---
    def fetch(self, client) -> list[Fetched]:
        resp = client.get(self.url)
        return [Fetched(str(resp.url), resp.status_code, resp.content,
                        "json" if self.kind == "json" else "html")]

    def parse_pages(self, pages: list[str]) -> list[Link]:
        return self.parse(pages[0]) if pages else []

    # --- 工具 ---
    def _near_date(self, node, hops: int = 3) -> str | None:
        """向上找几层，从兄弟文本里捞日期。"""
        cur = node
        for _ in range(hops):
            cur = cur.getparent()
            if cur is None:
                break
            found = date_from_text(cur.text_content())
            if found:
                return found
        return None

    def _link(self, title: str, href: str, published: str | None = None) -> Link:
        return Link(
            source_id=self.id,
            group=self.group,
            title=clean(title),
            url=urljoin(self.url, href),
            published_at=published or date_from_url(href) or date_from_url(urljoin(self.url, href)),
        )


class GovZuixin(Source):
    """政府网「最新政策」—— 静态 JSON，最省事的主力源。"""

    id = "gov_zuixin"
    name = "中国政府网·最新政策"
    group = "国务院"
    url = "https://www.gov.cn/zhengce/zuixin/ZUIXINZHENGCE.json"
    kind = "json"

    def parse(self, text: str) -> list[Link]:
        data = json.loads(text)
        out: list[Link] = []
        for it in data if isinstance(data, list) else []:
            title = clean(it.get("TITLE"))
            href = (it.get("URL") or "").strip()
            if not title or not href:
                continue
            published = clean(it.get("DOCRELPUBTIME")) or date_from_url(href)
            out.append(Link(self.id, self.group, title, href, published))
        return out


class MofPolicy(Source):
    """财政部·政策发布 —— 静态列表页，日期在链接后面的文本里。"""

    id = "mof_policy"
    name = "财政部·政策发布"
    group = "部委"
    url = "http://www.mof.gov.cn/zhengwuxinxi/zhengcefabu/"

    def parse(self, text: str) -> list[Link]:
        doc = LH.fromstring(text)
        out: list[Link] = []
        for a in doc.iter("a"):
            title = clean(a.text_content())
            href = (a.get("href") or "").strip()
            if len(title) < 10 or not href or href.startswith(("#", "javascript")):
                continue
            if not href.endswith((".htm", ".html")):
                continue
            published = date_from_url(href) or self._near_date(a)
            out.append(self._link(title, href, published))
        return out


class PbcOmo(Source):
    """央行·公开市场业务公告 —— 老 CMS，条目 URL 含 20 位时间戳。"""

    id = "pbc_omo"
    name = "中国人民银行·公开市场公告"
    group = "部委"
    url = "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125469/index.html"
    ITEM = re.compile(r"/125469/\d{8,}/index\.html$")

    def parse(self, text: str) -> list[Link]:
        doc = LH.fromstring(text)
        out: list[Link] = []
        for a in doc.iter("a"):
            href = (a.get("href") or "").strip()
            if not self.ITEM.search(href):
                continue
            title = clean(a.text_content())
            if len(title) < 6:
                continue
            out.append(self._link(title, href))
        return out


class NdrcRules(Source):
    """发改委·法规发布 —— 原入口是 JS 跳转，这里直接命中目标目录。"""

    id = "ndrc_rules"
    name = "国家发改委·法规发布"
    group = "部委"
    url = "https://www.ndrc.gov.cn/xxgk/zcfb/fzggwl/"
    ITEM = re.compile(r"t20\d{6}_\d+\.html$")

    def parse(self, text: str) -> list[Link]:
        doc = LH.fromstring(text)
        out: list[Link] = []
        for a in doc.iter("a"):
            href = (a.get("href") or "").strip()
            if not self.ITEM.search(href):
                continue
            title = clean(a.text_content())
            if len(title) < 6:
                continue
            # 标题里常带"2026年第49号令"，捞出来当文号
            m = re.search(r"20\d{2}年第\d+号令?", title)
            link = self._link(title, href)
            link.doc_no = m.group(0) if m else None
            out.append(link)
        return out


GENERIC_DATE = re.compile(r"20\d{2}\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})")


class GenericList(Source):
    """通用列表源：靠"链接文本 + 邻近日期"识别条目，不写站点选择器。

    导航链接通常没有日期，条目链接有——用日期当过滤器，比逐站维护
    CSS 选择器更耐改版。代价是可能漏掉不带日期的条目，可以接受。
    """

    kind = "html"

    def __init__(self, id: str, name: str, group: str, url: str,  # noqa: A002
                 require: tuple[str, ...] = ()):
        self.id, self.name, self.group, self.url = id, name, group, url
        self.require = require

    @staticmethod
    def _near_date(node, hops: int = 3) -> str | None:
        cur = node
        for _ in range(hops):
            cur = cur.getparent()
            if cur is None:
                break
            m = GENERIC_DATE.search(clean(cur.text_content()))
            if not m:
                continue
            month, day = int(m.group(1)), int(m.group(2))
            if not (1 <= month <= 12 and 1 <= day <= 31):
                continue
            year = re.search(r"20\d{2}", m.group(0))
            if year:
                return f"{year.group(0)}-{month:02d}-{day:02d}"
        return None

    def parse(self, text: str) -> list[Link]:
        doc = LH.fromstring(text)
        seen: set[str] = set()
        out: list[Link] = []
        for a in doc.iter("a"):
            title = clean(a.text_content())
            href = (a.get("href") or "").strip()
            if len(title) < 8 or not href or href.startswith(("#", "javascript")):
                continue
            if self.require and not any(w in title for w in self.require):
                continue
            published = self._near_date(a) or date_from_url(href)
            if not published:
                continue
            url = urljoin(self.url, href)
            if url in seen:
                continue
            seen.add(url)
            out.append(Link(self.id, self.group, title, url, published))
        return out


# 新闻类栏目里混着大量会见、签约、内部会议；只有带这些词才可能是政策
POLICY_WORDS = ("通知", "意见", "办法", "规定", "条例", "规划", "方案", "批复",
                "公告", "决定", "细则", "指引", "规则", "政策", "试点", "措施",
                "标准", "修订")

WSCN_API = "https://api-one-wscn.awtmt.com/apiv1/content/lives"
SINA_API = "https://zhibo.sina.com.cn/api/zhibo/feed"
CLS_API = "https://www.cls.cn/v1/roll/get_roll_list"
CLS_LEVEL_IMPORTANCE = {"A": 3, "B": 2, "C": 1}


def _cls_sign(params: dict[str, str]) -> str:
    """财联社 web API 签名：md5(sha1(按参数名升序拼接的 query string))。"""
    qs = "&".join(f"{k}={v}" for k, v in sorted(params.items()))
    sha1_hex = hashlib.sha1(qs.encode("utf-8")).hexdigest()
    return hashlib.md5(sha1_hex.encode("utf-8")).hexdigest()

# 媒体快讯里"政策"的判据：机构词 + 动作词，两个都要命中，且只看开头一段
ORG_WORDS = ("国务院", "国常会", "部委", "央行", "人民银行", "证监会", "财政部",
             "发改委", "工信部", "商务部", "税务总局", "金融监管总局", "住建部",
             "市场监管总局", "外汇局", "统计局", "能源局", "医保局", "药监局",
             "网信办", "数据局", "政治局", "中央经济工作会议", "全国人大常委会",
             "中办", "国办")
ACT_WORDS = ("印发", "发布", "出台", "公布", "通知", "决定", "公告", "批复",
             "答记者问", "降准", "降息", "下调", "上调", "调整", "实施",
             "关税", "征税", "补贴", "试点", "管制", "清单", "征求意见")

# 海外重大宏观/贸易关税政策（优先于 FOREIGN 过滤放行）
OVERSEAS_MACRO_ORGS = ("美联储", "鲍威尔", "FOMC", "美国商务部", "美国贸易代表",
                       "美国财政部", "白宫", "特朗普", "欧洲央行", "日本央行")
OVERSEAS_POLICY_WORDS = ("利率", "降息", "加息", "缩表", "点阵图", "关税",
                         "出口管制", "实体清单", "制裁", "反制", "贸易协定",
                         "301", "芯片禁令", "半导体")

# 媒体流里最常见的噪音：公司公告、行情速览、日历条目、外事会见、境外消息
NEG_WORDS = ("公告，", "收到中国证监会", "指数", "涨停", "跌停", "收评", "午评",
             "盘前", "盘后", "中期选举", "PMI终值", "股价", "①", "②", "③",
             "会见", "会谈", "签署", "出席", "致辞", "峰会", "座谈",
             "期货：", "证券：", "研报", "高新技术企业", "全资子公司",
             "控股股东", "彩票销售", "休市安排", "典型案例", "委员长会议")
FOREIGN = ("美国", "日本", "欧盟", "巴西", "印度", "英国", "德国", "法国",
           "俄罗斯", "韩国", "澳大利亚")
LEAD_CHARS = 160


def is_policy_flash(text: str) -> bool:
    """媒体快讯是否属于关注政策动态：国内机构+动作，或海外重大宏观/关税贸易政策。"""
    lead = text[:LEAD_CHARS]
    if any(w in lead for w in NEG_WORDS):
        return False
    if (any(w in lead for w in OVERSEAS_MACRO_ORGS)
            and any(w in lead for w in OVERSEAS_POLICY_WORDS)):
        return True
    if any(lead.startswith(w) for w in FOREIGN):
        return False
    return (any(w in lead for w in ORG_WORDS)
            and any(w in lead for w in ACT_WORDS))


def is_repeat_title(title: str, accepted: list[Link], threshold: float = 0.9) -> bool:
    for prev in accepted[-60:]:
        if difflib.SequenceMatcher(None, title, prev.title).ratio() > threshold:
            return True
    return False


WSCN_CHANNEL_LABELS = {
    "a-stock-channel": "A股",
    "hk-stock-channel": "港股",
    "us-stock-channel": "美股",
    "bond-channel": "债市",
    "forex-channel": "外汇",
    "commodity-channel": "商品",
    "oil-channel": "原油",
    "gold-channel": "黄金",
}

SINA_KEEP_TAGS = frozenset({"宏观", "央行", "行业"})
SINA_NOISE_TAGS = frozenset({"公司", "观点", "市场", "数据"})

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def _strip_html(text: str) -> str:
    return clean(_HTML_TAG_RE.sub(" ", text or ""))


class WscnLive(Source):
    """华尔街见闻·全球直播。

    媒体的定位是"发现器"：它比官网快，但常常只有一句话、没有原文。
    所以这类条目 trust=media，永远不进 S 级——S 级必须能引官方原文。
    """

    id = "wscn_live"
    name = "华尔街见闻·直播"
    group = "媒体"
    url = WSCN_API
    kind = "json"
    CHANNEL = "global-channel"
    MAX_PAGES = 10
    LOOKBACK_HOURS = 26

    def fetch(self, client) -> list[Fetched]:
        out: list[Fetched] = []
        cursor = None
        for _ in range(self.MAX_PAGES):
            params = {"channel": self.CHANNEL, "limit": 100}
            if cursor:
                params["cursor"] = cursor
            resp = client.get(self.url, params=params)
            out.append(Fetched(str(resp.url), resp.status_code, resp.content, "json"))
            try:
                data = resp.json()["data"]
            except (ValueError, KeyError):
                break
            items = data.get("items") or []
            if not items:
                break
            oldest = min(int(i.get("display_time") or 0) for i in items)
            if time.time() - oldest > self.LOOKBACK_HOURS * 3600:
                break
            cursor = data.get("next_cursor")
            if not cursor:
                break
        return out

    @staticmethod
    def _is_policy(text: str) -> bool:
        return is_policy_flash(text)

    def _is_repeat(self, body: str, accepted: list[Link]) -> bool:
        """同一件事会被拆成多条快讯连着推，按标题相似度去重。"""
        return is_repeat_title(self._title(body), accepted)

    def parse_pages(self, pages: list[str]) -> list[Link]:
        seen: set = set()
        out: list[Link] = []
        for text in pages:
            try:
                data = json.loads(text)["data"]
            except (ValueError, KeyError):
                continue
            for it in data.get("items") or []:
                item_id = it.get("id")
                if item_id in seen:
                    continue
                seen.add(item_id)
                if it.get("is_calendar"):
                    continue
                body = clean(it.get("content_text") or it.get("content") or "")
                raw_title = clean(it.get("title") or "")
                if len(body) < 12 and len(raw_title) < 6:
                    continue
                if not self._is_policy(f"{raw_title} {body}" if raw_title else body):
                    continue
                title = raw_title if len(raw_title) >= 4 else self._title(body)
                if is_repeat_title(title, out):
                    continue
                more = _strip_html(it.get("content_more") or "")
                full_body = f"{body}\n{more}" if (more and more not in body) else body
                ch_labels: list[str] = []
                for ch in it.get("channels") or []:
                    lbl = WSCN_CHANNEL_LABELS.get(ch)
                    if lbl and lbl not in ch_labels:
                        ch_labels.append(lbl)
                try:
                    score_val = int(it.get("score") or 0)
                except (TypeError, ValueError):
                    score_val = 0
                ts = int(it.get("display_time") or 0)
                link = Link(
                    source_id=self.id, group=self.group,
                    title=title,
                    url=it.get("uri") or f"https://wallstreetcn.com/livenews/{item_id}",
                    published_at=(datetime.fromtimestamp(ts).strftime("%Y-%m-%d")
                                  if ts else None),
                    trust="media",
                    source_tags=",".join(ch_labels[:3]),
                    importance=score_val,
                )
                link._full = full_body  # 用于判重与 LLM 上下文
                out.append(link)
        return out

    def _title(self, body: str) -> str:
        """取快讯第一句做标题。不截断——截断会让 A 级列表变成半句话。"""
        first = re.split(r"[。；\n]", body)[0].strip()
        return first or body.strip()


_SINA_BRACKET = re.compile(r"^【([^】]{4,80})】")


class SinaLive(Source):
    """新浪财经 7x24 快讯。同样是媒体发现器，trust=media。"""

    id = "sina_live"
    name = "新浪财经·7x24"
    group = "媒体"
    url = SINA_API
    kind = "json"
    MAX_PAGES = 10
    PAGE_SIZE = 50
    LOOKBACK_HOURS = 26

    def fetch(self, client) -> list[Fetched]:
        out: list[Fetched] = []
        for page in range(1, self.MAX_PAGES + 1):
            params = {
                "page": page, "page_size": self.PAGE_SIZE,
                "zhibo_id": 152, "tag_id": 0, "dire": "f", "dpc": 1,
            }
            resp = client.get(self.url, params=params)
            out.append(Fetched(str(resp.url), resp.status_code, resp.content, "json"))
            try:
                items = resp.json()["result"]["data"]["feed"]["list"]
            except (ValueError, KeyError, TypeError):
                break
            if not items:
                break
            times = []
            for it in items:
                ct = (it.get("create_time") or "").strip()
                if len(ct) >= 19:
                    try:
                        times.append(datetime.strptime(ct[:19], "%Y-%m-%d %H:%M:%S").timestamp())
                    except ValueError:
                        pass
            if times and time.time() - min(times) > self.LOOKBACK_HOURS * 3600:
                break
        return out

    def _title(self, body: str) -> str:
        m = _SINA_BRACKET.match(body)
        if m:
            return m.group(1).strip()
        first = re.split(r"[。；\n]", body)[0].strip()
        return first or body.strip()

    def parse_pages(self, pages: list[str]) -> list[Link]:
        seen: set = set()
        out: list[Link] = []
        for text in pages:
            try:
                items = json.loads(text)["result"]["data"]["feed"]["list"]
            except (ValueError, KeyError, TypeError):
                continue
            for it in items or []:
                item_id = it.get("id")
                if item_id in seen:
                    continue
                seen.add(item_id)
                tag_names = [
                    clean(t.get("name"))
                    for t in (it.get("tag") or [])
                    if isinstance(t, dict) and clean(t.get("name"))
                ]
                tag_set = set(tag_names)
                if tag_names and (tag_set & SINA_NOISE_TAGS) and not (tag_set & SINA_KEEP_TAGS):
                    continue
                ext_obj: dict = {}
                raw_ext = it.get("ext")
                if isinstance(raw_ext, str) and raw_ext.strip():
                    try:
                        parsed_ext = json.loads(raw_ext)
                        if isinstance(parsed_ext, dict):
                            ext_obj = parsed_ext
                    except (ValueError, TypeError):
                        ext_obj = {}
                if ext_obj.get("needCalender"):
                    continue
                body = clean(it.get("rich_text") or "")
                if len(body) < 12 or not is_policy_flash(body):
                    continue
                title = self._title(body)
                if is_repeat_title(title, out):
                    continue
                ct = (it.get("create_time") or "").strip()
                pub = ct[:10] if len(ct) >= 10 and ct[4] == "-" else None
                url = (
                    (it.get("docurl") or "").strip()
                    or str(ext_obj.get("docurl") or "").strip()
                    or f"https://finance.sina.com.cn/7x24/?id={item_id}"
                )
                try:
                    item_type = int(it.get("type") or 0)
                except (TypeError, ValueError):
                    item_type = 0
                importance = 2 if ("焦点" in tag_set or item_type == 1) else 1
                link = Link(
                    source_id=self.id, group=self.group,
                    title=title, url=url, published_at=pub, trust="media",
                    source_tags=",".join(tag_names[:4]),
                    importance=importance,
                )
                link._full = body
                out.append(link)
        return out


class ClsLive(Source):
    """财联社·电报 7x24 快讯。同样是媒体发现器，trust=media。"""

    id = "cls_live"
    name = "财联社·电报"
    group = "媒体"
    url = CLS_API
    kind = "json"
    MAX_PAGES = 10
    PAGE_SIZE = 50
    LOOKBACK_HOURS = 26

    def fetch(self, client) -> list[Fetched]:
        out: list[Fetched] = []
        last_time: int | None = None
        for _ in range(self.MAX_PAGES):
            params = {
                "app": "CailianpressWeb",
                "os": "web",
                "rn": str(self.PAGE_SIZE),
                "sv": "8.4.6",
            }
            if last_time is not None:
                params["last_time"] = str(last_time)
                params["refresh_type"] = "1"
            params["sign"] = _cls_sign(params)
            resp = client.get(
                self.url,
                params=params,
                headers={"Referer": "https://www.cls.cn/telegraph"},
            )
            out.append(Fetched(str(resp.url), resp.status_code, resp.content, "json"))
            try:
                items = resp.json()["data"]["roll_data"]
            except (ValueError, KeyError, TypeError):
                break
            if not items:
                break
            times = []
            for it in items:
                try:
                    ts = int(it.get("ctime") or 0)
                except (TypeError, ValueError):
                    ts = 0
                if ts > 0:
                    times.append(ts)
            if not times:
                break
            oldest = min(times)
            if time.time() - oldest > self.LOOKBACK_HOURS * 3600 or oldest == last_time:
                break
            last_time = oldest
        return out

    def _title(self, body: str) -> str:
        m = _SINA_BRACKET.match(body)
        if m:
            return m.group(1).strip()
        first = re.split(r"[。；\n]", body)[0].strip()
        return first or body.strip()

    def parse_pages(self, pages: list[str]) -> list[Link]:
        seen: set = set()
        out: list[Link] = []
        for text in pages:
            try:
                items = json.loads(text)["data"]["roll_data"]
            except (ValueError, KeyError, TypeError):
                continue
            for it in items or []:
                item_id = it.get("id")
                if item_id in seen:
                    continue
                seen.add(item_id)
                cal = it.get("invest_calendar")
                is_cal = (
                    bool(cal.get("id") or cal.get("data_id"))
                    if isinstance(cal, dict)
                    else bool(cal)
                )
                if it.get("is_ad") or it.get("is_fad") or is_cal:
                    continue
                raw_title = _strip_html(it.get("title") or "")
                body = _strip_html(it.get("content") or it.get("brief") or "")
                if len(body) < 12 and len(raw_title) < 6:
                    continue
                probe = f"{raw_title} {body}" if raw_title else body
                if not is_policy_flash(probe):
                    continue
                title = raw_title if len(raw_title) >= 4 else self._title(body)
                if is_repeat_title(title, out):
                    continue
                tags: list[str] = []
                for s in it.get("subjects") or []:
                    if not isinstance(s, dict):
                        continue
                    name = clean(s.get("subject_name"))
                    if name and name not in tags:
                        tags.append(name)
                importance = CLS_LEVEL_IMPORTANCE.get(
                    str(it.get("level") or "").upper(), 1
                )
                try:
                    ts = int(it.get("ctime") or 0)
                except (TypeError, ValueError):
                    ts = 0
                pub = datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts > 0 else None
                url = (
                    f"https://www.cls.cn/detail/{item_id}"
                    if item_id
                    else (it.get("shareurl") or "").strip()
                )
                link = Link(
                    source_id=self.id,
                    group=self.group,
                    title=title,
                    url=url,
                    published_at=pub,
                    trust="media",
                    source_tags=",".join(tags[:4]),
                    importance=importance,
                )
                link._full = body or raw_title
                out.append(link)
        return out


SOURCES: list[Source] = [
    # 仅保留媒体源：覆盖面广（国务院/央行/财政部/发改委/证监会/商务部等），
    # 时效性高于官网；S 级条目的官方全文由后续按需搜索补全。
    WscnLive(),
    SinaLive(),
    ClsLive(),
]
