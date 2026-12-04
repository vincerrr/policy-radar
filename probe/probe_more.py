# -*- coding: utf-8 -*-
"""补探：国务院常务会议、部委新闻发布等高价值栏目。"""
from __future__ import annotations

import re
import sys
import time

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}

TARGETS = [
    ("国务院常务会议", "https://www.gov.cn/guowuyuan/gwycwhy/"),
    ("国务院 最新会议", "https://www.gov.cn/guowuyuan/"),
    ("发改委 新闻发布", "https://www.ndrc.gov.cn/xwdt/xwfb/"),
    ("财政部 财政新闻", "http://www.mof.gov.cn/zhengwuxinxi/caizhengxinwen/"),
    ("央行 货币政策司", "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/index.html"),
    ("金融监管总局", "https://www.nfra.gov.cn/cn/view/pages/ItemList.html?itemPId=923&itemId=925"),
    ("新华社 受权发布", "http://www.news.cn/politics/"),
    ("税务总局 政策文件", "https://www.chinatax.gov.cn/chinatax/n810341/n810755/index.html"),
]


def decode(b: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", errors="replace")


def items_of(content: bytes) -> list[tuple[str, str]]:
    doc = LH.fromstring(content)
    out = []
    for a in doc.iter("a"):
        t = " ".join(a.text_content().split())
        href = a.get("href") or ""
        if len(t) < 8 or not href or href.startswith(("#", "javascript")):
            continue
        if re.search(r"(20\d{6}|t20\d{6}|/\d{6}/|content_|\.s?html?$)", href):
            out.append((t, href))
    return out


for name, url in TARGETS:
    t0 = time.time()
    try:
        with httpx.Client(follow_redirects=True, timeout=20, headers=HEADERS) as c:
            r = c.get(url)
        res = items_of(r.content)
        ms = int((time.time() - t0) * 1000)
        print(f"[{len(res):>3}条] {name:<16} {r.status_code} {len(r.content):>7}B {ms:>5}ms  "
              f"{(res[0][0][:38] if res else '(无)')}")
    except Exception as e:  # noqa: BLE001
        print(f"[失败] {name:<16} {type(e).__name__}: {str(e)[:50]}")
    time.sleep(0.5)
