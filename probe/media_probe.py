# -*- coding: utf-8 -*-
"""探测媒体快讯的公开接口：能不能直接拿到结构化列表。"""
from __future__ import annotations

import json
import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

CANDIDATES = [
    ("华尔街见闻 · 全球直播",
     "https://api-one.wallstcn.com/apiv1/content/lives?channel=global-channel&limit=20"),
    ("华尔街见闻 · A股直播",
     "https://api-one.wallstcn.com/apiv1/content/lives?channel=a-stock-channel&limit=20"),
    ("新浪财经 7x24",
     "https://zhibo.sina.com.cn/api/zhibo/feed?page=1&page_size=20&zhibo_id=152&tag_id=0&dire=f&dpc=1"),
    ("财联社电报",
     "https://www.cls.cn/nodeapi/telegraphList?app=CailianpressWeb&os=web&sv=8.4.6"),
    ("东方财富 快讯页",
     "https://kuaixun.eastmoney.com/"),
]

with httpx.Client(follow_redirects=True, timeout=20,
                  headers={"User-Agent": UA,
                           "Referer": "https://wallstreetcn.com/"}) as c:
    for name, url in CANDIDATES:
        try:
            r = c.get(url)
            head = r.text[:120].replace("\n", " ")
            print("=" * 74)
            print(f"{name}  HTTP {r.status_code}  {len(r.content)}B")
            print(f"  开头: {head}")
            try:
                data = r.json()
            except json.JSONDecodeError:
                continue
            print(f"  顶层 keys: {list(data.keys())[:8]}")
            # 找列表
            found = None
            for k, v in (data.get("data") or {}).items() if isinstance(data.get("data"), dict) else []:
                if isinstance(v, list) and v:
                    found = (k, v)
                    break
            if not found:
                for k, v in data.items():
                    if isinstance(v, list) and v and isinstance(v[0], dict):
                        found = (k, v)
                        break
            if found:
                k, lst = found
                print(f"  列表字段={k} 条数={len(lst)}")
                print(f"  单条字段={list(lst[0].keys())[:14]}")
                for it in lst[:3]:
                    text = it.get("content_text") or it.get("content") or it.get("title") or ""
                    t = it.get("display_time") or it.get("create_time") or it.get("showtime") or ""
                    print(f"    · {str(t)[:20]} {str(text)[:60]}")
        except Exception as e:  # noqa: BLE001
            print("=" * 74)
            print(f"{name}  失败: {type(e).__name__}: {str(e)[:60]}")
