# -*- coding: utf-8 -*-
"""全局配置：路径、UA、抓取参数。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
DB_PATH = DATA / "policy.db"
MACRO_DB_PATH = DATA / "macro.db"
ARCHIVE = ROOT / "archive"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

TIMEOUT = 30
# 首次运行回看天数；之后靠 URL 幂等，重复抓不会重复入库
LOOKBACK_DAYS = 7

for _d in (DATA, RAW, ARCHIVE):
    _d.mkdir(parents=True, exist_ok=True)
