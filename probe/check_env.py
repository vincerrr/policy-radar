# -*- coding: utf-8 -*-
"""检查 LLM 配置是否存在。只打印掩码，不输出 key 本身。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

candidates = [
    Path("china-macro-report/.env"),
    Path(".env"),
]

for path in candidates:
    if not path.exists():
        print(f"{path} 不存在")
        continue
    print(f"--- {path} ---")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if "KEY" in key.upper() or "TOKEN" in key.upper():
            shown = f"{value[:4]}…{value[-2:]}(len={len(value)})" if value else "(空)"
        else:
            shown = value
        print(f"  {key} = {shown}")
