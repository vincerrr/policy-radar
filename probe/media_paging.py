# -*- coding: utf-8 -*-
"""验证见闻直播接口能否按游标回溯，以及 24 小时需要翻几页。"""
from __future__ import annotations

import sys
from datetime import datetime

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

BASE = "https://api-one.wallstcn.com/apiv1/content/lives"
HEAD = {"User-Agent": UA}


def page(cursor: str | None, limit: int = 100) -> dict:
    params = {"channel": "global-channel", "limit": limit}
    if cursor:
        params["cursor"] = cursor
    return httpx.get(BASE, params=params, headers=HEAD, timeout=25).json()


first = page(None)
data = first["data"]
print("data keys:", list(data.keys()))
print("next_cursor:", data.get("next_cursor"))
items = data["items"]
print(f"第 1 页 {len(items)} 条，"
      f"{datetime.fromtimestamp(items[-1]['display_time']):%m-%d %H:%M} 最早")

cursor = data.get("next_cursor")
total = len(items)
pages = 1
while cursor and pages < 12:
    d = page(cursor)["data"]
    batch = d.get("items") or []
    if not batch:
        print("空页，停止")
        break
    total += len(batch)
    pages += 1
    oldest = datetime.fromtimestamp(batch[-1]["display_time"])
    print(f"第 {pages} 页 {len(batch)} 条，最早 {oldest:%m-%d %H:%M}")
    if (datetime.now() - oldest).total_seconds() > 26 * 3600:
        print("已回溯超过 26 小时，停止")
        break
    cursor = d.get("next_cursor")

print(f"\n共 {pages} 页 {total} 条")
