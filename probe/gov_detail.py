# -*- coding: utf-8 -*-
"""查清政府网 content_*.htm 到底把正文放在哪，并测试旧的 URL 形态。"""
from __future__ import annotations

import re
import sys

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

TITLE = "中办国办关于推动科技创新和产业创新深度融合的意见"
URLS = [
    "https://www.gov.cn/zhengce/202610/content_7083930.htm",
    "https://www.gov.cn/zhengce/content/2026-10/21/content_7083930.htm",
]


def decode(b: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", errors="replace")


with httpx.Client(follow_redirects=True, timeout=30,
                  headers={"User-Agent": UA}) as c:
    for url in URLS:
        print("=" * 76)
        print(url)
        try:
            r = c.get(url)
            t = decode(r.content)
            doc = LH.fromstring(t)
            body_len = len(" ".join(doc.text_content().split()))
            print(f"  HTTP {r.status_code}  final={r.url}")
            print(f"  bytes={len(r.content)}  全文字数={body_len}  标题命中={TITLE[:10] in t}")
            ids = [f"{el.tag}#{el.get('id')}.{(el.get('class') or '')[:20]}"
                   for el in doc.iter("div")
                   if re.search(r"content|zoom|article|detail", (el.get("id") or "") +
                                (el.get("class") or ""), re.I)]
            print("  可疑容器:", sorted(set(ids))[:8] or "无")
            scripts = [s for s in doc.xpath("//script/@src")]
            print("  script:", scripts[:6])
            for kw in ("UCAP", "pages_content", "TRS_Editor", "iframe", ".json"):
                if kw in t:
                    print(f"  含 {kw}: {t.count(kw)} 次")
        except Exception as e:  # noqa: BLE001
            print("  ERR", type(e).__name__, e)
