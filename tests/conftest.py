# -*- coding: utf-8 -*-
"""共用夹具：真实响应快照 + 隔离的临时数据库。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _decode(raw: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


@pytest.fixture
def read():
    """read("gov_detail.html") -> 解码后的原始响应文本。"""

    def _read(name: str) -> str:
        path = FIXTURES / name
        if not path.exists():
            raise FileNotFoundError(f"缺少夹具 {name}，先跑一次采集再复制到 tests/fixtures")
        return _decode(path.read_bytes())

    return _read


@pytest.fixture
def conn(tmp_path, monkeypatch):
    """隔离的 SQLite：不碰 data/ 下的真库。"""
    from policy_radar import config, store

    monkeypatch.setattr(config, "ROOT", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "MACRO_DB_PATH", tmp_path / "macro.db")
    monkeypatch.setattr(config, "RAW", tmp_path / "raw")
    monkeypatch.setattr(config, "ARCHIVE", tmp_path / "archive")

    connection = store.connect()
    yield connection
    connection.close()


@pytest.fixture
def tmp_db_path(tmp_path, monkeypatch):
    from policy_radar import config

    path = tmp_path / "test.db"
    monkeypatch.setattr(config, "DB_PATH", path)
    monkeypatch.setattr(config, "MACRO_DB_PATH", tmp_path / "macro.db")
    monkeypatch.setattr(config, "RAW", tmp_path / "raw")
    return path
