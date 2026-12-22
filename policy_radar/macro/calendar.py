# -*- coding: utf-8 -*-
"""宏观经济指标发布日历：估算月频/季频指标的未来发布日期。"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from .indicators import CATEGORY_COLORS, FREQUENCY_ZH, INDICATORS, IndicatorConfig

_WEEKDAY_HEADERS = ["一", "二", "三", "四", "五", "六", "日"]


def _parse_period_date(period_str: str, frequency: str) -> date:
    period_str = str(period_str).strip()
    if len(period_str) == 10 and period_str.count("-") == 2:
        d = datetime.strptime(period_str, "%Y-%m-%d").date()
        if frequency == "daily":
            return d
        if frequency == "monthly":
            return date(d.year, d.month, 1)
        if frequency == "quarterly":
            return date(d.year, ((d.month - 1) // 3) * 3 + 1, 1)

    if frequency == "daily":
        return datetime.strptime(period_str, "%Y-%m-%d").date()
    if frequency == "monthly":
        return datetime.strptime(period_str, "%Y-%m").date()
    if frequency == "quarterly":
        year, q = period_str.split("-Q")
        return date(int(year), (int(q) - 1) * 3 + 1, 1)
    raise ValueError(f"不支持的频率: {frequency}")


def _add_one_period(d: date, frequency: str) -> date:
    if frequency == "daily":
        return d + timedelta(days=1)
    if frequency == "monthly":
        return date(d.year + 1, 1, 1) if d.month == 12 else date(d.year, d.month + 1, 1)
    if frequency == "quarterly":
        return date(d.year + 1, 1, 1) if d.month == 10 else date(d.year, d.month + 3, 1)
    raise ValueError(f"不支持的频率: {frequency}")


def _add_month(d: date) -> date:
    return date(d.year + 1, 1, 1) if d.month == 12 else date(d.year, d.month + 1, 1)


def _days_in_month(year: int, month: int) -> int:
    next_month = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return (next_month - date(year, month, 1)).days


def _date_with_day(d: date, day: int) -> date:
    return date(d.year, d.month, min(day, _days_in_month(d.year, d.month)))


def _parse_created_at(created_at: str | None) -> date | None:
    if not created_at:
        return None
    try:
        return datetime.fromisoformat(created_at.replace("Z", "+00:00")).date()
    except (ValueError, TypeError):
        return None


def _effective_release_day(ind: IndicatorConfig, history: list[dict[str, Any]]) -> int | None:
    if ind.frequency == "daily":
        return None
    days: list[int] = []
    distinct_dates: set[str] = set()
    for h in history:
        created = _parse_created_at(h.get("created_at"))
        if created:
            days.append(created.day)
            distinct_dates.add(created.isoformat())
    if len(days) >= 6 and len(distinct_dates) >= 3:
        avg_day = int(round(sum(days) / len(days)))
        if 1 <= avg_day <= 28:
            return avg_day
    return ind.release_day


def _next_release_date(
    ind: IndicatorConfig,
    latest_date: str,
    release_day: int | None,
    from_date: date,
) -> date | None:
    period_date = _parse_period_date(latest_date, ind.frequency)
    next_period = _add_one_period(period_date, ind.frequency)
    day = release_day or ind.release_day or 15
    candidate = _date_with_day(next_period, day)
    while candidate < from_date:
        next_period = _add_one_period(next_period, ind.frequency)
        candidate = _date_with_day(next_period, day)
    return candidate


def _event_payload(ind: IndicatorConfig, latest_date: str) -> dict[str, Any]:
    return {
        "slug": ind.slug,
        "name": ind.name,
        "short_name": ind.short_name,
        "category": ind.category,
        "category_color": CATEGORY_COLORS.get(ind.category, "#64748b"),
        "frequency": ind.frequency,
        "frequency_zh": FREQUENCY_ZH.get(ind.frequency, ind.frequency),
        "latest_date": latest_date,
    }


def _append_event(
    events_by_date: dict[date, list[dict[str, Any]]],
    release_date: date,
    ind: IndicatorConfig,
    latest_date: str,
) -> None:
    events_by_date.setdefault(release_date, []).append(_event_payload(ind, latest_date))


def _build_month_grid(
    month_start: date,
    events_by_date: dict[date, list[dict[str, Any]]],
    today: date | None = None,
) -> dict[str, Any]:
    today = today or date.today()
    days_count = _days_in_month(month_start.year, month_start.month)
    first_weekday = month_start.weekday()

    cells: list[dict[str, Any]] = [{"empty": True} for _ in range(first_weekday)]
    for day in range(1, days_count + 1):
        current = date(month_start.year, month_start.month, day)
        indicators = events_by_date.get(current, [])
        cells.append({
            "empty": False,
            "date": current.isoformat(),
            "day": day,
            "is_today": current == today,
            "is_weekend": current.weekday() >= 5,
            "indicators": indicators,
            "visible_indicators": indicators[:3],
            "more_count": max(0, len(indicators) - 3),
        })
    while len(cells) % 7 != 0:
        cells.append({"empty": True})

    return {
        "year": month_start.year,
        "month": month_start.month,
        "title": f"{month_start.year}年 {month_start.month}月",
        "weekday_headers": _WEEKDAY_HEADERS,
        "weeks": [cells[i:i + 7] for i in range(0, len(cells), 7)],
    }


def build_release_calendar(
    snapshot: dict[str, Any],
    from_date: date | None = None,
    days: int = 30,
) -> list[dict[str, Any]]:
    from_date = from_date or date.today()
    to_date = from_date + timedelta(days=days)
    events_by_date: dict[date, list[dict[str, Any]]] = {}

    for ind_data in snapshot.get("indicators", []):
        ind = next((i for i in INDICATORS if i.slug == ind_data["slug"]), None)
        if not ind or ind.frequency == "daily":
            continue
        latest_date = ind_data.get("latest_date")
        if not latest_date:
            continue
        release_day = _effective_release_day(ind, ind_data.get("history", []))
        release_date = _next_release_date(ind, latest_date, release_day, from_date)
        if release_date and from_date <= release_date <= to_date:
            _append_event(events_by_date, release_date, ind, latest_date)

    return [
        {"date": d.isoformat(), "indicators": events_by_date[d]}
        for d in sorted(events_by_date)
    ]


def build_release_calendar_months(
    snapshot: dict[str, Any],
    from_date: date | None = None,
) -> dict[str, Any]:
    from_date = from_date or date.today()
    month_start = date(from_date.year, from_date.month, 1)
    next_month_start = _add_month(month_start)
    after_next_month_start = _add_month(next_month_start)

    events_by_date: dict[date, list[dict[str, Any]]] = {}
    daily_indicators: list[dict[str, Any]] = []

    for ind_data in snapshot.get("indicators", []):
        ind = next((i for i in INDICATORS if i.slug == ind_data["slug"]), None)
        if not ind:
            continue
        latest_date = ind_data.get("latest_date")
        if not latest_date:
            continue
        if ind.frequency == "daily":
            daily_indicators.append(_event_payload(ind, latest_date))
            continue
        release_day = _effective_release_day(ind, ind_data.get("history", []))
        release_date = _next_release_date(ind, latest_date, release_day, month_start)
        if release_date and month_start <= release_date < after_next_month_start:
            _append_event(events_by_date, release_date, ind, latest_date)

    return {
        "months": [
            _build_month_grid(month_start, events_by_date, today=from_date),
            _build_month_grid(next_month_start, events_by_date, today=from_date),
        ],
        "daily_indicators": daily_indicators,
    }
