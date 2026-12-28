# -*- coding: utf-8 -*-
"""每日主流程：抓取 → 存档 → 补正文 → 分级 → 解读 S 级 → 生成日报。

用法：
    python -m policy_radar.daily            # 完整流程（会调大模型）
    python -m policy_radar.daily --no-llm   # 只采集和分级，不调模型
    python -m policy_radar.daily --days 3
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
import time
from datetime import date, datetime, timedelta

import httpx

from . import config, store
from .grade import cap as grade_items, grade_with_llm_meta
from .sources import SOURCES

sys.stdout.reconfigure(encoding="utf-8")


def decode(content: bytes) -> str:
    """中文站 charset 常标错：先 utf-8，再 gb18030。"""
    for enc in ("utf-8", "gb18030"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def dedup_media(conn, links: list, cutoff: str) -> list:
    """跨媒体源去重：同一条政策快讯若已在窗口内入库（如见闻与新浪同时推送），跳过重复。"""
    if not links:
        return links
    existing = [
        r[0] for r in conn.execute(
            "select title from news_items where published_at is null or published_at >= ?",
            (cutoff,),
        ).fetchall()
    ]
    out = []
    for link in links:
        if getattr(link, "trust", "official") != "media":
            out.append(link)
            continue
        t = (link.title or "").strip()
        dup = False
        for prev in existing:
            if not prev:
                continue
            if (len(t) >= 12 and (t in prev or prev in t)) or (
                difflib.SequenceMatcher(None, t, prev).ratio() >= 0.78
            ):
                dup = True
                break
        if not dup:
            out.append(link)
            existing.append(t)
    return out


def collect(conn, days: int) -> list[dict]:
    today = date.today()
    cutoff = (today - timedelta(days=days)).isoformat()
    # 低频源可能几周没新文件，这不算故障
    stale_cutoff = (today - timedelta(days=45)).isoformat()
    run_date = today.isoformat()
    results: list[dict] = []

    with httpx.Client(follow_redirects=True, timeout=config.TIMEOUT,
                      headers=config.HEADERS, trust_env=False) as client:
        for src in SOURCES:
            t0 = time.time()
            row = {"id": src.id, "name": src.name, "status": "ok", "fetched": 0,
                   "parsed": 0, "new": 0, "ms": 0, "note": "", "latest": None}
            try:
                docs = src.fetch(client)
                row["fetched"] = sum(len(d.content) for d in docs)
                for i, doc in enumerate(docs):
                    sid = src.id if i == 0 else f"{src.id}_p{i + 1}"
                    store.save_raw(conn, sid, doc.url, doc.status, doc.content, doc.ext)

                links = src.parse_pages([decode(d.content) for d in docs])
                row["parsed"] = len(links)
                dated = [x.published_at for x in links if x.published_at]
                row["latest"] = max(dated) if dated else None

                kept = [x for x in links
                        if x.published_at is None or x.published_at >= cutoff]
                kept = dedup_media(conn, kept, cutoff)
                row["new"] = store.upsert_news(conn, src.name, kept)

                if not links:
                    row["status"] = "empty"
                    row["note"] = "解析出 0 条，页面结构可能已变"
                elif row["latest"] and row["latest"] < stale_cutoff:
                    row["status"] = "stale"
                    row["note"] = f"最新条目停在 {row['latest']}"
            except Exception as exc:  # noqa: BLE001
                row["status"] = "error"
                row["note"] = f"{type(exc).__name__}: {exc}"[:160]
            row["ms"] = int((time.time() - t0) * 1000)
            store.record_health(conn, src.id, run_date, row["status"],
                                row["fetched"], row["parsed"], row["new"], row["note"])
            results.append(row)
            print(f"[{row['status']:<5}] {src.name:<22} "
                  f"解析={row['parsed']:<4} 新增={row['new']:<3} {row['ms']}ms")
    return results


def _join(lines: list[str]) -> str:
    """拼成 Markdown，顺手把多余空行压掉。"""
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


def _health_block(results: list[dict], anomalies: list[dict]) -> list[str]:
    """源健康放最后：正常时一行，异常时才展开。读者先看政策，再看运维。"""
    if not anomalies:
        latest = max((r.get("latest") or "" for r in results), default="")
        return ["---", "", f"*源 {len(results)}/{len(results)} 正常 · "
                           f"最新条目 {latest or '—'}*", ""]

    lines = ["---", "", "## 源健康", "",
             "| 源 | 状态 | 解析 | 新增 | 最新条目 | 耗时 | 备注 |",
             "|---|---|---|---|---|---|---|"]
    for r in results:
        flag = {"ok": "✅", "empty": "❌", "stale": "⚠️"}.get(r["status"], "❌")
        lines.append(f"| {r['name']} | {flag} {r['status']} | {r['parsed']} | "
                     f"{r['new']} | {r.get('latest') or '—'} | {r['ms']}ms | {r['note']} |")
    lines += ["", "> ⚠️ 需检查："
              + "、".join(f"{r['name']}（{r['status']}）" for r in anomalies), ""]
    return lines


def render(conn, results: list[dict], days: int, graded: list, briefs: dict,
           headline: dict | None = None) -> str:
    headline = headline or {}
    today = date.today()
    run_date = today.isoformat()
    total_new = sum(r["new"] for r in results)
    anomalies = [r for r in results if r["status"] != "ok"]

    s_items = [(i, g) for i, g in graded if g == "S"]
    a_items = [(i, g) for i, g in graded if g == "A"]
    b_items = [(i, g) for i, g in graded if g == "B"]
    visible = len(s_items) + len(a_items) + len(b_items)

    out: list[str] = [f"# {run_date} 政策纪要", ""]
    if headline.get("headline"):
        out += [f"> **{headline['headline']}**", ""]
        if headline.get("why"):
            out += [f"*{headline['why']}*", ""]

    out += [f"窗口 {days} 天 · 共 {visible} 条（S {len(s_items)} / A {len(a_items)}"
            f" / B {len(b_items)}）· 本次新增 {total_new} 条", ""]

    if not graded:
        out += ["_本次窗口内没有抓到任何条目。_", ""]
        out += _health_block(results, anomalies)
        return _join(out)

    if visible == 0:
        out += ["_本次窗口内没有达到关注标准的政策条目。_", ""]
        out += _health_block(results, anomalies)
        return _join(out)

    if s_items:
        out += ["", "## S 级", ""]
        for it, _g in s_items:
            out += [f"### {it['title']}", "",
                    f"*{it['published_at'] or '日期未知'} · {it['source_name']} · "
                    f"[原文]({it['url']})*", ""]
            text = (briefs.get(it["id"]) or "").strip()
            out += [text if text else "_（未生成解读）_", ""]

    if a_items:
        out += ["## A 级", ""]
        for it, _g in a_items:
            doc = f" `{it['doc_no']}`" if it["doc_no"] else ""
            out.append(f"- **{it['published_at'] or '—'}** [{it['title']}]({it['url']})"
                       f"{doc} — *{it['source_name']}*")
        out.append("")

    if b_items:
        out += [f"<details><summary>B 级（{len(b_items)} 条，例行公告与解读类）</summary>", ""]
        for it, _g in b_items:
            out.append(f"- {it['published_at'] or '—'} [{it['title']}]({it['url']}) "
                       f"— *{it['source_name']}*")
        out += ["", "</details>", ""]

    out += _health_block(results, anomalies)
    return _join(out)


def _parse_digest_json(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return None
    if isinstance(parsed, dict) and (parsed.get("headline") or "").strip():
        return parsed
    return None


def _item_pub_date(it) -> str:
    val = it["published_at"] if not isinstance(it, dict) else it.get("published_at")
    return (val or "")[:10]


def generate_daily_headline(conn, cfg: dict | None, day_str: str,
                            graded: list, briefs: dict,
                            quiet: bool = False) -> dict:
    """按日生成核心判断：当日有 S 级解读用 S 级，否则用当日 A 级精选兜底。"""
    from . import interpret

    if not cfg or not day_str:
        return {}
    day_s = [
        it for it, g in graded
        if g == "S" and _item_pub_date(it) == day_str and (briefs.get(it["id"]) or "").strip()
    ]
    day_a = [
        it for it, g in graded
        if g == "A" and _item_pub_date(it) == day_str
    ]
    if day_s:
        tier = "S"
        pool = sorted(day_s, key=lambda x: x["id"])
        fp_src = "S|" + "|".join(str(it["id"]) for it in pool) + "|" + interpret.BRIEF_VERSION
    elif day_a:
        tier = "A"
        pool = interpret.select_headline_a_items(day_a)
        fp_src = "A|" + "|".join(str(it["id"]) for it in pool) + "|" + interpret.HEADLINE_A_VERSION
    else:
        return {}

    fingerprint = hashlib.sha1(fp_src.encode()).hexdigest()[:12]
    cached = _parse_digest_json(store.get_digest(conn, day_str, fingerprint))
    if cached:
        if not quiet:
            print(f"一句话判断（{day_str} · {tier} 级）：命中缓存")
        return cached
    try:
        headline, _usage = interpret.make_headline(
            cfg, pool, briefs if tier == "S" else None, tier=tier
        )
        if isinstance(headline, dict) and (headline.get("headline") or "").strip():
            headline.setdefault("basis", tier)
            store.save_digest(conn, day_str, fingerprint,
                              json.dumps(headline, ensure_ascii=False))
            if not quiet:
                print(f"一句话判断（{day_str} · {tier} 级）：{headline.get('headline', '')[:44]}")
            return headline
    except Exception as exc:  # noqa: BLE001
        if not quiet:
            print(f"一句话判断失败（{day_str} · {tier} 级）：{type(exc).__name__}: {exc}"[:110])
    return {}


def backfill_missing_headlines(conn, cfg: dict | None, graded: list, briefs: dict,
                               exclude_day: str | None = None,
                               quiet: bool = False) -> int:
    """补齐回看窗口内尚无核心判断且存在 S/A 级条目的历史日期。"""
    if not cfg:
        return 0
    days = sorted(
        {
            d for it, g in graded
            if g in ("S", "A") and len((d := _item_pub_date(it))) == 10 and d != exclude_day
        },
        reverse=True,
    )
    filled = 0
    for d in days:
        if store.get_digest_for_date(conn, d):
            continue
        res = generate_daily_headline(conn, cfg, d, graded, briefs, quiet=quiet)
        if res.get("headline"):
            filled += 1
    return filled


def main() -> int:
    ap = argparse.ArgumentParser(description="政策雷达 · 每日采集")
    ap.add_argument("--days", type=int, default=config.LOOKBACK_DAYS)
    ap.add_argument("--enrich-limit", type=int, default=60)
    ap.add_argument("--no-llm", action="store_true", help="不调大模型，只采集和分级")
    ap.add_argument("--no-stocks", action="store_true", help="跳过自选股同步")
    ap.add_argument("--no-macro", action="store_true", help="跳过宏观经济指标同步")
    ap.add_argument("--notify", action="store_true", help="生成后推送到微信")
    args = ap.parse_args()

    started = datetime.now()
    today = date.today()
    cutoff = (today - timedelta(days=args.days)).isoformat()
    conn = store.connect()

    results = collect(conn, args.days)

    pending = store.items_without_body(conn, args.enrich_limit)
    if pending:
        from .enrich import fetch_bodies
        print(f"\n补抓正文 {len(pending)} 条…")
        ok, attach_only, short, failed = fetch_bodies(conn, pending, quiet=True)
        print(f"  正文 {ok} / 仅附件 {attach_only} / 过短 {short} / 失败 {failed}")

    # 分级：有模型配置时由大模型结合「是否关注政策 + 影响强度」判定，并保存赛道与一句话理由
    from . import interpret
    cfg = None if args.no_llm else interpret.load_llm_config()
    rows = store.items_between(conn, cutoff, today.isoformat())
    if cfg and cfg.get("key"):
        graded_meta = grade_with_llm_meta(rows, cfg, only_ungraded=True)
        for it, g, meta in graded_meta:
            store.set_grade(
                conn,
                it["id"],
                g,
                topic=meta.get("topic", ""),
                reason=meta.get("reason", ""),
            )
        graded = [(it, g) for it, g, _m in graded_meta]
    else:
        graded = grade_items(rows)
        for it, g in graded:
            store.set_grade(conn, it["id"], g)
    n_s = sum(1 for _i, g in graded if g == "S")
    n_a = sum(1 for _i, g in graded if g == "A")
    n_b = sum(1 for _i, g in graded if g == "B")
    n_d = sum(1 for _i, g in graded if g == "D")
    print(f"\n分级：S {n_s} / A {n_a} / B {n_b} / 丢弃 {n_d}")

    # S 级短快讯按需反查政府网官方原文
    short_s = [it for it, g in graded
               if g == "S" and len((it["body"] or "").strip()) < 500]
    if short_s:
        from .enrich import lookup_official_bodies
        print(f"反查 {len(short_s)} 条 S 级官方原文…")
        updated = lookup_official_bodies(conn, short_s)
        if updated:
            graded = [
                (store.get_item(conn, it["id"]) or it if it["id"] in updated else it, g)
                for it, g in graded
            ]

    # 只给 S 级跑解读
    briefs = store.briefs_for(conn, interpret.BRIEF_VERSION)
    need = [it for it, g in graded if g == "S" and not (briefs.get(it["id"]) or "").strip()]

    if need and cfg:
        print(f"解读 {len(need)} 条 S 级…")
        for it in need:
            try:
                r = interpret.run(conn, it, brief=True, cfg=cfg)
                briefs[it["id"]] = r["text"]
                st = r["stats"]
                print(f"  ✓ {it['title'][:28]:<30} 校验 {st['cited']}/{st['total']}")
            except Exception as exc:  # noqa: BLE001
                print(f"  ✗ {it['title'][:28]:<30} {type(exc).__name__}: {exc}"[:110])
    elif need:
        print("已跳过解读（--no-llm）")

    # 一句话判断：当日有 S 级用 S 级解读，无 S 级用当日 A 级精选兜底；并补齐窗口内缺失日期
    headline = generate_daily_headline(conn, cfg, today.isoformat(), graded, briefs)
    if cfg:
        filled = backfill_missing_headlines(
            conn, cfg, graded, briefs, exclude_day=today.isoformat()
        )
        if filled:
            print(f"已补齐 {filled} 天历史核心判断")

    text = render(conn, results, args.days, graded, briefs, headline)

    day_dir = store.ensure_dir(config.ARCHIVE / today.isoformat())
    brief = day_dir / "brief.md"
    brief.write_text(text, encoding="utf-8")

    failed = [r for r in results if r["status"] == "error"]
    print(f"\n日报已生成：{brief}  （耗时 {(datetime.now() - started).seconds}s，"
          f"失败源 {len(failed)}）")

    if not args.no_stocks:
        from . import stocks
        newly_added: list[str] = []
        try:
            newly_added = stocks.sync_watchlist_file(conn)
        except Exception as exc:  # noqa: BLE001
            print(f"自选股清单同步失败：{type(exc).__name__}: {exc}"[:140])

        if newly_added:
            print(f"\n回补新增自选股近 30 天公告与 14 天新闻（{len(newly_added)} 只）…")
            try:
                stocks.sync_stocks(conn, codes=newly_added, ann_days=30, news_days=14,
                                   rebuild_site=False)
            except Exception as exc:  # noqa: BLE001
                print(f"新增自选股回补失败：{type(exc).__name__}: {exc}"[:140])

        wl = store.list_watchlist(conn)
        if wl:
            print(f"\n同步自选股（{len(wl)} 只）…")
            try:
                stocks.sync_stocks(conn, ann_days=args.days, news_days=args.days,
                                   rebuild_site=False)
            except Exception as exc:  # noqa: BLE001
                print(f"自选股同步失败：{type(exc).__name__}: {exc}"[:140])

    macro_updates: list[dict] = []
    if not args.no_macro:
        from . import macro
        print("\n同步宏观经济指标…")
        try:
            mres = macro.sync(no_llm=args.no_llm, cfg=cfg)
            macro_updates = [x for x in mres.get("updated", []) if x.get("frequency") != "daily"]
            print(
                f"  成功 {mres['ok']} / 失败 {mres['failed']}"
                f" / 新发布 {len(macro_updates)} / 新解读 {len(mres['analyzed'])}"
            )
        except Exception as exc:  # noqa: BLE001
            print(f"宏观指标同步失败：{type(exc).__name__}: {exc}"[:140])

    try:
        from . import site
        out_html = site.build(days=max(60, args.days))
        print(f"网页已更新：{out_html}（{out_html.stat().st_size // 1024} KB）")
    except Exception as exc:  # noqa: BLE001
        print(f"网页更新失败：{type(exc).__name__}: {exc}"[:140])

    if args.notify:
        from . import notify
        try:
            res = notify.push(brief, macro_updates=macro_updates)
            state = "成功" if res.get("ok") else f"失败（{res.get('detail', '')[:80]}）"
            print(f"微信推送：{res.get('provider')} {state}")
        except Exception as exc:  # noqa: BLE001
            print(f"微信推送失败：{type(exc).__name__}: {exc}"[:140])

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
