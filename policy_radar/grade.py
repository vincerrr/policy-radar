# -*- coding: utf-8 -*-
"""分级：决定哪条值得花一次大模型调用。

S = 单独成节，跑完整解读（每天最多 3 条，硬约束）
A = 进列表，带一行说明
B = 只列标题

分级看两件事：谁发的、标题里有没有"改变规则"的词。
不看正文长度——长不等于重要。
"""
from __future__ import annotations

S_STRONG = ("意见", "决定", "规划", "纲要", "方案", "条例", "通知")
A_DOC = ("令", "办法", "规定", "意见", "通知", "规则", "指引")
PBC_STRONG = ("降准", "降息", "存款准备金", "政策利率", "LPR", "再贷款")
MAX_S = 3
VALID_GRADES = ("S", "A", "B", "D")
BATCH_SIZE = 30


def grade(item) -> str:
    src = item["source_id"]
    title = item["title"] or ""

    if src == "gov_zuixin":
        return "S" if any(w in title for w in S_STRONG) else "A"

    if src == "pbc_omo":
        # 例行公开市场操作是 B；带政策动作的才是 S
        return "S" if any(w in title for w in PBC_STRONG) else "B"

    if src == "pbc_news":
        # 新闻发布里既有行长会见（A），也有政策公告（S）
        return "S" if any(w in title for w in PBC_STRONG) else "A"

    if src == "ndrc_rules":
        if "答记者问" in title:
            return "B"
        return "A" if any(w in title for w in A_DOC) else "B"

    if src == "mof_policy":
        # 财政部「政策发布」本身就是筛过的政策频道，没有例行公告这一说；
        # 曾经按关键词判断，结果"关于调整税收政策的公告"被判成 B，等于漏掉一条政策。
        return "A"

    if src in ("wscn_live", "sina_live", "cls_live"):
        # 媒体只做发现：它快，但常常没有原文，所以永远是 A，不进 S 级。
        # S 级必须能引官方原文，否则解读就只能引一句快讯。
        return "A"

    return "B"


def cap(items: list) -> list[tuple[object, str]]:
    """给一批条目分级，并把 S 级压到 MAX_S 条。

    超出时保留日期最新的；同日则保留标题更长的（信息量更大的）。
    """
    graded = [(it, grade(it)) for it in items]
    s_items = [x for x in graded if x[1] == "S"]
    if len(s_items) <= MAX_S:
        return graded

    s_items.sort(key=lambda x: (x[0]["published_at"] or "", len(x[0]["title"] or "")),
                 reverse=True)
    keep = {id(x[0]) for x in s_items[:MAX_S]}
    return [(it, g if (g != "S" or id(it) in keep) else "A") for it, g in graded]


GRADE_SYSTEM = """你是专注 A 股与宏观资产配置的中国政策编辑，负责对采集到的快讯/文件进行相关性筛选与分级。

【只关注以下 4 大方向】
1. 宏观货币与财政：降准降息、LPR/政策利率、汇率/跨境资金、国债/专项债、财政补贴/以旧换新、化债、政治局会议/中央经济工作会议/国常会重大经济定调。
2. 资本市场与金融监管：证监会/交易所/金融监管总局关于 IPO、并购重组、分红减持、险资/社保等中长期资金入市、量化/融券/衍生品监管等制度变化。
3. 7 大重点产业政策（仅限国家级或风向标意义的实质性政策）：AI/算力/半导体、新能源/电力、医药、消费、地产、汽车、互联网。
4. 海外重大宏观与贸易政策：美联储利率决议/缩表/政策转向、中美关税/出口管制/实体清单/反制、影响全球流动性或中国核心产业链的海外重大政策。

【必须判为不相关 / 丢弃（is_relevant_policy=false 或 impact<=2）】
- 个股/公司公告、项目备案、中标、高新技术企业认定、业绩预告、增减持
- 券商/期货/机构研报、行情点评（如“XX证券：…”、“XX期货：…”）、纯股市盘面播报（如“美股休市…”）、市场传闻
- 无实质政策动作的常规外交记者会
- 省市级月度工业/社零/投资/CPI 等常规统计数据播报
- 非上述 7 大重点赛道的细分规划或行业通告（如港口多式联运、农林水利、一般基建、物流等）
- 执法典型案例、食品安全、燃气安全、电力违规通报、产品抽检
- 彩票销售、节假日休市安排、人大委员长会议会期通告
- 央行代理发行库/现金交取等内部操作细则、常规每日逆回购操作、纯人事任免、礼节性会见/调研/座谈

【影响强度 impact (1-5)】
- 5（仅此档进 S 级）：足以显著影响大盘、利率汇率中枢或重塑 7 大重点赛道整体景气度/估值逻辑的重大政策。宁缺毋滥，常规日子没有此类大事时绝不勉强给 5 分，允许 0 条 5 分。
- 4（进 A 级）：关注范围内部委/央行/监管或一线城市实质性专项政策、重要征求意见稿、明确影响 7 大重点行业供需/补贴/监管预期的政策，或美联储/中美贸易重要动态。
- 3（进 B 级）：关注范围内的次级政策动态、局部试点、答记者问、阶段性吹风或细分配套细则。
- 2（丢弃 D 级）：边缘相关、例行/程序性公告或影响极小的地方消息。
- 1（丢弃 D 级）：非政策噪音、个股新闻、机构观点、纯行情播报、地方数据播报或非关注行业动态。

【topic 字段只能从以下短标签中选 1 个】
宏观货币 / 财政政策 / 资本市场 / AI/算力/半导体 / 新能源/电力 / 医药 / 消费 / 地产 / 汽车 / 互联网 / 海外宏观/贸易 / 其他

【reason 字段要求】
用 15-35 字高度概括“政策核心动作 + 市场影响”，简洁客观，不要空话。

只输出一个 JSON 对象，格式如下，不要 Markdown 代码块或额外解释：
{"items": [{"id": 1, "is_relevant_policy": true, "impact": 4, "topic": "新能源/电力", "reason": "一句话理由"}]}"""


def _row_get(row, key: str, default=None):
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return default


def _apply_s_cap(graded: list[tuple[object, str]],
                 impacts: dict[int, int] | None = None) -> list[tuple[object, str]]:
    s_items = [x for x in graded if x[1] == "S"]
    if len(s_items) <= MAX_S:
        return graded
    impacts = impacts or {}
    s_items.sort(
        key=lambda x: (
            impacts.get(_row_get(x[0], "id"), 0),
            _row_get(x[0], "published_at") or "",
            len(_row_get(x[0], "title") or ""),
        ),
        reverse=True,
    )
    keep = {id(x[0]) for x in s_items[:MAX_S]}
    return [(it, g if (g != "S" or id(it) in keep) else "A") for it, g in graded]


def grade_with_llm_meta(items: list, cfg: dict | None,
                        only_ungraded: bool = False) -> list[tuple[object, str, dict]]:
    """用大模型判定 S/A/B/D，同时返回赛道 topic 与一句话理由 reason。"""
    if not items:
        return []
    if not cfg or not cfg.get("key"):
        return [(it, g, {}) for it, g in cap(items)]

    targets = [it for it in items if not only_ungraded or _row_get(it, "grade") not in VALID_GRADES]
    scores: dict[int, tuple[bool, int, dict]] = {}
    batch_errors = 0
    num_batches = 0

    if targets:
        from .interpret import call_llm, parse_json

        for start in range(0, len(targets), BATCH_SIZE):
            batch = targets[start:start + BATCH_SIZE]
            num_batches += 1
            lines = []
            for it in batch:
                iid = _row_get(it, "id")
                title = (_row_get(it, "title") or "").strip()
                pub = _row_get(it, "published_at") or "日期未知"
                src = _row_get(it, "source_name") or _row_get(it, "source_id") or ""
                body = (_row_get(it, "body") or "").strip()[:240].replace("\n", " ")
                tags = (_row_get(it, "source_tags") or "").strip()
                imp_hint = int(_row_get(it, "importance") or 0)
                extra = ""
                if tags:
                    extra += f" | 标签：{tags}"
                if imp_hint >= 2:
                    extra += f" | 媒体重要度：{imp_hint}"
                lines.append(f"- id={iid} | {pub} | {src}{extra} | 标题：{title} | 摘要：{body}")

            user_prompt = "请对以下条目逐条评分：\n" + "\n".join(lines)
            try:
                content, _usage = call_llm(cfg, GRADE_SYSTEM, user_prompt,
                                           timeout=90, max_tokens=4500)
                parsed = parse_json(content)
                for entry in parsed.get("items", []):
                    eid = entry.get("id")
                    if eid is None:
                        continue
                    raw_flag = (entry.get("is_relevant_policy")
                                if "is_relevant_policy" in entry
                                else entry.get("is_official_policy"))
                    is_pol = bool(raw_flag)
                    try:
                        imp = int(entry.get("impact") or 0)
                    except (TypeError, ValueError):
                        imp = 0
                    meta = {
                        "topic": str(entry.get("topic") or "").strip(),
                        "reason": str(entry.get("reason") or "").strip(),
                    }
                    scores[int(eid)] = (is_pol, imp, meta)
            except Exception as exc:  # noqa: BLE001
                print(f"  分级批次失败：{type(exc).__name__}: {exc}"[:110])
                batch_errors += 1

        if num_batches > 0 and batch_errors == num_batches:
            return [(it, g, {}) for it, g in cap(items)]

    graded_pairs: list[tuple[object, str]] = []
    meta_by_id: dict[int, dict] = {}
    impacts: dict[int, int] = {}
    for it in items:
        iid = _row_get(it, "id")
        existing = _row_get(it, "grade")
        if only_ungraded and existing in VALID_GRADES:
            graded_pairs.append((it, existing))
            meta_by_id[iid] = {
                "topic": str(_row_get(it, "topic") or "").strip(),
                "reason": str(_row_get(it, "grade_reason") or "").strip(),
            }
            continue
        if iid in scores:
            is_pol, imp, meta = scores[iid]
            impacts[iid] = imp
            meta_by_id[iid] = meta
            if is_pol and imp >= 5:
                g = "S"
            elif is_pol and imp == 4:
                g = "A"
            elif is_pol and imp == 3:
                g = "B"
            else:
                g = "D"
            graded_pairs.append((it, g))
        else:
            graded_pairs.append((it, grade(it)))
            meta_by_id[iid] = {}

    capped = _apply_s_cap(graded_pairs, impacts)
    return [(it, g, meta_by_id.get(_row_get(it, "id"), {})) for it, g in capped]


def grade_with_llm(items: list, cfg: dict | None,
                   only_ungraded: bool = False) -> list[tuple[object, str]]:
    """用大模型结合「是否关注政策 + 影响强度」判定 S/A/B/D，失败时回退规则分级。"""
    return [(it, g) for it, g, _meta in grade_with_llm_meta(items, cfg, only_ungraded=only_ungraded)]


def regrade_db(conn, days: int = 60, cfg: dict | None = None,
               only_kept: bool = False) -> dict:
    """按新标准分天重评历史入库条目，清理无 S/A 级或已降级日期的过期核心判断。"""
    from collections import Counter, defaultdict
    from datetime import date, timedelta

    from . import interpret, store

    llm_cfg = cfg if cfg is not None else interpret.load_llm_config()
    if not llm_cfg or not llm_cfg.get("key"):
        raise RuntimeError("缺少 LLM API 配置（GLM_API_KEY / .env），无法执行大模型重评")

    today = date.today()
    cutoff = (today - timedelta(days=days)).isoformat()
    all_rows = store.items_between(conn, cutoff, today.isoformat())
    rows = [r for r in all_rows if (r["grade"] or "") != "D"] if only_kept else all_rows

    before = Counter((r["grade"] or "未评") for r in rows)
    by_day: dict[str, list] = defaultdict(list)
    for r in rows:
        day_key = (r["published_at"] or "")[:10] or "未知"
        by_day[day_key].append(r)

    after: Counter = Counter()
    kept_s: list[tuple[str, str]] = []
    cleared_digests = 0

    for day_key in sorted(by_day, reverse=True):
        day_rows = by_day[day_key]
        graded = grade_with_llm_meta(day_rows, llm_cfg, only_ungraded=False)
        day_s = 0
        day_a = 0
        for it, g, meta in graded:
            store.set_grade(
                conn,
                it["id"],
                g,
                topic=meta.get("topic", ""),
                reason=meta.get("reason", ""),
            )
            after[g] += 1
            if g == "S":
                day_s += 1
                kept_s.append((day_key, it["title"]))
            elif g == "A":
                day_a += 1
        if day_key != "未知":
            if day_s == 0 and day_a == 0:
                cur = conn.execute("delete from daily_digests where run_date = ?", (day_key,))
                if cur.rowcount:
                    cleared_digests += cur.rowcount
                    conn.commit()
            elif day_s == 0 and day_a > 0:
                import json as _json
                stale_fps = []
                for fp, out in conn.execute(
                    "select fingerprint, output from daily_digests where run_date = ?",
                    (day_key,),
                ).fetchall():
                    try:
                        parsed = _json.loads(out or "")
                    except (ValueError, TypeError):
                        parsed = {}
                    if not isinstance(parsed, dict) or parsed.get("basis") != "A":
                        stale_fps.append(fp)
                for fp in stale_fps:
                    conn.execute(
                        "delete from daily_digests where run_date = ? and fingerprint = ?",
                        (day_key, fp),
                    )
                    cleared_digests += 1
                if stale_fps:
                    conn.commit()
        print(f"  [{day_key}] {len(day_rows):3d} 条 -> "
              f"S {day_s} / A {day_a} "
              f"/ B {sum(1 for _i, g, _m in graded if g == 'B')} "
              f"/ D {sum(1 for _i, g, _m in graded if g == 'D')}")

    return {
        "total": len(rows),
        "before": dict(before),
        "after": dict(after),
        "kept_s": kept_s,
        "cleared_digests": cleared_digests,
    }


def main() -> int:
    import argparse
    import sys

    from . import store

    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="政策分级与重评工具")
    ap.add_argument("--regrade", action="store_true", help="按新标准重评历史入库条目")
    ap.add_argument("--days", type=int, default=60, help="重评回看天数")
    ap.add_argument("--only-kept", action="store_true", help="仅重评当前非 D 级（S/A/B/未评）条目")
    args = ap.parse_args()

    if not args.regrade:
        ap.print_help()
        return 1

    conn = store.connect()
    try:
        res = regrade_db(conn, days=args.days, only_kept=args.only_kept)
    finally:
        conn.close()

    print(f"\n重评完成（共 {res['total']} 条）")
    print(f"  重评前：{res['before']}")
    print(f"  重评后：{res['after']}")
    print(f"  清理过期核心判断日期数：{res['cleared_digests']}")
    if res["kept_s"]:
        print("\n保留的 S 级条目：")
        for day_key, title in res["kept_s"]:
            print(f"  - [{day_key}] {title}")
    else:
        print("\n保留的 S 级条目：0 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
