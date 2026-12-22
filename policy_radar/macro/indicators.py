# -*- coding: utf-8 -*-
"""宏观经济指标配置与显示格式化工具。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class IndicatorConfig:
    """单个指标的配置。"""

    slug: str
    name: str
    short_name: str
    category: str
    unit: str
    frequency: str
    source_name: str
    source_url: str
    fetcher_key: str
    description: str
    value_type: str = "yoy"
    value_type_label: str = "同比"
    delta_unit: str = "个百分点"
    chart_baseline: float | None = None
    release_day: int | None = None


FREQUENCY_ZH: dict[str, str] = {
    "daily": "每日",
    "monthly": "月度",
    "quarterly": "季度",
    "yearly": "年度",
}

CATEGORY_COLORS: dict[str, str] = {
    "增长": "#10b981",
    "物价": "#3b82f6",
    "货币": "#8b5cf6",
    "就业": "#f59e0b",
}

CATEGORY_ORDER: list[str] = ["增长", "物价", "货币", "就业"]

INDICATORS: list[IndicatorConfig] = [
    # 增长
    IndicatorConfig(
        slug="gdp",
        name="国内生产总值 (GDP) 同比",
        short_name="GDP",
        category="增长",
        unit="%",
        frequency="quarterly",
        source_name="国家统计局",
        source_url="https://www.stats.gov.cn/sj/zxfb/",
        fetcher_key="gdp",
        description="GDP 同比增速衡量经济总体增长水平。中国季度 GDP 数据由国家统计局发布，一般在季后 15-20 天公布。",
        value_type="yoy",
        value_type_label="季度同比",
        delta_unit="个百分点",
        chart_baseline=0,
        release_day=15,
    ),
    IndicatorConfig(
        slug="pmi",
        name="制造业采购经理指数 (PMI)",
        short_name="PMI",
        category="增长",
        unit="指数",
        frequency="monthly",
        source_name="国家统计局",
        source_url="https://www.stats.gov.cn/sj/zxfb/",
        fetcher_key="pmi",
        description="PMI 反映制造业景气程度。50 为荣枯线，>50 表示扩张，<50 表示收缩，是经济走势的先行指标。",
        value_type="level_index",
        value_type_label="指数水平（荣枯线 50）",
        delta_unit="点",
        chart_baseline=50,
        release_day=1,
    ),
    IndicatorConfig(
        slug="industrial_production",
        name="规模以上工业增加值 同比",
        short_name="工业增加值",
        category="增长",
        unit="%",
        frequency="monthly",
        source_name="国家统计局",
        source_url="https://www.stats.gov.cn/sj/zxfb/",
        fetcher_key="industrial_production",
        description="规模以上工业增加值是衡量工业产出增长的核心指标。统计口径为年主营业务收入 2000 万元及以上的工业企业。",
        value_type="yoy",
        value_type_label="月度同比",
        delta_unit="个百分点",
        chart_baseline=0,
        release_day=15,
    ),
    IndicatorConfig(
        slug="retail_sales",
        name="社会消费品零售总额 同比",
        short_name="社零总额",
        category="增长",
        unit="%",
        frequency="monthly",
        source_name="国家统计局",
        source_url="https://www.stats.gov.cn/sj/zxfb/",
        fetcher_key="retail_sales",
        description="社会消费品零售总额反映居民消费支出水平，是衡量内需和消费市场活跃度的关键指标。",
        value_type="yoy",
        value_type_label="月度同比",
        delta_unit="个百分点",
        chart_baseline=0,
        release_day=15,
    ),
    # 物价
    IndicatorConfig(
        slug="cpi",
        name="居民消费价格指数 (CPI) 同比",
        short_name="CPI",
        category="物价",
        unit="%",
        frequency="monthly",
        source_name="国家统计局",
        source_url="https://www.stats.gov.cn/sj/zxfb/",
        fetcher_key="cpi",
        description="CPI 同比反映居民消费品和服务价格水平的同比变动。一般认为 2%-3% 为温和通胀，<0 为通缩，>5% 为高通胀。",
        value_type="yoy",
        value_type_label="月度同比",
        delta_unit="个百分点",
        chart_baseline=0,
        release_day=10,
    ),
    IndicatorConfig(
        slug="ppi",
        name="工业生产者出厂价格指数 (PPI) 同比",
        short_name="PPI",
        category="物价",
        unit="%",
        frequency="monthly",
        source_name="国家统计局",
        source_url="https://www.stats.gov.cn/sj/zxfb/",
        fetcher_key="ppi",
        description="PPI 反映工业品出厂价格变动，对 CPI 有传导作用。PPI 同比<0 表示工业通缩，可能预示企业利润承压。",
        value_type="yoy",
        value_type_label="月度同比",
        delta_unit="个百分点",
        chart_baseline=0,
        release_day=10,
    ),
    # 货币
    IndicatorConfig(
        slug="usd_cny",
        name="美元/人民币汇率（中间价）",
        short_name="USD/CNY",
        category="货币",
        unit="CNY/100USD",
        frequency="daily",
        source_name="国家外汇管理局",
        source_url="https://www.safe.gov.cn/safe/rmbhlzjj/index.html",
        fetcher_key="usd_cny",
        description="人民币对美元汇率中间价（每 100 美元兑人民币），由外汇管理局每日公布。数值上升表示人民币贬值，下降表示升值。",
        value_type="level_fx",
        value_type_label="每日中间价",
        delta_unit="CNY/100USD",
        chart_baseline=None,
    ),
    IndicatorConfig(
        slug="lpr_1y",
        name="贷款市场报价利率 (LPR) 1年期",
        short_name="LPR 1Y",
        category="货币",
        unit="%",
        frequency="monthly",
        source_name="中国人民银行",
        source_url="https://www.chinamoney.com.cn/chinese/bklpr/",
        fetcher_key="lpr_1y",
        description="LPR 是商业银行对其最优质客户执行的贷款利率，是市场基准利率。1年期 LPR 影响短期借贷成本，是货币政策传导的关键变量。",
        value_type="level_rate",
        value_type_label="利率水平",
        delta_unit="个基点",
        chart_baseline=None,
        release_day=20,
    ),
    IndicatorConfig(
        slug="m2",
        name="货币供应量 (M2) 同比",
        short_name="M2",
        category="货币",
        unit="%",
        frequency="monthly",
        source_name="中国人民银行",
        source_url="http://www.pbc.gov.cn/diaochatongjisi/116219/index.html",
        fetcher_key="m2",
        description="M2 同比增速反映货币总量扩张速度，是衡量流动性和货币政策松紧的核心指标。M2 增速高意味着市场流动性充裕。",
        value_type="yoy",
        value_type_label="月度同比",
        delta_unit="个百分点",
        chart_baseline=0,
        release_day=12,
    ),
    IndicatorConfig(
        slug="m1",
        name="货币供应量 (M1) 同比",
        short_name="M1",
        category="货币",
        unit="%",
        frequency="monthly",
        source_name="中国人民银行",
        source_url="http://www.pbc.gov.cn/diaochatongjisi/116219/index.html",
        fetcher_key="m1",
        description="M1 同比增速反映经济体中活期存款和现金的增长，是衡量经济活跃度和企业交易意愿的重要指标。M1 增速高于 M2 通常意味着资金活化、经济景气度提升。",
        value_type="yoy",
        value_type_label="月度同比",
        delta_unit="个百分点",
        chart_baseline=0,
        release_day=12,
    ),
    IndicatorConfig(
        slug="m1_m2_scissor",
        name="M1-M2 剪刀差",
        short_name="M1-M2 剪刀差",
        category="货币",
        unit="个百分点",
        frequency="monthly",
        source_name="中国人民银行",
        source_url="http://www.pbc.gov.cn/diaochatongjisi/116219/index.html",
        fetcher_key="m1_m2_scissor",
        description="M1-M2 剪刀差 = M1 同比增速 - M2 同比增速。差值扩大（M1 相对 M2 走强）反映资金活化、企业投资意愿增强；差值收窄或转负则反映资金沉淀、经济活跃度下降。",
        value_type="yoy",
        value_type_label="剪刀差（M1同比 - M2同比）",
        delta_unit="个百分点",
        chart_baseline=0,
        release_day=12,
    ),
    IndicatorConfig(
        slug="new_loan",
        name="新增人民币贷款（当月）",
        short_name="新增贷款",
        category="货币",
        unit="亿元",
        frequency="monthly",
        source_name="中国人民银行",
        source_url="http://www.pbc.gov.cn/diaochatongjisi/116219/index.html",
        fetcher_key="new_loan",
        description="新增人民币贷款反映信贷投放规模，是社融总量的重要组成部分。贷款增长快表示信贷需求旺盛，经济活跃度高。",
        value_type="absolute",
        value_type_label="当月绝对值",
        delta_unit="亿元",
        chart_baseline=0,
        release_day=12,
    ),
]

UNAVAILABLE_NOTES: dict[str, str] = {
    "core_cpi": "核心 CPI（扣除食品和能源）—— AKShare 无此函数，需从其他数据源获取",
    "unemployment": "城镇调查失业率 —— AKShare 的 macro_china_urban_unemployment 接口当前 NBS 服务器 404",
    "new_employment": "城镇新增就业 —— AKShare 无此函数，数据以人社部新闻稿形式发布",
    "aggregate_financing": "社会融资规模总量 —— AKShare 的 macro_china_shrzgm 接口 MOFCOM 服务器 TLS 握手失败，暂用新增贷款替代",
}


def get_indicator(slug: str) -> IndicatorConfig | None:
    """按 slug 查找指标配置。"""
    for ind in INDICATORS:
        if ind.slug == slug:
            return ind
    return None


def format_value(value: float, unit: str = "") -> str:
    """格式化主指标数值显示。"""
    if abs(value) >= 100:
        return f"{value:,.2f}"
    return f"{value:.2f}"


def format_secondary_value(value: float, unit: str) -> str:
    """格式化辅助值显示。亿元自动换算为万亿元。"""
    if unit == "亿元":
        return f"{value / 10000:,.2f} 万亿元"
    return f"{value:,.2f} {unit}"


def format_delta(delta: float, value_type: str, delta_unit: str) -> str:
    """格式化较上期变动；利率类乘以 100 转成基点。"""
    sign = "+" if delta > 0 else ""
    if value_type == "level_rate":
        bp = delta * 100
        return f"{sign}{bp:.0f} {delta_unit}"
    return f"{sign}{delta:.2f} {delta_unit}"


def enrich_indicator(ind: dict[str, Any]) -> dict[str, Any]:
    """为前端与通知渲染补齐显示字段。"""
    enriched = dict(ind)
    enriched["frequency_zh"] = FREQUENCY_ZH.get(ind.get("frequency", ""), ind.get("frequency", ""))
    enriched["category_color"] = CATEGORY_COLORS.get(ind.get("category", ""), "#64748b")
    rel_date = (ind.get("latest_release_date") or "").strip()[:10]
    created_date = (ind.get("latest_created_at") or "").strip()[:10]
    enriched["updated_date"] = rel_date or created_date

    latest_val = ind.get("latest_value")
    if latest_val is not None:
        enriched["latest_value_display"] = format_value(float(latest_val), ind.get("unit", ""))
    else:
        enriched["latest_value_display"] = "—"

    enriched["secondary_text"] = ""
    sec = ind.get("secondary")
    if isinstance(sec, dict) and sec.get("display") == "text" and sec.get("latest_value") is not None:
        enriched["secondary_text"] = (
            f"{sec['label']}：{format_secondary_value(float(sec['latest_value']), sec.get('unit', ''))}"
        )

    enriched["delta_display"] = ""
    enriched["delta_arrow"] = ""
    enriched["delta_dir"] = "flat"

    prev_val = ind.get("prev_value")
    if latest_val is not None and prev_val is not None:
        delta = float(latest_val) - float(prev_val)
        delta_unit = ind.get("delta_unit", ind.get("unit", ""))
        value_type = ind.get("value_type", "yoy")
        threshold = 1e-5 if value_type == "level_rate" else 0.005

        if delta > threshold:
            enriched["delta_arrow"] = "↑"
            enriched["delta_dir"] = "up"
            enriched["delta_display"] = format_delta(delta, value_type, delta_unit)
        elif delta < -threshold:
            enriched["delta_arrow"] = "↓"
            enriched["delta_dir"] = "down"
            enriched["delta_display"] = format_delta(delta, value_type, delta_unit)
        else:
            enriched["delta_arrow"] = "→"
            enriched["delta_dir"] = "flat"
            enriched["delta_display"] = "持平"

    return enriched
