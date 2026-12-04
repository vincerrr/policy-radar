# -*- coding: utf-8 -*-
"""扫描政府网搜索接口的参数组合，找出能真正返回条目的那一组。"""
from __future__ import annotations

import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
BASE = "https://sousuo.www.gov.cn/search-gov/data"
REFER = "https://www.gov.cn/zhengce/zhengcewenjianku/"

BASE_P = {"t": "zhengcelibrary", "q": "降准", "p": 1, "n": 10,
          "timetype": "timeqb", "sort": "score", "sortType": "1",
          "searchfield": "quanwen"}

CASES = {
    "base": {},
    "+code": {"code": "17da70961a7"},
    "+tenant": {"tenantCode": "17d3647e400"},
    "+code+tenant": {"code": "17da70961a7", "tenantCode": "17d3647e400"},
    "t=zhengcelibrary_bm": {"t": "zhengcelibrary_bm"},
    "t=zhengce": {"t": "zhengce"},
    "t=gwyzcwjk": {"t": "gwyzcwjk"},
    "sort=pubtime": {"sort": "pubtime", "sortType": "1"},
    "field=title": {"searchfield": "title"},
    "catMap=1": {"catMap": "1"},
}


def find_list(obj, depth=0):
    """在任意嵌套里找"像结果列表"的字段。"""
    if depth > 4:
        return None
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                keys = set(v[0].keys())
                if keys & {"title", "docTitle", "name"}:
                    return k, v
            got = find_list(v, depth + 1)
            if got:
                return got
    elif isinstance(obj, list):
        for x in obj[:3]:
            got = find_list(x, depth + 1)
            if got:
                return got
    return None


def main() -> None:
    headers = {"User-Agent": UA, "Referer": REFER,
               "Accept": "application/json, text/javascript, */*; q=0.01",
               "X-Requested-With": "XMLHttpRequest"}
    with httpx.Client(follow_redirects=True, timeout=30, headers=headers) as c:
        for name, extra in CASES.items():
            params = {**BASE_P, **extra}
            try:
                r = c.get(BASE, params=params)
                d = r.json()
                sv = d.get("searchVO") or {}
                total = sv.get("totalCount")
                got = find_list(d)
                print(f"[{r.status_code}] {name:<22} total={total} bytes={len(r.content)}", end="")
                if got:
                    field, lst = got
                    t0 = lst[0]
                    title = t0.get("title") or t0.get("docTitle") or t0.get("name") or ""
                    print(f"  ← 列表字段={field} 长度={len(lst)}")
                    print(f"      首条: {str(title)[:60]}")
                    print(f"      字段: {list(t0.keys())[:14]}")
                else:
                    print("  ← 无列表")
            except Exception as e:  # noqa: BLE001
                print(f"[ERR] {name:<22} {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
