# -*- coding: utf-8 -*-
"""验证：政府网政策文件库能否不带关键词直接按时间取最新，以及字段是否够用。"""
from __future__ import annotations

import json
import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
BASE = "https://sousuo.www.gov.cn/search-gov/data"
HEADERS = {"User-Agent": UA, "Referer": "https://www.gov.cn/zhengce/zhengcewenjianku/",
           "Accept": "application/json, text/javascript, */*; q=0.01"}


def get(c: httpx.Client, **params) -> dict:
    r = c.get(BASE, params=params, headers=HEADERS)
    return r.json()


def show(label: str, d: dict, limit: int = 5) -> None:
    lst = d.get("listVO") or []
    print(f"\n=== {label} === 条目={len(lst)}")
    if not lst:
        print("  无条目；顶层 keys:", list(d.keys()))
        return
    print("  单条全部字段:", list(lst[0].keys()))
    for it in lst[:limit]:
        print(f"  · {it.get('title','')[:44]}")
        print(f"    时间={it.get('pubtimeStr')} 文号={it.get('fwzh')} 单位={it.get('fwdw')} "
              f"theme={it.get('theme')} id={it.get('id')} code={it.get('code')}")
    print("  首条完整 JSON:")
    print("  " + json.dumps(lst[0], ensure_ascii=False)[:700])


def main() -> None:
    with httpx.Client(follow_redirects=True, timeout=30) as c:
        base = {"t": "zhengcelibrary", "q": "", "p": 1, "n": 15,
                "timetype": "timeqb", "sort": "pubtime", "sortType": "1",
                "searchfield": "quanwen"}
        show("空关键词 + 按发布时间倒序", get(c, **base))
        show("空关键词 + t=zhengcelibrary_bm", get(c, **{**base, "t": "zhengcelibrary_bm"}))
        show("空关键词 + t=zhengce", get(c, **{**base, "t": "zhengce"}))
        # 增量：限定时间窗
        show("限定 2026-10-01 之后", get(c, **{**base, "mintime": "2026-10-01",
                                              "maxtime": "2026-10-23",
                                              "timetype": "timezd"}))


if __name__ == "__main__":
    main()
