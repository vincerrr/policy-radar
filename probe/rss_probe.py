# -*- coding: utf-8 -*-
"""探测候选订阅源：哪些还能用 RSS，哪些只能抓 HTML。

判定逻辑：
- 响应是 XML 且有 <item> → RSS 可用
- 响应是 HTML 且有带日期的条目链接 → 可抓，但要写适配器
- 其余 → 不可用
"""
from __future__ import annotations

import re
import sys
import time

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept": "application/rss+xml,application/xml,"
                                     "text/html;q=0.9,*/*;q=0.8"}

CANDIDATES = [
    # --- RSS 候选 ---
    ("rss", "美联储（对照，已知可用）", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("rss", "新华网 RSS 索引", "http://www.news.cn/rss/"),
    ("rss", "人民网 时政 RSS", "http://www.people.com.cn/rss/politics.xml"),
    ("rss", "36氪", "https://36kr.com/feed"),
    ("rss", "华尔街见闻", "https://wallstreetcn.com/rss.xml"),
    ("rss", "虎嗅", "https://www.huxiu.com/rss/0.xml"),
    ("rss", "新浪财经 滚动", "http://rss.sina.com.cn/roll/finance/hot_roll.xml"),
    ("rss", "RSSHub 政府网最新政策", "https://rsshub.app/gov/zhengce/zuixin"),
    ("rss", "RSSHub 财政部", "https://rsshub.app/gov/mof/caizhengbu"),
    # --- HTML 候选（对比） ---
    ("html", "国家统计局 最新发布", "https://www.stats.gov.cn/sj/zxfb/"),
    ("html", "证监会 证监会要闻", "http://www.csrc.gov.cn/csrc/c100028/common_list.shtml"),
    ("html", "上交所 本所新闻", "https://www.sse.com.cn/aboutus/mediacenter/hotandd/"),
    ("html", "深交所 新闻", "https://www.szse.cn/aboutus/trends/news/"),
    ("html", "央行 新闻发布", "https://www.pbc.gov.cn/goutongjiaoliu/113456/113469/index.html"),
    ("html", "国务院 政策文件库检索", "https://sousuo.www.gov.cn/search-gov/data?t=zhengcelibrary&q=%E9%99%8D%E5%87%86&p=1&n=5"),
]

DATE = re.compile(r"20\d{2}[-/年]\d{1,2}[-/月]\d{1,2}")


def decode(b: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", errors="replace")


def judge_rss(content: bytes) -> tuple[str, str, int]:
    # 注意：带 encoding 声明的 XML 必须喂 bytes，喂 str 会抛 ValueError
    doc = LH.fromstring(content)
    items = doc.xpath("//item") or doc.xpath("//entry")
    if not items:
        return "no-items", "", 0
    title = " ".join((items[0].findtext("title") or "").split())[:40]
    return "rss", title, len(items)


def judge_html(content: bytes) -> tuple[str, str, int]:
    doc = LH.fromstring(content)
    hits = []
    for a in doc.iter("a"):
        t = " ".join(a.text_content().split())
        href = a.get("href") or ""
        if len(t) < 8 or not href or href.startswith(("#", "javascript")):
            continue
        # 条目链接通常带日期或 .htm/.shtml
        if re.search(r"(20\d{6}|t20\d{6}|/\d{6}/|content_|\.s?html?$)", href):
            hits.append(t)
    return ("html", hits[0][:40] if hits else "", len(hits))


def main() -> None:
    for kind, name, url in CANDIDATES:
        t0 = time.time()
        try:
            with httpx.Client(follow_redirects=True, timeout=20,
                              headers=HEADERS) as c:
                r = c.get(url)
            text = decode(r.content)
            ctype = (r.headers.get("content-type") or "").split(";")[0]
            if kind == "rss":
                got, sample, n = judge_rss(r.content)
            else:
                got, sample, n = judge_html(r.content)
            flag = {"rss": "RSS ", "html": "HTML", "no-items": "空  "}.get(got, "?   ")
            print(f"[{flag}] {name:<22} {r.status_code} {len(r.content):>7}B "
                  f"{n:>3}条 {int((time.time()-t0)*1000):>5}ms  {sample}")
            if got == "no-items":
                head = " ".join(text.split())[:90]
                print(f"        开头: {head}")
        except Exception as e:  # noqa: BLE001
            print(f"[失败] {name:<22} {type(e).__name__}: {str(e)[:60]}")
        time.sleep(0.5)


if __name__ == "__main__":
    main()
