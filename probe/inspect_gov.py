# -*- coding: utf-8 -*-
"""摸清政府网政策文件库接口的真实结构，并测试能否取"最新"而非仅按关键词搜索。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "probe" / "gov_api_raw.json"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

BASE = "https://sousuo.www.gov.cn/search-gov/data"

CASES = [
    ("关键词=降准", {"t": "zhengcelibrary", "q": "降准", "p": 1, "n": 10}),
    ("空关键词", {"t": "zhengcelibrary", "q": "", "p": 1, "n": 10}),
    ("空关键词+按时间", {"t": "zhengcelibrary", "q": "", "p": 1, "n": 10, "sort": "time"}),
    ("空关键词+orderby", {"t": "zhengcelibrary", "q": "", "p": 1, "n": 10, "orderby": "pubtime"}),
]


def show(label: str, data: dict) -> None:
    print("=" * 70)
    print("用例:", label)
    sv = data.get("searchVO") or {}
    print("  code =", data.get("code"), "| searchVO keys =", list(sv.keys())[:14])
    for k in ("totalCount", "total", "count", "page", "pageSize", "pageCount"):
        if k in sv:
            print(f"  {k} = {sv[k]}")
    lst = None
    for k in ("listVO", "list", "dataList", "results", "catMap"):
        if isinstance(sv.get(k), list):
            lst = sv[k]
            print(f"  列表字段 = {k}, 长度 = {len(lst)}")
            break
    if lst:
        print("  单条字段 =", list(lst[0].keys()))
        for it in lst[:3]:
            title = it.get("title") or it.get("name") or ""
            url = it.get("url") or it.get("link") or ""
            date = it.get("pubtime") or it.get("publishTime") or it.get("time") or ""
            print(f"    - {str(title)[:50]}")
            print(f"      {str(date)[:30]} | {str(url)[:90]}")
    else:
        print("  (未找到列表字段，顶层片段:",
              json.dumps(list(sv.items())[:6], ensure_ascii=False)[:300], ")")


def main() -> None:
    with httpx.Client(follow_redirects=True, timeout=30) as c:
        for i, (label, params) in enumerate(CASES):
            try:
                r = c.get(BASE, params=params, headers={"User-Agent": UA})
                print(f"\n>>> {label}  HTTP {r.status_code}  {len(r.content)} bytes")
                data = r.json()
                show(label, data)
                if i == 0:
                    RAW.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                    print(f"  (原始响应已存 {RAW})")
            except Exception as e:  # noqa: BLE001
                print(f"\n>>> {label}  失败: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
