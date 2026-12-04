# -*- coding: utf-8 -*-
"""跟进 JS 跳转后的真实地址，判断这几个源到底能不能直抓。"""
from __future__ import annotations

import re
import sys

import httpx

sys.stdout.reconfigure(encoding="utf-8")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

TARGETS = [
    ("发改委·法规发布", "https://www.ndrc.gov.cn/xxgk/zcfb/fzggwl/"),
    ("政府网·最新政策", "https://www.gov.cn/zhengce/zuixin/"),
    ("政策文件库SPA", "https://sousuo.www.gov.cn/zcwjk/policyDocumentLibrary?q=&t=zhengcelibrary&orpro="),
]


def main() -> None:
    with httpx.Client(follow_redirects=True, timeout=30,
                      headers={"User-Agent": UA}) as c:
        for name, url in TARGETS:
            print("=" * 72)
            print(name, url)
            try:
                r = c.get(url)
                t = r.text
                print(f"  HTTP {r.status_code}  {len(r.content)} bytes  final={r.url}")
                print(f"  title={re.findall(r'<title>(.*?)</title>', t, re.S)[:1]}")
                links = re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', t, re.S)
                dated = [(h, re.sub(r'<[^>]+>', '', x).strip())
                         for h, x in links if re.search(r'20\d{2}', h)]
                print(f"  <a> 总数={len(links)}  含年份的链接={len(dated)}")
                for h, x in dated[:6]:
                    print(f"    · {x[:46]}  →  {h[:80]}")
                for pat in (r"\.json", r"ajax", r"getJSON", r"api/", r"\.shtml"):
                    n = len(re.findall(pat, t, re.I))
                    if n:
                        print(f"  含 {pat}: {n} 次")
                scripts = re.findall(r'<script[^>]+src="([^"]+)"', t)
                if scripts:
                    print("  script:", scripts[:4])
            except Exception as e:  # noqa: BLE001
                print("  ERR", type(e).__name__, e)


if __name__ == "__main__":
    main()
