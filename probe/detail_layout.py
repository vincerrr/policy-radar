# -*- coding: utf-8 -*-
"""探测四个源的详情页结构：正文到底装在哪个容器里。"""
from __future__ import annotations

import sqlite3
import sys

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def decode(content: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


conn = sqlite3.connect("data/policy.db")
conn.row_factory = sqlite3.Row
samples = conn.execute(
    "select source_id, title, url from news_items group by source_id"
).fetchall()

with httpx.Client(follow_redirects=True, timeout=30,
                  headers={"User-Agent": UA}) as c:
    for row in samples:
        print("=" * 76)
        print(row["source_id"], "|", row["title"][:40])
        print(row["url"])
        try:
            r = c.get(row["url"])
            text = decode(r.content)
            doc = LH.fromstring(text)
            total = len(" ".join(doc.text_content().split()))
            print(f"  HTTP {r.status_code}  bytes={len(r.content)}  全文长度={total}")

            # 候选容器：按文本长度排序
            cands = []
            for el in doc.iter("div", "article", "td", "section"):
                t = " ".join(el.text_content().split())
                if len(t) < 120:
                    continue
                cands.append((len(t), el.tag, el.get("id") or "", el.get("class") or ""))
            cands.sort(reverse=True)
            seen = set()
            for length, tag, eid, cls in cands[:6]:
                key = (eid, cls)
                if key in seen:
                    continue
                seen.add(key)
                print(f"  {length:>6}  <{tag} id='{eid}' class='{cls[:40]}'>")
            if cands:
                biggest = None
                for el in doc.iter("div", "article", "td", "section"):
                    t = " ".join(el.text_content().split())
                    if len(t) == cands[0][0]:
                        biggest = el
                        break
                if biggest is not None:
                    print("  正文开头:", " ".join(biggest.text_content().split())[:120])
        except Exception as e:  # noqa: BLE001
            print("  ERR", type(e).__name__, e)
