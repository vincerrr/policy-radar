# -*- coding: utf-8 -*-
"""命令行入口：python -m policy_radar.macro [--no-llm] [--no-site] [--slugs gdp,cpi]"""
from __future__ import annotations

import argparse
import sys

from . import sync

sys.stdout.reconfigure(encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="政策雷达 · 宏观经济指标同步")
    ap.add_argument("--no-llm", action="store_true", help="跳过 LLM 解读")
    ap.add_argument("--no-site", action="store_true", help="同步后不重建网页")
    ap.add_argument("--slugs", default="", help="只同步指定指标，逗号分隔（如 gdp,cpi）")
    args = ap.parse_args()

    slugs = [s.strip() for s in args.slugs.split(",") if s.strip()] or None
    res = sync(no_llm=args.no_llm, slugs=slugs)
    print(
        f"宏观指标同步完成：成功 {res['ok']} / 失败 {res['failed']}"
        f" / 更新 {len(res['updated'])} / 新解读 {len(res['analyzed'])}"
    )
    if not args.no_site:
        from .. import site
        out = site.build(days=60)
        print(f"网页已更新：{out}（{out.stat().st_size // 1024} KB）")
    return 1 if res["failed"] and res["ok"] == 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
