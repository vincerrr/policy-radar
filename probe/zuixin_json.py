# -*- coding: utf-8 -*-
"""验证政府网「最新政策」的静态 JSON 列表。"""
from __future__ import annotations

import json
import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

URL = "https://www.gov.cn/zhengce/zuixin/ZUIXINZHENGCE.json"

with httpx.Client(follow_redirects=True, timeout=30,
                  headers={"User-Agent": UA}) as c:
    r = c.get(URL)
    print("HTTP", r.status_code, len(r.content), "bytes", r.headers.get("content-type"))
    print("head:", r.text[:200].replace("\n", " "))
    try:
        d = json.loads(r.text)
    except Exception as e:  # noqa: BLE001
        print("非 JSON:", e)
        raise SystemExit(1)

    print("顶层类型:", type(d).__name__)
    if isinstance(d, dict):
        print("keys:", list(d.keys())[:10])
        for k, v in d.items():
            if isinstance(v, list) and v:
                d = v
                print(f"列表字段 = {k}, 长度 = {len(v)}")
                break
    if isinstance(d, list) and d:
        print("单条字段:", list(d[0].keys()))
        for it in d[:8]:
            print("  ·", json.dumps(it, ensure_ascii=False)[:220])
