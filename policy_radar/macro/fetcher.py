# -*- coding: utf-8 -*-
"""AKShare 数据拉取（延迟导入 akshare/pandas，避免拖慢离线命令与测试）。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class IndicatorData:
    """单个数据点。"""

    slug: str
    date: str
    value: float
    period: str
    release_date: str | None = None


@dataclass
class FetchResult:
    """拉取结果：最新数据点与全部历史。"""

    latest: IndicatorData
    history: list[IndicatorData]


def _ak():
    import akshare as ak
    return ak


def _pd():
    import pandas as pd
    return pd


_gdp_df: Any = None
_cpi_df: Any = None
_money_supply_df: Any = None


def reset_cache() -> None:
    """清空单次运行周期内的 DataFrame 缓存。"""
    global _gdp_df, _cpi_df, _money_supply_df
    _gdp_df = None
    _cpi_df = None
    _money_supply_df = None


def _normalize_year_month(raw: str) -> str:
    raw = str(raw).replace("年", "-").replace("月份", "").replace("月", "").strip()
    parts = raw.split("-")
    if len(parts) == 2:
        return f"{parts[0]}-{parts[1].zfill(2)}"
    return raw


def _normalize_iso_date(raw: Any) -> str:
    if hasattr(raw, "strftime"):
        return raw.strftime("%Y-%m-%d")
    return str(raw).strip()[:10]


def _normalize_gdp_period(raw: str) -> str:
    s = str(raw).strip()
    year = s.split("年")[0]
    quarter_part = s.split("年")[1] if "年" in s else s
    quarter_part = quarter_part.replace("季度", "").replace("第", "").strip()
    q = quarter_part.split("-")[-1] if "-" in quarter_part else quarter_part
    return f"{year}-Q{q.strip()}"


def _call_ak(*func_names: str):
    """优先调用新版 AKShare 接口名，兼容旧版接口名。"""
    ak = _ak()
    for name in func_names:
        fn = getattr(ak, name, None)
        if callable(fn):
            return fn()
    raise AttributeError(f"akshare 中未找到可用接口: {', '.join(func_names)}")


def _pick_col(df: Any, idx: int, names: tuple[str, ...] = ()):
    """优先按列名匹配，均未命中时回退位置索引。"""
    cols = list(df.columns)
    for name in names:
        if name in cols:
            return name
    return cols[idx]


def _build_history(
    df: Any,
    *,
    slug: str,
    period: str,
    date_col_idx: int,
    value_col_idx: int,
    date_normalizer,
    tail_n: int | None = None,
    release_col_idx: int | None = None,
    date_col_names: tuple[str, ...] = (),
    value_col_names: tuple[str, ...] = (),
    release_col_names: tuple[str, ...] = (),
) -> FetchResult:
    pd = _pd()
    if tail_n is not None:
        df = df.tail(tail_n)

    date_col = _pick_col(df, date_col_idx, date_col_names)
    value_col = _pick_col(df, value_col_idx, value_col_names)
    release_col = (
        _pick_col(df, release_col_idx, release_col_names)
        if release_col_idx is not None
        else None
    )

    history: list[IndicatorData] = []
    for _, row in df.iterrows():
        raw_value = row[value_col]
        if pd.isna(raw_value):
            continue
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            continue

        date_str = date_normalizer(row[date_col])
        release_date = None
        if release_col is not None:
            raw_release = row[release_col]
            if not pd.isna(raw_release):
                release_date = _normalize_iso_date(raw_release)

        history.append(
            IndicatorData(
                slug=slug,
                date=date_str,
                value=value,
                period=period,
                release_date=release_date,
            )
        )

    history.sort(key=lambda x: x.date)
    if not history:
        raise RuntimeError(f"{slug}: 未拉取到任何有效数据点")
    return FetchResult(latest=history[-1], history=history)


def _get_gdp_df():
    global _gdp_df
    if _gdp_df is None:
        _gdp_df = _ak().macro_china_gdp()
    return _gdp_df


def _fetch_gdp() -> FetchResult:
    return _build_history(
        _get_gdp_df(),
        slug="gdp",
        period="quarterly",
        date_col_idx=0,
        value_col_idx=2,
        date_normalizer=_normalize_gdp_period,
    )


def _fetch_gdp_absolute() -> FetchResult:
    return _build_history(
        _get_gdp_df(),
        slug="gdp_absolute",
        period="quarterly",
        date_col_idx=0,
        value_col_idx=1,
        date_normalizer=_normalize_gdp_period,
    )


def _fetch_pmi() -> FetchResult:
    return _build_history(
        _ak().macro_china_pmi(),
        slug="pmi",
        period="monthly",
        date_col_idx=0,
        value_col_idx=1,
        date_normalizer=_normalize_year_month,
    )


def _fetch_industrial_production() -> FetchResult:
    return _build_history(
        _call_ak("macro_china_industrial_value_added", "macro_china_gyzjz"),
        slug="industrial_production",
        period="monthly",
        date_col_idx=0,
        value_col_idx=1,
        date_normalizer=_normalize_year_month,
        date_col_names=("月份",),
        value_col_names=("同比增长",),
    )


def _fetch_retail_sales() -> FetchResult:
    return _build_history(
        _ak().macro_china_consumer_goods_retail(),
        slug="retail_sales",
        period="monthly",
        date_col_idx=0,
        value_col_idx=2,
        date_normalizer=_normalize_year_month,
    )


def _get_cpi_df():
    global _cpi_df
    if _cpi_df is None:
        _cpi_df = _ak().macro_china_cpi()
    return _cpi_df


def _fetch_cpi() -> FetchResult:
    return _build_history(
        _get_cpi_df(),
        slug="cpi",
        period="monthly",
        date_col_idx=0,
        value_col_idx=2,
        date_normalizer=_normalize_year_month,
    )


def _fetch_cpi_mom() -> FetchResult:
    return _build_history(
        _get_cpi_df(),
        slug="cpi_mom",
        period="monthly",
        date_col_idx=0,
        value_col_idx=3,
        date_normalizer=_normalize_year_month,
    )


def _fetch_ppi() -> FetchResult:
    return _build_history(
        _ak().macro_china_ppi(),
        slug="ppi",
        period="monthly",
        date_col_idx=0,
        value_col_idx=2,
        date_normalizer=_normalize_year_month,
    )


def _fetch_ppi_mom() -> FetchResult | None:
    return None


def _get_money_supply_df():
    global _money_supply_df
    if _money_supply_df is None:
        _money_supply_df = _call_ak("macro_china_money_supply_em", "macro_china_money_supply")
    return _money_supply_df


def _fetch_usd_cny() -> FetchResult:
    return _build_history(
        _call_ak("fx_central_parity_safe", "currency_boc_safe"),
        slug="usd_cny",
        period="daily",
        date_col_idx=0,
        value_col_idx=1,
        date_normalizer=_normalize_iso_date,
        tail_n=365,
        date_col_names=("日期",),
        value_col_names=("美元",),
    )


def _fetch_lpr_1y() -> FetchResult:
    return _build_history(
        _call_ak("interest_rate_lpr_em", "macro_china_lpr"),
        slug="lpr_1y",
        period="monthly",
        date_col_idx=0,
        value_col_idx=1,
        date_normalizer=_normalize_iso_date,
        release_col_idx=0,
        date_col_names=("日期", "TRADE_DATE"),
        value_col_names=("1年期LPR", "LPR1Y"),
        release_col_names=("日期", "TRADE_DATE"),
    )


def _fetch_m2() -> FetchResult:
    return _build_history(
        _get_money_supply_df(),
        slug="m2",
        period="monthly",
        date_col_idx=0,
        value_col_idx=2,
        date_normalizer=_normalize_year_month,
        date_col_names=("月份",),
        value_col_names=("货币和准货币(M2)-同比增长",),
    )


def _fetch_m1() -> FetchResult:
    return _build_history(
        _get_money_supply_df(),
        slug="m1",
        period="monthly",
        date_col_idx=0,
        value_col_idx=5,
        date_normalizer=_normalize_year_month,
        date_col_names=("月份",),
        value_col_names=("货币(M1)-同比增长",),
    )


def _fetch_m1_m2_scissor() -> FetchResult:
    pd = _pd()
    df = _get_money_supply_df()
    date_col = _pick_col(df, 0, ("月份",))
    m2_col = _pick_col(df, 2, ("货币和准货币(M2)-同比增长",))
    m1_col = _pick_col(df, 5, ("货币(M1)-同比增长",))

    history: list[IndicatorData] = []
    for _, row in df.iterrows():
        m2_val = row[m2_col]
        m1_val = row[m1_col]
        if pd.isna(m2_val) or pd.isna(m1_val):
            continue
        try:
            diff = float(m1_val) - float(m2_val)
        except (TypeError, ValueError):
            continue
        date_str = _normalize_year_month(row[date_col])
        history.append(
            IndicatorData(
                slug="m1_m2_scissor",
                date=date_str,
                value=round(diff, 2),
                period="monthly",
            )
        )

    history.sort(key=lambda x: x.date)
    if not history:
        raise RuntimeError("m1_m2_scissor: 未拉取到任何有效数据点")
    return FetchResult(latest=history[-1], history=history)


def _fetch_new_loan() -> FetchResult:
    return _build_history(
        _ak().macro_china_new_financial_credit(),
        slug="new_loan",
        period="monthly",
        date_col_idx=0,
        value_col_idx=1,
        date_normalizer=_normalize_year_month,
    )


FETCHERS: dict[str, Any] = {
    "gdp": _fetch_gdp,
    "pmi": _fetch_pmi,
    "industrial_production": _fetch_industrial_production,
    "retail_sales": _fetch_retail_sales,
    "cpi": _fetch_cpi,
    "ppi": _fetch_ppi,
    "usd_cny": _fetch_usd_cny,
    "lpr_1y": _fetch_lpr_1y,
    "m2": _fetch_m2,
    "m1": _fetch_m1,
    "m1_m2_scissor": _fetch_m1_m2_scissor,
    "new_loan": _fetch_new_loan,
}

SECONDARY_FETCHERS: dict[str, Any] = {
    "gdp": {"label": "绝对值", "unit": "亿元", "display": "text", "fetch": _fetch_gdp_absolute},
    "cpi": {"label": "环比", "unit": "%", "display": "chart_line", "fetch": _fetch_cpi_mom},
    "ppi": {"label": "环比", "unit": "%", "display": "chart_line", "fetch": _fetch_ppi_mom},
}


def fetch_indicator(fetcher_key: str) -> FetchResult:
    """按配置键拉取指标数据。"""
    fetcher = FETCHERS.get(fetcher_key)
    if fetcher is None:
        raise ValueError(f"未找到数据拉取函数: {fetcher_key}")
    return fetcher()


def fetch_secondary(slug: str) -> dict[str, Any] | None:
    """拉取某指标的辅助序列；无配置或源缺失时返回 None。"""
    spec = SECONDARY_FETCHERS.get(slug)
    if spec is None:
        return None
    try:
        result = spec["fetch"]()
    except Exception:  # noqa: BLE001
        return None
    if result is None:
        return None
    return {
        "label": spec["label"],
        "unit": spec["unit"],
        "display": spec["display"],
        "latest_value": result.latest.value,
        "latest_date": result.latest.date,
        "history": [{"date": d.date, "value": d.value} for d in result.history],
    }
