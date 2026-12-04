# -*- coding: utf-8 -*-
"""用"li 文本里含日期"反查真正的列表容器。"""
from __future__ import annotations

import re
import sys
from collections import Counter

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

TARGETS = [
    ("税务总局", "https://www.chinatax.gov.cn/chinatax/n810341/n810755/index.html"),
    ("证监会要闻", "http://www.csrc.gov.cn/csrc/c100028/common_list.shtml"),
    ("央行新闻发布", "https://www.pbc.gov.cn/goutongjiaoliu/113456/113469/index.html"),
]

DATE = re.compile(r"20\d{2}\s*[-/.年]\s*\d{1,2}\s*[-/.月]\s*\d{1,2}")


def desc(el) -> str:
    return f"{el.tag}#{el.get('id') or ''}.{(el.get('class') or '')[:28]}"


with httpx.Client(follow_redirects=True, timeout=25,
                  headers={"User-Agent": UA}) as c:
    for name, url in TARGETS:
        print("=" * 78)
        print(name)
        r = c.get(url)
        doc = LH.fromstring(r.content)

        parents: Counter = Counter()
        samples: dict[str, list] = {}
        for li in doc.iter("li"):
            txt = " ".join(li.text_content().split())
            if not DATE.search(txt):
                continue
            p = li.getparent()
            key = desc(p)
            parents[key] += 1
            samples.setdefault(key, [])
            if len(samples[key]) < 3:
                a = li.xpath(".//a")
                samples[key].append((txt[:50], (a[0].get("href") if a else "")[:60]))

        for key, n in parents.most_common(4):
            print(f"  [{n:>3} 项] {key}")
            for txt, href in samples[key]:
                print(f"        {txt}")
                print(f"        → {href}")

        # 直接找带 class=date 的元素，看日期格式
        dates = doc.xpath('//*[contains(@class,"date")]/text()')
        if dates:
            print(f"  class=date 样例: {[d.strip() for d in dates[:3] if d.strip()]}")
