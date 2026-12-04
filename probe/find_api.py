# -*- coding: utf-8 -*-
"""从前端 JS 里挖出政府网政策文件库真正调用的接口地址。"""
from __future__ import annotations

import re
import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

PATTERNS = [
    r"""["']([^"']*(?:search-gov|/data|/api/|zcwjk)[^"']*)["']""",
    r"""(https?://[^"'\s]{10,120})""",
]

with httpx.Client(follow_redirects=True, timeout=30,
                  headers={"User-Agent": UA}) as c:
    print("--- app.js ---")
    try:
        js = c.get("https://sousuo.www.gov.cn/zcwjk/js/app.46949c63.js").text
        print("bytes =", len(js))
        for pat in PATTERNS:
            hits = sorted(set(re.findall(pat, js)))
            shown = [h for h in hits if any(k in h for k in ("data", "api", "search", "zcwjk"))]
            for h in shown[:20]:
                print("  ", h[:130])
            print("  --")
    except Exception as e:  # noqa: BLE001
        print("ERR", e)

    print("\n--- zuixin 内联脚本 ---")
    try:
        h = c.get("https://www.gov.cn/zhengce/zuixin/").text
        for m in re.finditer(r"""(?:url|ajax)\s*[:=(]\s*["']([^"']+)["']""", h):
            print("  url:", m.group(1)[:120])
        for m in re.finditer(r"""([\w/.\-]+\.json)""", h):
            print("  json:", m.group(1)[:120])
        # 找出可能的列表容器 id
        for m in re.finditer(r"""<div[^>]+id=["']([^"']+)["']""", h):
            print("  div id:", m.group(1))
    except Exception as e:  # noqa: BLE001
        print("ERR", e)
