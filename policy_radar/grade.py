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

    if src == "wscn_live":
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


GRADE_SYSTEM = """你是中国宏观政策编辑，负责对采集到的政策快讯/文件进行分级。

请根据每条信息的「是否为官方政策」与「政策影响强度」打分：
1. is_official_policy (bool)：是否为官方机构（国务院、部委、央行、监管机构、全国人大等）发布的实质性政策、法规、工具或政策表态。
   - 排除：市场传闻、机构观点、个股/公司新闻、纯人事/礼节性会见、常规公开市场逆回购操作。
2. impact (int, 1-5)：政策影响强度。
   - 5：全国性重大宏观/制度变革，或降准、降息、重大财政工具等改变规则或价格中枢的政策；
   - 4：重要部委出台的新规/方案/专项政策，具有跨行业或明显市场影响；
   - 3：一般性部门政策、行业标准、局部或常规工作部署；
   - 2：例行公告、答记者问、调研动态、局部执行结果；
   - 1：非政策信息或纯程序性通知。

只输出一个 JSON 对象，格式如下，不要 Markdown 代码块或额外解释：
{"items": [{"id": 1, "is_official_policy": true, "impact": 4, "reason": "一句话理由"}]}"""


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


def grade_with_llm(items: list, cfg: dict | None,
                   only_ungraded: bool = False) -> list[tuple[object, str]]:
    """用大模型结合「是否官方政策 + 影响强度」判定 S/A/B，失败时回退规则分级。"""
    if not items:
        return []
    if not cfg or not cfg.get("key"):
        return cap(items)

    targets = [it for it in items if not only_ungraded or not _row_get(it, "grade")]
    scores: dict[int, tuple[bool, int]] = {}

    if targets:
        from .interpret import call_llm, parse_json

        lines = []
        for it in targets:
            iid = _row_get(it, "id")
            title = (_row_get(it, "title") or "").strip()
            pub = _row_get(it, "published_at") or "日期未知"
            src = _row_get(it, "source_name") or _row_get(it, "source_id") or ""
            body = (_row_get(it, "body") or "").strip()[:240].replace("\n", " ")
            lines.append(f"- id={iid} | {pub} | {src} | 标题：{title} | 摘要：{body}")

        user_prompt = "请对以下条目逐条评分：\n" + "\n".join(lines)
        try:
            content, _usage = call_llm(cfg, GRADE_SYSTEM, user_prompt,
                                       timeout=90, max_tokens=1500)
            parsed = parse_json(content)
            for entry in parsed.get("items", []):
                eid = entry.get("id")
                if eid is None:
                    continue
                is_pol = bool(entry.get("is_official_policy"))
                try:
                    imp = int(entry.get("impact") or 0)
                except (TypeError, ValueError):
                    imp = 0
                scores[int(eid)] = (is_pol, imp)
        except Exception:  # noqa: BLE001
            return cap(items)

    graded: list[tuple[object, str]] = []
    impacts: dict[int, int] = {}
    for it in items:
        iid = _row_get(it, "id")
        existing = _row_get(it, "grade")
        if only_ungraded and existing in ("S", "A", "B"):
            graded.append((it, existing))
            continue
        if iid in scores:
            is_pol, imp = scores[iid]
            impacts[iid] = imp
            if is_pol and imp >= 4:
                g = "S"
            elif is_pol:
                g = "A"
            else:
                g = "B"
            graded.append((it, g))
        else:
            graded.append((it, grade(it)))

    return _apply_s_cap(graded, impacts)
