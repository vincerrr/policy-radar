# -*- coding: utf-8 -*-
"""宏观经济指标 LLM 解读（复用 policy_radar.interpret.call_llm）。"""
from __future__ import annotations

from .. import interpret
from .indicators import IndicatorConfig, format_delta

SYSTEM_PROMPT = """你是一位专业的中国宏观经济分析师，擅长用简洁、专业、客观的语言解读经济数据。
你的解读应遵循以下原则：
1. 用 100-180 字精炼表达，避免冗余
2. 优先呈现数据事实，再做解读，最后给出关注点
3. 避免过度推测，对不确定的因素使用"可能""或"等词
4. 不使用 Markdown 格式，输出纯文本段落"""

USER_PROMPT_TEMPLATE = """请解读以下中国宏观经济数据：

【指标】{name}
【指标说明】{description}
【最新值】{latest_value} {unit}（数据期：{latest_date}）
【上期值】{prev_value} {unit}{prev_date_part}
【环比变化】{delta_str}

请生成一段简明分析，包括：
（1）本期数值水平的含义；
（2）与上期比较的变化方向与幅度；
（3）背后可能的原因或宏观背景；
（4）后续值得关注的方向。"""


def _build_user_prompt(
    ind: IndicatorConfig,
    latest_value: float,
    latest_date: str,
    prev_value: float | None,
    prev_date: str | None,
) -> str:
    if prev_value is None:
        prev_str = "（暂无）"
        delta_str = "无可比数据"
        prev_date_part = ""
    else:
        prev_str = f"{prev_value}"
        delta = latest_value - prev_value
        delta_str = format_delta(delta, ind.value_type, ind.delta_unit)
        prev_date_part = f"（数据期：{prev_date}）" if prev_date else ""

    return USER_PROMPT_TEMPLATE.format(
        name=ind.name,
        description=ind.description,
        latest_value=latest_value,
        unit=ind.unit,
        latest_date=latest_date,
        prev_value=prev_str,
        prev_date_part=prev_date_part,
        delta_str=delta_str,
    )


def analyze(
    ind: IndicatorConfig,
    latest_value: float,
    latest_date: str,
    prev_value: float | None = None,
    prev_date: str | None = None,
    cfg: dict | None = None,
    timeout: int = 60,
) -> tuple[str, str]:
    """返回 (解读文本, 模型名)。"""
    llm_cfg = cfg if cfg is not None else interpret.load_llm_config()
    if not llm_cfg.get("key"):
        raise RuntimeError("未找到 GLM_API_KEY")

    user_prompt = _build_user_prompt(ind, latest_value, latest_date, prev_value, prev_date)
    text, _usage = interpret.call_llm(
        llm_cfg,
        SYSTEM_PROMPT,
        user_prompt,
        timeout=timeout,
        max_tokens=1500,
    )
    return text.strip(), str(llm_cfg.get("model") or "")
