# -*- coding: utf-8 -*-
"""宏观经济指标 SQLite 存储层（独立库 data/macro.db，与 policy.db 解耦）。"""
from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .. import config
from .calendar import build_release_calendar, build_release_calendar_months
from .indicators import INDICATORS, IndicatorConfig, UNAVAILABLE_NOTES, enrich_indicator

SCHEMA = """
CREATE TABLE IF NOT EXISTS indicators (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slug        TEXT UNIQUE NOT NULL,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,
    unit        TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_url  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS data_points (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    indicator_id    INTEGER NOT NULL REFERENCES indicators(id),
    value           REAL NOT NULL,
    date            TEXT NOT NULL,
    period          TEXT NOT NULL,
    created_at      TEXT DEFAULT (datetime('now')),
    release_date    TEXT,
    UNIQUE(indicator_id, date)
);

CREATE TABLE IF NOT EXISTS analyses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    indicator_id    INTEGER NOT NULL REFERENCES indicators(id),
    data_point_id   INTEGER NOT NULL REFERENCES data_points(id),
    analysis_text   TEXT NOT NULL,
    model           TEXT NOT NULL,
    generated_at    TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS secondary_series (
    slug       TEXT PRIMARY KEY,
    payload    TEXT NOT NULL,
    updated_at TEXT DEFAULT (datetime('now'))
);
"""


def connect(path: Path | None = None) -> sqlite3.Connection:
    target = path if path is not None else config.MACRO_DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(data_points)")}
    if "release_date" not in cols:
        conn.execute("ALTER TABLE data_points ADD COLUMN release_date TEXT")
    conn.commit()
    return conn


def ensure_indicator(conn: sqlite3.Connection, ind: IndicatorConfig) -> int:
    conn.execute(
        """
        INSERT INTO indicators (slug, name, category, unit, source_name, source_url)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(slug) DO UPDATE SET
            name=excluded.name,
            category=excluded.category,
            unit=excluded.unit,
            source_name=excluded.source_name,
            source_url=excluded.source_url
        """,
        (ind.slug, ind.name, ind.category, ind.unit, ind.source_name, ind.source_url),
    )
    conn.commit()
    row = conn.execute("SELECT id FROM indicators WHERE slug = ?", (ind.slug,)).fetchone()
    assert row is not None
    return int(row["id"])


def get_latest_data(conn: sqlite3.Connection, indicator_id: int) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT id, indicator_id, value, date, period, created_at, release_date
        FROM data_points
        WHERE indicator_id = ?
        ORDER BY date DESC
        LIMIT 1
        """,
        (indicator_id,),
    ).fetchone()
    return dict(row) if row else None


def save_data_point(
    conn: sqlite3.Connection,
    indicator_id: int,
    data_date: str,
    value: float,
    period: str,
    source_release_date: str | None = None,
) -> int:
    today = date.today().isoformat()
    existing = conn.execute(
        "SELECT id, release_date FROM data_points WHERE indicator_id = ? AND date = ?",
        (indicator_id, data_date),
    ).fetchone()
    if existing is None:
        release_date = source_release_date or today
        cur = conn.execute(
            """
            INSERT INTO data_points (indicator_id, value, date, period, release_date)
            VALUES (?, ?, ?, ?, ?)
            """,
            (indicator_id, value, data_date, period, release_date),
        )
        conn.commit()
        return int(cur.lastrowid)

    new_release = source_release_date or existing["release_date"]
    conn.execute(
        """
        UPDATE data_points
        SET value = ?, period = ?, release_date = ?
        WHERE id = ?
        """,
        (value, period, new_release, existing["id"]),
    )
    conn.commit()
    return int(existing["id"])


def save_analysis(
    conn: sqlite3.Connection,
    indicator_id: int,
    data_point_id: int,
    analysis_text: str,
    model: str,
) -> int:
    cur = conn.execute(
        """
        INSERT INTO analyses (indicator_id, data_point_id, analysis_text, model)
        VALUES (?, ?, ?, ?)
        """,
        (indicator_id, data_point_id, analysis_text, model),
    )
    conn.commit()
    return int(cur.lastrowid)


def get_analysis_for_data_point(
    conn: sqlite3.Connection,
    data_point_id: int,
) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM analyses WHERE data_point_id = ? ORDER BY generated_at DESC LIMIT 1",
        (data_point_id,),
    ).fetchone()
    return dict(row) if row else None


def get_historical_data(
    conn: sqlite3.Connection,
    indicator_id: int,
    limit: int = 36,
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, indicator_id, value, date, period, created_at, release_date
        FROM data_points
        WHERE indicator_id = ?
        ORDER BY date DESC
        LIMIT ?
        """,
        (indicator_id, limit),
    ).fetchall()
    return [dict(r) for r in reversed(rows)]


def save_secondary(conn: sqlite3.Connection, slug: str, data: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO secondary_series (slug, payload, updated_at)
        VALUES (?, ?, datetime('now'))
        ON CONFLICT(slug) DO UPDATE SET
            payload=excluded.payload,
            updated_at=datetime('now')
        """,
        (slug, json.dumps(data, ensure_ascii=False)),
    )
    conn.commit()


def get_secondary(conn: sqlite3.Connection, slug: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT payload FROM secondary_series WHERE slug = ?",
        (slug,),
    ).fetchone()
    if not row:
        return None
    try:
        parsed = json.loads(row["payload"])
    except (json.JSONDecodeError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def build_indicator_dict(
    conn: sqlite3.Connection,
    ind: IndicatorConfig,
    history_limit: int = 36,
) -> dict[str, Any]:
    row = conn.execute("SELECT id FROM indicators WHERE slug = ?", (ind.slug,)).fetchone()
    if row is None:
        raw = {
            "slug": ind.slug,
            "name": ind.name,
            "short_name": ind.short_name,
            "category": ind.category,
            "unit": ind.unit,
            "frequency": ind.frequency,
            "source_name": ind.source_name,
            "source_url": ind.source_url,
            "value_type": ind.value_type,
            "value_type_label": ind.value_type_label,
            "delta_unit": ind.delta_unit,
            "chart_baseline": ind.chart_baseline,
            "latest_value": None,
            "latest_date": None,
            "latest_release_date": None,
            "latest_created_at": None,
            "prev_value": None,
            "analysis_text": None,
            "secondary": get_secondary(conn, ind.slug),
            "history": [],
        }
        return enrich_indicator(raw)

    ind_id = int(row["id"])
    latest = get_latest_data(conn, ind_id)
    history = get_historical_data(conn, ind_id, limit=history_limit)
    prev_value = history[-2]["value"] if len(history) >= 2 else None
    analysis = get_analysis_for_data_point(conn, latest["id"]) if latest else None

    raw = {
        "slug": ind.slug,
        "name": ind.name,
        "short_name": ind.short_name,
        "category": ind.category,
        "unit": ind.unit,
        "frequency": ind.frequency,
        "source_name": ind.source_name,
        "source_url": ind.source_url,
        "value_type": ind.value_type,
        "value_type_label": ind.value_type_label,
        "delta_unit": ind.delta_unit,
        "chart_baseline": ind.chart_baseline,
        "latest_value": latest["value"] if latest else None,
        "latest_date": latest["date"] if latest else None,
        "latest_release_date": latest["release_date"] if latest else None,
        "latest_created_at": latest["created_at"] if latest else None,
        "prev_value": prev_value,
        "analysis_text": analysis["analysis_text"] if analysis else None,
        "secondary": get_secondary(conn, ind.slug),
        "history": [
            {
                "date": h["date"],
                "value": h["value"],
                "created_at": h["created_at"],
                "release_date": h["release_date"],
            }
            for h in history
        ],
    }
    return enrich_indicator(raw)


def newly_released_on(
    conn: sqlite3.Connection,
    target_date: str,
    include_daily: bool = False,
) -> list[dict[str, Any]]:
    """返回指定日期（YYYY-MM-DD）新发布的指标列表（默认跳过日频汇率）。"""
    out: list[dict[str, Any]] = []
    for ind in INDICATORS:
        if not include_daily and ind.frequency == "daily":
            continue
        item = build_indicator_dict(conn, ind, history_limit=6)
        if item.get("latest_value") is None:
            continue
        rel = (item.get("latest_release_date") or "")[:10]
        created = (item.get("latest_created_at") or "")[:10]
        if rel == target_date or created == target_date:
            out.append(item)
    return out


def empty_snapshot() -> dict[str, Any]:
    return {
        "generated_at": "",
        "indicators": [],
        "upcoming_releases": [],
        "release_calendar": {"months": [], "daily_indicators": []},
        "unavailable_notes": dict(UNAVAILABLE_NOTES),
    }


def export_snapshot(
    conn: sqlite3.Connection,
    history_limit: int = 36,
    from_date: date | None = None,
) -> dict[str, Any]:
    """完全离线导出快照（读取 secondary_series 缓存表，不联网）。"""
    indicators = [build_indicator_dict(conn, ind, history_limit=history_limit) for ind in INDICATORS]
    snapshot: dict[str, Any] = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "indicators": indicators,
        "unavailable_notes": dict(UNAVAILABLE_NOTES),
    }
    snapshot["upcoming_releases"] = build_release_calendar(snapshot, from_date=from_date)
    snapshot["release_calendar"] = build_release_calendar_months(snapshot, from_date=from_date)
    return snapshot
