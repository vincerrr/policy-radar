# -*- coding: utf-8 -*-
"""通用列表解析：不依赖站点选择器，靠"链接文本 + 邻近日期"识别条目。

思路：导航链接通常没有日期，条目链接通常有。用日期做过滤器，
比给每个站写一套 CSS 选择器更耐改版。
"""
from __future__ import annotations

import re
import sys
from urllib.parse import urljoin

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

DATE = re.compile(r"20\d{2}\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})")
DATE_URL = re.compile(r"(20\d{2})(\d{2})(\d{2})")

TARGETS = [
    ("央行·新闻发布", "https://www.pbc.gov.cn/goutongjiaoliu/113456/113469/index.html"),
    ("发改委·新闻发布", "https://www.ndrc.gov.cn/xwdt/xwfb/"),
    ("财政部·财政新闻", "http://www.mof.gov.cn/zhengwuxinxi/caizhengxinwen/"),
    ("上交所·本所新闻", "https://www.sse.com.cn/aboutus/mediacenter/hotandd/"),
    ("统计局·最新发布", "https://www.stats.gov.cn/sj/zxfb/"),
]


def clean(s: str) -> str:
    return " ".join((s or "").split())


def norm_date(s: str) -> str | None:
    m = DATE.search(s or "")
    if m:
        mo, d = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            y = re.search(r"20\d{2}", s).group(0)
            return f"{y}-{mo:02d}-{d:02d}"
    m = DATE_URL.search(s or "")
    if m:
        y, mo, d = m.group(1), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y}-{mo:02d}-{d:02d}"
    return None


def parse_list(content: bytes, base: str) -> list[tuple[str, str, str]]:
    doc = LH.fromstring(content)
    seen, out = set(), []
    for a in doc.iter("a"):
        title = clean(a.text_content())
        href = a.get("href") or ""
        if len(title) < 8 or not href or href.startswith(("#", "javascript")):
            continue
        published = None
        node = a
        for _ in range(3):
            node = node.getparent()
            if node is None:
                break
            published = norm_date(clean(node.text_content()))
            if published:
                break
        published = published or norm_date(href)
        if not published:
            continue
        url = urljoin(base, href)
        if url in seen:
            continue
        seen.add(url)
        out.append((title, url, published))
    return out


for name, url in TARGETS:
    try:
        with httpx.Client(follow_redirects=True, timeout=25,
                          headers={"User-Agent": UA}) as c:
            r = c.get(url)
        items = parse_list(r.content, url)
        latest = max((d for _t, _u, d in items), default="—")
        print(f"\n=== {name}  共 {len(items)} 条，最新 {latest}")
        for t, u, d in items[:4]:
            print(f"  {d}  {t[:44]}")
            print(f"        {u[:88]}")
    except Exception as e:  # noqa: BLE001
        print(f"\n=== {name} 失败: {type(e).__name__}: {e}")
