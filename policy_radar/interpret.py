# -*- coding: utf-8 -*-
"""政策解读：把一份政策原文变成结构化解读。

三条硬规则（对应设计文档 §6.5）：
1. 每条判断必须带"逐字摘自原文"的 quote，引用校验在本地做，不信模型给的偏移；
2. 校验不过的判断标记为 invalid，渲染时不显示；
3. 没有历史对照材料时，模型必须写"未提供历史对照"，而不是编一个。

用法：
    python -m policy_radar.interpret              # 解读正文最长且未解读的一条
    python -m policy_radar.interpret --news-id 3
    python -m policy_radar.interpret --dry-run    # 只看 prompt，不调模型
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

import httpx

from . import config, store

sys.stdout.reconfigure(encoding="utf-8")

PROMPT_VERSION = "policy-v1"
BRIEF_VERSION = "policy-v1-brief"
MAX_BODY_CHARS = 8000

BRIEF_SYSTEM = """你是一位中国宏观政策研究员。读者没时间读原文，你要用 350-450 字说清这份文件。

要求：
1. 只依据原文。不得引入原文里没有的事实、数字、机构、日期、文件名。
2. 就写四段，不写标题、不写小标题、不用表格、不用列表，连贯的散文：
   第一段：这份文件改变了什么规则、口径或工具；
   第二段：它通过什么路径起作用，传导到谁身上；
   第三段：谁受益、谁承压，多久能看出来；
   第四段：文件没说清的地方，接下来要盯什么。
3. 原文没写的，明确说"文件没有说明"，不要用常识填补。
4. 直接输出正文。不要开场白，不要"这份文件……"式的起手。
5. 引号只用来逐字引用原文里的表述。要强调或概括时不要加引号——
   引号一旦用于自己的措辞，读者就无法分辨哪句是原文、哪句是你的话。"""

SYSTEM = """你是一位中国宏观政策研究员，任务是读懂一份政策文件并输出结构化解读。

铁律：
1. 只能依据用户提供的原文。不得引入原文里没有的事实、数字、机构、日期、文件名。
2. claims 里每一条都必须给出一段"逐字摘自原文"的 quote（连续片段，不改字、不加省略号）。
   找不到原文依据的判断，不要写进 claims，写进 uncertainties。
3. 没有提供历史对照材料时，different_from_last_time 必须写"未提供历史对照"，不要凭记忆编。
4. affected 是推断，不是原文；basis 要说明依据来自原文哪一点，或标注"一般推论"。
5. 只输出一个 JSON 对象。不要 Markdown 代码块，不要任何解释文字。"""

USER_TEMPLATE = """【文件标题】{title}
【发文单位】{issuer}
【文号】{doc_no}
【发布日期】{published}
【原文】
{body}

请输出如下 JSON（字段含义见注释，注释不要出现在输出里）：

{{
  "what_changed": "一句话说清这份文件改变了什么规则、口径或工具",
  "policy_type": "产业政策 / 货币政策 / 财政政策 / 监管 / 贸易 / 其他",
  "issuer": "原文里的发文单位",
  "claims": [
    {{"type": "fact", "text": "一条事实判断", "quote": "逐字摘自原文的片段"}}
  ],
  "mechanism": [
    {{"step": 1, "from": "起点", "to": "结果"}}
  ],
  "affected": [
    {{"target": "受影响的对象", "direction": "利好 / 利空 / 中性",
      "horizon": "时间维度", "confidence": 0.0, "basis": "依据"}}
  ],
  "different_from_last_time": "与同类政策相比不同在哪；没有材料就写'未提供历史对照'",
  "uncertainties": ["原文没有说清、需要后续观察的地方"],
  "watch_next": ["接下来值得盯的具体动作或指标"],
  "confidence": "high / medium / low"
}}

要求：
- claims 给 4-8 条，type 用 fact 或 inference；
- mechanism 给 2-5 步，每步都要能对上原文；
- affected 给 2-5 条，confidence 用 0.0-1.0；
- 全文不知道的，宁可少写。"""


# ---------------------------------------------------------------- 配置

def load_llm_config() -> dict:
    """从 .env 与环境变量读配置，环境变量优先，兼容无 key 的情况。"""
    env: dict[str, str] = {}
    for path in (Path("china-macro-report/.env"), config.ROOT / ".env", Path(".env")):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if v or k not in env:
                env[k] = v
        break
    for key in ("GLM_API_KEY", "GLM_MODEL", "GLM_API_BASE"):
        if os.environ.get(key):
            env[key] = os.environ[key].strip()
    return {
        "key": env.get("GLM_API_KEY", ""),
        "model": env.get("GLM_MODEL", ""),
        "base": env.get("GLM_API_BASE", "https://ark.cn-beijing.volces.com/api/v3/"),
    }


# ---------------------------------------------------------------- 调用

def build_prompt(item) -> tuple[str, str]:
    body = (item["body"] or "")[:MAX_BODY_CHARS]
    user = USER_TEMPLATE.format(
        title=item["title"],
        issuer="见原文（请从原文识别发文机关，不要照抄此处）",
        doc_no=item["doc_no"] or "未提供",
        published=item["published_at"] or "未提供",
        body=body,
    )
    return SYSTEM, user


def call_llm(cfg: dict, system: str, user: str, timeout: int = 180,
             max_tokens: int = 2500) -> tuple[str, dict]:
    if not cfg["key"]:
        raise RuntimeError("未找到 GLM_API_KEY（检查 china-macro-report/.env）")
    url = cfg["base"].rstrip("/") + "/chat/completions"
    payload = {
        "model": cfg["model"],
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": 0.3,
        "max_tokens": max_tokens,
    }
    if "generativelanguage.googleapis.com" in url:
        payload["reasoning_effort"] = "low"
    headers = {"Authorization": f"Bearer {cfg['key']}",
               "Content-Type": "application/json"}
    r = httpx.post(url, headers=headers, json=payload, timeout=timeout)
    if r.status_code == 400 and "reasoning_effort" in r.text and "reasoning_effort" in payload:
        payload.pop("reasoning_effort", None)
        r = httpx.post(url, headers=headers, json=payload, timeout=timeout)
    if r.status_code == 400 and "temperature" in r.text:
        payload["temperature"] = 1
        r = httpx.post(url, headers=headers, json=payload, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"LLM HTTP {r.status_code}: {r.text[:300]}")
    data = r.json()
    choice = data["choices"][0]
    msg = choice.get("message") or {}
    content = msg.get("content")
    if not content:
        raise RuntimeError(
            f"LLM 返回空内容（finish_reason={choice.get('finish_reason')}，max_tokens={max_tokens}）"
        )
    return content, data.get("usage", {})


def parse_json(text: str) -> dict:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    start, end = t.find("{"), t.rfind("}")
    if start >= 0 and end > start:
        return json.loads(t[start:end + 1])
    raise ValueError(f"模型输出不是 JSON：{t[:200]}")


# ---------------------------------------------------------------- 校验

def _squash(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def verify_claims(data: dict, body: str) -> dict:
    """每条 claim 的 quote 必须在原文里逐字出现（忽略空白差异）。"""
    hay = _squash(body)
    stats = {"total": 0, "cited": 0, "invalid": 0}
    for claim in data.get("claims", []):
        stats["total"] += 1
        quote = _squash(claim.get("quote", ""))
        if quote and quote in hay:
            claim["verified"] = True
            stats["cited"] += 1
        else:
            claim["verified"] = False
            stats["invalid"] += 1
    stats["ratio"] = round(stats["cited"] / stats["total"], 2) if stats["total"] else 0.0
    return stats


# ---------------------------------------------------------------- 渲染

QUOTE_RE = re.compile(r"[“\"「]([^”\"」]{2,})[”\"」]")


HEADLINE_VERSION = "headline-v1"
HEADLINE_A_VERSION = "headline-a-v1"
MAX_HEADLINE_A = 12

HEADLINE_SYSTEM = """你是财经政策编辑。读者只有 5 分钟。

根据给出的政策及其解读，用一句话（40-70 字）说出今天最值得注意的变化。

要求：
1. 只依据给定材料，不引入外部信息。
2. 一句话说清"变了什么 + 往哪个方向"，不要罗列条数，不要"今日多部门发布"这类废话。
3. 如果这些内容没有共同主线，就挑最重要的那一条说，不要硬凑成一个主题。
4. why 给一到两句补充：为什么它重要、影响谁。
5. 只输出 JSON：{"headline": "...", "why": "..."}"""

HEADLINE_A_SYSTEM = """你是财经政策编辑。读者只有 5 分钟。

今天没有最高级别的 S 级重磅政策，以下是今天筛选出的 A 级重点政策与快讯。
请从中提炼今天最值得注意的变化，用一句话（40-70 字）输出每日核心判断。

要求：
1. 只依据给定材料，不引入外部信息，不夸大政策级别（不要把部委表态、地方试点或吹风写成重磅落地）。
2. 一句话说清"变了什么 + 往哪个方向"，不要罗列条数，不要"今日多部门发布"这类废话。
3. 如果这些内容没有共同主线，就挑影响最大、确定性最高的那一条说，不要硬凑成一个主题。
4. why 给一到两句补充：为什么它值得关注、影响哪些行业或主体，以及后续需要盯什么。
5. 只输出 JSON：{"headline": "...", "why": "..."}"""


def _item_field(it, key: str, default=""):
    if isinstance(it, dict):
        return it.get(key, default)
    try:
        return it[key]
    except (KeyError, IndexError, TypeError):
        return default


def select_headline_a_items(items, limit: int = MAX_HEADLINE_A) -> list:
    """从当天 A 级条目中按重要度与来源权威性选出前 N 条供每日核心判断汇总。"""
    def _rank(it):
        return (
            int(_item_field(it, "importance", 0) or 0),
            1 if _item_field(it, "trust", "") == "official" else 0,
            1 if str(_item_field(it, "grade_reason", "") or "").strip() else 0,
            str(_item_field(it, "published_at", "") or ""),
            int(_item_field(it, "id", 0) or 0),
        )

    return sorted(items, key=_rank, reverse=True)[:limit]


def make_headline(cfg: dict, items, briefs: dict | None = None,
                  max_chars: int = 1200, tier: str = "S",
                  max_a_items: int = MAX_HEADLINE_A) -> tuple[dict, dict]:
    """跨条汇总：S 级优先，无 S 级时可传 tier="A" 基于 A 级精选生成每日核心判断。"""
    blocks = []
    if tier == "A":
        selected = select_headline_a_items(items, limit=max_a_items)
        for it in selected:
            title = str(_item_field(it, "title", "") or "").strip()
            if not title:
                continue
            topic = str(_item_field(it, "topic", "") or "").strip()
            source = str(_item_field(it, "source_name", "") or "").strip()
            pub = str(_item_field(it, "published_at", "") or "").strip()
            reason = str(_item_field(it, "grade_reason", "") or "").strip()
            body = str(_item_field(it, "body", "") or "").strip()
            head = f"【{topic}】{title}" if topic else f"【{title}】"
            lines = [head]
            meta = " · ".join(x for x in (source, pub) if x)
            if meta:
                lines.append(meta)
            if reason:
                lines.append(f"摘要：{reason}")
            if body and body != title:
                lines.append(body[:360])
            blocks.append("\n".join(lines))
        system = HEADLINE_A_SYSTEM
    else:
        brief_map = briefs or {}
        for it in items:
            text = (brief_map.get(it["id"]) or "").strip()[:max_chars]
            if text:
                blocks.append(f"【{it['title']}】\n{text}")
        system = HEADLINE_SYSTEM
    if not blocks:
        return {"headline": "", "why": ""}, {}
    content, usage = call_llm(cfg, system, "\n\n".join(blocks), max_tokens=1500)
    data = parse_json(content)
    if isinstance(data, dict) and str(data.get("headline") or "").strip():
        data["basis"] = tier
    return data, usage


def verify_quotes(text: str, body: str) -> dict:
    """自由文本没法逐条校验，只核引号里的字是不是真在原文。"""
    hay = _squash(body)
    found = QUOTE_RE.findall(text or "")
    ok = sum(1 for q in found if _squash(q) in hay)
    return {"total": len(found), "cited": ok,
            "ratio": round(ok / len(found), 2) if found else 1.0}


NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def verify_numbers(text: str, body: str) -> dict:
    """核对解读里的数字是否出现在原文。

    brief 档经常一个引号都不用，引号校验等于空转。数字是幻觉风险最高的地方，
    单独核一遍；派生值（6%-4%=2）必然命中不了，所以只作参考、不拦截。
    """
    hay = _squash(body)
    nums = sorted(set(NUM_RE.findall(text or "")))
    missing = [n for n in nums if n not in hay]
    found = len(nums) - len(missing)
    return {"total": len(nums), "found": found, "missing": missing,
            "ratio": round(found / len(nums), 2) if nums else 1.0}


def build_brief_prompt(item) -> tuple[str, str]:
    body = (item["body"] or "")[:MAX_BODY_CHARS]
    user = (f"【文件标题】{item['title']}\n"
            f"【发布日期】{item['published_at'] or '未提供'}\n"
            f"【原文】\n{body}")
    return BRIEF_SYSTEM, user


def render_brief(item, text: str, stats: dict, usage: dict) -> str:
    tail = (f"*{BRIEF_VERSION} · {usage.get('total_tokens', '?')} tokens · "
            f"引号核对 {stats['cited']}/{stats['total']}")
    if "num_total" in stats:
        tail += f" · 数字核对 {stats['num_found']}/{stats['num_total']}"
    tail += "*"
    return "\n".join([
        f"# {item['title']}",
        "",
        f"*{item['published_at'] or '日期未知'} · [原文]({item['url']}) · "
        f"{len(item['body'] or '')} 字*",
        "",
        text.strip(),
        "",
        "---",
        tail,
        "",
    ])


def render_md(item, data: dict, stats: dict, usage: dict) -> str:
    def bullets(xs):
        return "\n".join(f"- {x}" for x in xs) if xs else "- （无）"

    lines = [
        f"# {item['title']}",
        "",
        f"> {data.get('what_changed', '')}",
        "",
        f"- 类型：{data.get('policy_type', '—')} · 发文：{data.get('issuer', '—')}"
        f" · 日期：{item['published_at'] or '—'}",
        f"- 原文：[链接]({item['url']}) · {len(item['body'] or '')} 字"
        f" · 引用校验 {stats['cited']}/{stats['total']} · 置信度 {data.get('confidence', '—')}",
        "",
        "## 判断",
        "",
    ]
    for c in data.get("claims", []):
        mark = "✓" if c.get("verified") else "✗ 引用未通过"
        kind = "事实" if c.get("type") == "fact" else "推断"
        lines.append(f"- **[{kind}]** {c.get('text', '')}  ")
        lines.append(f"  <sub>{mark}：「{c.get('quote', '')[:80]}」</sub>")

    lines += ["", "## 传导链", ""]
    for step in data.get("mechanism", []):
        lines.append(f"{step.get('step', '·')}. {step.get('from', '')} → {step.get('to', '')}")

    lines += ["", "## 影响", "", "| 对象 | 方向 | 期限 | 置信度 | 依据 |",
              "|---|---|---|---|---|"]
    for a in data.get("affected", []):
        lines.append(f"| {a.get('target', '')} | {a.get('direction', '')} | "
                     f"{a.get('horizon', '')} | {a.get('confidence', '')} | "
                     f"{a.get('basis', '')} |")

    lines += ["", "## 与同类政策的不同", "",
              data.get("different_from_last_time", "—"),
              "", "## 存疑", "", bullets(data.get("uncertainties", [])),
              "", "## 接下来盯什么", "", bullets(data.get("watch_next", [])),
              "", "---",
              f"*{PROMPT_VERSION} · {usage.get('total_tokens', '?')} tokens · "
              f"引用有效率 {stats['ratio']}*", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- 主流程

def run(conn, item, brief: bool = False, cfg: dict | None = None,
        write_file: bool = True) -> dict:
    """执行一次解读：调模型 → 校验 → 存库 →（可选）落文件。"""
    cfg = cfg or load_llm_config()
    version = BRIEF_VERSION if brief else PROMPT_VERSION
    system, user = build_brief_prompt(item) if brief else build_prompt(item)

    if brief:
        content, usage = call_llm(cfg, system, user, max_tokens=2000)
        stats = verify_quotes(content, item["body"] or "")
        nums = verify_numbers(content, item["body"] or "")
        stats["num_total"], stats["num_found"] = nums["total"], nums["found"]
        if nums["missing"]:
            stats["num_missing"] = nums["missing"]
        md = render_brief(item, content, stats, usage)
        payload, confidence = json.dumps({"text": content}, ensure_ascii=False), ""
        name = f"{item['id']}-brief.md"
    else:
        content, usage = call_llm(cfg, system, user)
        data = parse_json(content)
        stats = verify_claims(data, item["body"] or "")
        md = render_md(item, data, stats, usage)
        payload, confidence = json.dumps(data, ensure_ascii=False), data.get("confidence", "")
        name = f"{item['id']}.md"

    store.save_analysis(conn, item["id"], cfg["model"], version,
                        payload, confidence, usage, stats)

    if write_file:
        out = config.ARCHIVE / date.today().isoformat() / "evt"
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(md, encoding="utf-8")

    return {"md": md, "text": content, "stats": stats, "usage": usage, "version": version}


def main() -> int:
    ap = argparse.ArgumentParser(description="政策雷达 · 解读")
    ap.add_argument("--news-id", type=int, default=0)
    ap.add_argument("--brief", action="store_true", help="一段话版（350-450 字）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    version = BRIEF_VERSION if args.brief else PROMPT_VERSION
    conn = store.connect()
    item = (store.get_item(conn, args.news_id) if args.news_id
            else store.pick_for_analysis(conn, version))
    if item is None:
        print("没有可解读的条目（需要正文，且该模式下尚未解读）。")
        return 0

    print(f"对象：{item['title']}  ({len(item['body'] or '')} 字)")
    system, user = build_brief_prompt(item) if args.brief else build_prompt(item)
    if args.dry_run:
        print("\n--- SYSTEM ---\n" + system)
        print("\n--- USER ---\n" + user[:1800])
        return 0

    cfg = load_llm_config()
    print(f"模型：{cfg['model']}  模式：{'brief' if args.brief else 'structured'}")
    result = run(conn, item, brief=args.brief, cfg=cfg)
    stats = result["stats"]

    print(f"\n校验：{stats['cited']}/{stats['total']} 通过，有效率 {stats['ratio']}")
    print(f"已写入 archive/{date.today().isoformat()}/evt/\n")
    print(result["md"][:1500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
