# -*- coding: utf-8 -*-
"""宏观经济指标子包：拉取、缓存、变化检测与 AI 解读。"""
from __future__ import annotations

from typing import Any

from .. import interpret
from . import analyzer, fetcher
from . import store as macro_store
from .indicators import INDICATORS, IndicatorConfig


def _is_changed(before: dict[str, Any] | None, after: dict[str, Any]) -> bool:
    if before is None:
        return True
    if before["date"] != after["date"]:
        return True
    return abs(float(before["value"]) - float(after["value"])) > 1e-9


def sync(
    no_llm: bool = False,
    cfg: dict | None = None,
    slugs: list[str] | None = None,
    quiet: bool = False,
) -> dict[str, Any]:
    """同步宏观经济指标到 data/macro.db。单个指标失败不影响其他指标。"""
    fetcher.reset_cache()
    llm_cfg = None
    if not no_llm:
        llm_cfg = cfg if cfg is not None else interpret.load_llm_config()

    target_slugs = set(slugs) if slugs else None
    targets: list[IndicatorConfig] = [
        ind for ind in INDICATORS
        if target_slugs is None or ind.slug in target_slugs
    ]

    conn = macro_store.connect()
    ok_cnt = 0
    err_cnt = 0
    updated: list[dict[str, Any]] = []
    analyzed: list[str] = []
    summaries: list[dict[str, Any]] = []

    try:
        for ind in targets:
            summary: dict[str, Any] = {
                "slug": ind.slug,
                "name": ind.short_name,
                "changed": False,
                "analyzed": False,
                "error": None,
                "latest": None,
            }
            try:
                ind_id = macro_store.ensure_indicator(conn, ind)
                before = macro_store.get_latest_data(conn, ind_id)

                result = fetcher.fetch_indicator(ind.fetcher_key)
                for dp in result.history:
                    macro_store.save_data_point(
                        conn,
                        ind_id,
                        dp.date,
                        dp.value,
                        dp.period,
                        source_release_date=dp.release_date,
                    )

                sec = fetcher.fetch_secondary(ind.slug)
                if sec is not None:
                    macro_store.save_secondary(conn, ind.slug, sec)

                after = macro_store.get_latest_data(conn, ind_id)
                assert after is not None
                summary["latest"] = f"{after['date']}={after['value']}"
                changed = _is_changed(before, after)
                summary["changed"] = changed

                existing_analysis = macro_store.get_analysis_for_data_point(conn, after["id"])
                if not existing_analysis and llm_cfg and llm_cfg.get("key"):
                    hist = macro_store.get_historical_data(conn, ind_id, limit=2)
                    prev_value = hist[0]["value"] if len(hist) >= 2 else None
                    prev_date = hist[0]["date"] if len(hist) >= 2 else None
                    try:
                        text, model = analyzer.analyze(
                            ind,
                            after["value"],
                            after["date"],
                            prev_value=prev_value,
                            prev_date=prev_date,
                            cfg=llm_cfg,
                        )
                        macro_store.save_analysis(conn, ind_id, after["id"], text, model)
                        summary["analyzed"] = True
                        analyzed.append(ind.slug)
                    except Exception as exc:  # noqa: BLE001
                        if not quiet:
                            print(f"  [macro:{ind.slug}] LLM 解读失败：{type(exc).__name__}: {exc}"[:120])

                if changed:
                    updated.append(macro_store.build_indicator_dict(conn, ind, history_limit=6))
                ok_cnt += 1
            except Exception as exc:  # noqa: BLE001
                err_cnt += 1
                summary["error"] = f"{type(exc).__name__}: {exc}"[:160]
                if not quiet:
                    print(f"  [macro:{ind.slug}] 拉取失败：{summary['error']}")
            summaries.append(summary)
    finally:
        conn.close()

    return {
        "ok": ok_cnt,
        "failed": err_cnt,
        "updated": updated,
        "analyzed": analyzed,
        "summaries": summaries,
    }
