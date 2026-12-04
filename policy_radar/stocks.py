# -*- coding: utf-8 -*-
"""A 股自选股信息追踪：代码解析、巨潮法定公告、东方财富个股新闻与 CLI。

用法：
    python -m policy_radar.stocks add 600519 300750
    python -m policy_radar.stocks add 000858 --note 白酒观察
    python -m policy_radar.stocks list
    python -m policy_radar.stocks remove 000858
    python -m policy_radar.stocks sync --days 7
"""
from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

import httpx

from . import config, store

sys.stdout.reconfigure(encoding="utf-8")

CNINFO_SEARCH_URL = "http://www.cninfo.com.cn/new/information/topSearch/query"
CNINFO_ANN_URL = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
CNINFO_PDF_BASE = "https://static.cninfo.com.cn/"
EASTMONEY_NEWS_URL = "https://search-api-web.eastmoney.com/search/jsonp"

TZ_CN = timezone(timedelta(hours=8))

_CODE_RE = re.compile(
    r"^(?:(?:sh|sz|bj)[.\-_]?)?(\d{6})(?:[.\-_]?(?:sh|sz|bj))?$",
    re.IGNORECASE,
)

# 纯规则分类词表：不调大模型，零 Token 消耗
_EARNINGS_EXCLUDE = ("业绩说明会", "投资者说明会")
_EARNINGS_KW = (
    "年度报告",
    "半年度报告",
    "季度报告",
    "一季报",
    "半年报",
    "三季报",
    "年报",
    "业绩预告",
    "业绩快报",
    "主要经营数据",
    "产销快报",
    "经营情况简报",
)
_MAJOR_KW = (
    "增持",
    "减持",
    "回购",
    "利润分配",
    "权益分派",
    "分红",
    "定增",
    "向特定对象发行",
    "配股",
    "可转债",
    "并购",
    "收购",
    "重大资产重组",
    "资产出售",
    "重大合同",
    "中标",
    "战略合作",
    "合作备忘录",
    "合作框架协议",
    "对外投资",
    "停牌",
    "复牌",
    "诉讼",
    "仲裁",
    "立案",
    "行政处罚",
    "监管函",
    "问询函",
    "警示函",
    "关注函",
    "实际控制人变更",
    "控制权变更",
    "股权激励",
    "员工持股计划",
    "解除限售",
    "解禁",
)


def normalize_code(raw: str) -> str:
    """把 'SH600519' / '600519.SH' / ' 600519 ' 统一为 6 位股票代码。"""
    s = (raw or "").strip()
    m = _CODE_RE.match(s)
    if not m:
        raise ValueError(f"无效的 A 股代码：{raw!r}（需要 6 位数字，如 600519）")
    return m.group(1)


def infer_exchange(code: str, org_id: str = "") -> str:
    """根据代码前缀与巨潮 orgId 推断交易所（SH / SZ / BJ）。"""
    if code.startswith(("6", "900")):
        return "SH"
    if code.startswith(("0", "2", "3")):
        return "SZ"
    if code.startswith(("4", "8", "92")):
        return "BJ"
    low = (org_id or "").lower()
    if low.startswith(("gssh", "gshk")):
        return "SH"
    if low.startswith("gssz"):
        return "SZ"
    return "SZ"


def cninfo_column(exchange: str) -> str:
    return {"SH": "sse", "SZ": "szse", "BJ": "bj"}.get(exchange.upper(), "szse")


def clean_text(text: str) -> str:
    """去掉 HTML 标签并折叠空白。"""
    s = html.unescape(text or "")
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", s).strip()


def classify_announcement(title: str) -> tuple[str, int]:
    """按公告标题规则分类，返回 (category, is_important)。"""
    t = clean_text(title)
    if not any(ex in t for ex in _EARNINGS_EXCLUDE):
        if any(kw in t for kw in _EARNINGS_KW):
            return "业绩财报", 1
    if any(kw in t for kw in _MAJOR_KW):
        return "重大事项", 1
    return "常规公告", 0


def resolve_stock(client: httpx.Client, raw_code: str) -> dict:
    """向巨潮资讯反查股票简称、交易所与 orgId。"""
    code = normalize_code(raw_code)
    resp = client.post(
        CNINFO_SEARCH_URL,
        data={"keyWord": code, "maxNum": 10},
        headers={"Referer": "http://www.cninfo.com.cn/new/index"},
    )
    if resp.status_code != 200:
        raise RuntimeError(f"巨潮搜索接口返回 HTTP {resp.status_code}")

    rows = resp.json() or []
    exact = [r for r in rows if str(r.get("code") or "").strip() == code]
    if not exact:
        raise ValueError(f"未找到 A 股代码：{code}")

    active_rows = [r for r in exact if str(r.get("delisted") or "").lower() != "true"]
    if not active_rows:
        raise ValueError(f"股票 {code} 已退市或已变更代码，请检查最新代码")

    a_shares = [r for r in active_rows if r.get("category") == "A股"]
    picked = a_shares[0] if a_shares else active_rows[0]

    org_id = str(picked.get("orgId") or "").strip()
    name = clean_text(str(picked.get("zwjc") or code))
    if not org_id:
        raise RuntimeError(f"未能获取股票 {code} 的 orgId")

    return {
        "code": code,
        "name": name,
        "exchange": infer_exchange(code, org_id),
        "org_id": org_id,
    }


def _format_cninfo_time(ms: object) -> str | None:
    if ms is None or ms == "":
        return None
    try:
        ts = int(ms) / 1000.0
    except (TypeError, ValueError):
        return None
    dt = datetime.fromtimestamp(ts, tz=TZ_CN)
    if dt.hour == 0 and dt.minute == 0:
        return dt.strftime("%Y-%m-%d")
    return dt.strftime("%Y-%m-%d %H:%M")


def fetch_announcements(client: httpx.Client, stock: dict, days: int = 7,
                        max_pages: int = 3) -> list[dict]:
    """从巨潮资讯拉取指定股票近 days 天的法定公告。"""
    today = date.today()
    start = (today - timedelta(days=days)).isoformat()
    end = today.isoformat()
    se_date = f"{start}~{end}"
    col = cninfo_column(stock["exchange"])
    stock_param = f"{stock['code']},{stock['org_id']}"

    out: list[dict] = []
    for page in range(1, max_pages + 1):
        resp = client.post(
            CNINFO_ANN_URL,
            data={
                "pageNum": page,
                "pageSize": 30,
                "column": col,
                "tabName": "fulltext",
                "stock": stock_param,
                "seDate": se_date,
                "isHLtitle": "false",
            },
            headers={"Referer": "http://www.cninfo.com.cn/new/commonUrl/pageOfSearch?url=disclosure/list/search"},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"巨潮公告接口返回 HTTP {resp.status_code}")

        data = resp.json() or {}
        anns = data.get("announcements") or []
        for a in anns:
            adjunct = str(a.get("adjunctUrl") or "").strip()
            title = clean_text(str(a.get("announcementTitle") or ""))
            if not adjunct or not title:
                continue
            category, is_imp = classify_announcement(title)
            pub = _format_cninfo_time(a.get("announcementTime"))
            out.append({
                "code": stock["code"],
                "item_type": "announcement",
                "category": category,
                "is_important": is_imp,
                "source_id": "cninfo",
                "source_name": "巨潮资讯",
                "title": title,
                "summary": "",
                "url": CNINFO_PDF_BASE + adjunct.lstrip("/"),
                "published_at": pub,
            })
        if not data.get("hasMore"):
            break
    return out


def parse_jsonp(text: str) -> dict:
    """从 JSONP 响应体提取 JSON 对象。"""
    s = (text or "").strip()
    left = s.find("(")
    right = s.rfind(")")
    if left == -1 or right <= left:
        raise ValueError("非法的 JSONP 响应格式")
    return json.loads(s[left + 1:right])


def _core_stock_name(name: str) -> str:
    s = clean_text(name)
    for prefix in ("*ST", "ST", "N", "C"):
        if s.upper().startswith(prefix):
            s = s[len(prefix):]
            break
    return s.strip()


def is_relevant_news(code: str, name: str, title: str, content: str) -> bool:
    """过滤非直属该公司的市场宽泛新闻与 ETF 软文。"""
    t = clean_text(title)
    c = clean_text(content)
    core = _core_stock_name(name)
    in_title = (code in t) or (bool(core) and core in t)
    in_body = (code in c) or (bool(core) and core in c)
    if not (in_title or in_body):
        return False
    if "ETF" in t.upper() and not in_title:
        return False
    return True


def _normalize_news_date(raw: str) -> str | None:
    s = clean_text(raw)
    if not s:
        return None
    # '2026-12-04 10:33:00' -> '2026-12-04 10:33'
    m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:\s+(\d{2}:\d{2}))?", s)
    if not m:
        return None
    return f"{m.group(1)} {m.group(2)}" if m.group(2) else m.group(1)


def fetch_stock_news(client: httpx.Client, stock: dict, days: int = 7,
                     page_size: int = 30) -> list[dict]:
    """从东方财富拉取指定股票近 days 天的个股媒体新闻。"""
    cutoff = (date.today() - timedelta(days=days)).isoformat()
    rows: list[dict] = []

    for sort_mode in ("time", "default"):
        param = json.dumps({
            "uid": "",
            "keyword": stock["code"],
            "type": ["cmsArticleWebOld"],
            "client": "web",
            "clientType": "web",
            "clientVersion": "curr",
            "param": {
                "cmsArticleWebOld": {
                    "searchScope": "default",
                    "sort": sort_mode,
                    "pageIndex": 1,
                    "pageSize": page_size,
                    "preTag": "",
                    "postTag": "",
                }
            },
        }, ensure_ascii=False)
        resp = client.get(
            EASTMONEY_NEWS_URL,
            params={"cb": "cb", "param": param},
            headers={"Referer": "https://so.eastmoney.com/"},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"东财新闻接口返回 HTTP {resp.status_code}")
        payload = parse_jsonp(resp.text)
        if payload.get("code") == 0:
            rows = (payload.get("result") or {}).get("cmsArticleWebOld") or []
            if rows or sort_mode == "default":
                break

    out: list[dict] = []
    for r in rows:
        title = clean_text(str(r.get("title") or ""))
        content = clean_text(str(r.get("content") or ""))
        url = str(r.get("url") or "").strip()
        pub = _normalize_news_date(str(r.get("date") or ""))
        if not title or not url:
            continue
        if pub and pub[:10] < cutoff:
            continue
        if not is_relevant_news(stock["code"], stock["name"], title, content):
            continue
        summary = content[:220] + ("…" if len(content) > 220 else "")
        media = clean_text(str(r.get("mediaName") or "")) or "东方财富"
        out.append({
            "code": stock["code"],
            "item_type": "news",
            "category": "个股新闻",
            "is_important": 0,
            "source_id": "eastmoney_news",
            "source_name": media,
            "title": title,
            "summary": summary,
            "url": url,
            "published_at": pub,
        })

    out.sort(key=lambda x: x["published_at"] or "", reverse=True)
    return out


def dedup_stock_news(conn, code: str, items: list[dict], cutoff: str) -> list[dict]:
    """同股新闻标题相似度去重；法定公告不做相似度折叠。"""
    if not items:
        return items
    existing = store.stock_item_titles(conn, code, cutoff)
    out: list[dict] = []
    for it in items:
        if it.get("item_type") != "news":
            out.append(it)
            continue
        t = (it.get("title") or "").strip()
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
            out.append(it)
            existing.append(t)
    return out


def _make_client() -> httpx.Client:
    return httpx.Client(
        follow_redirects=True,
        timeout=config.TIMEOUT,
        headers=config.HEADERS,
        trust_env=False,
    )


def parse_watchlist_file(path: Path) -> list[tuple[str, str]]:
    """解析 watchlist.txt，返回 [(6位代码, 备注), ...]。"""
    seen: dict[str, str] = {}
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split(None, 1)
        try:
            code = normalize_code(parts[0])
        except ValueError as exc:
            print(f"[watchlist.txt:{lineno}] 已跳过：{exc}")
            continue
        note = parts[1].strip() if len(parts) > 1 else ""
        seen[code] = note
    return list(seen.items())


def sync_watchlist_file(conn, path: Path | None = None,
                        client: httpx.Client | None = None) -> list[str]:
    """把 watchlist.txt 同步到 SQLite watchlist 表；返回新加入的股票代码。"""
    target = path if path is not None else (config.ROOT / "watchlist.txt")
    if not target.exists():
        return []

    desired = parse_watchlist_file(target)
    desired_codes = {c for c, _ in desired}
    current = {r["code"]: r for r in store.list_watchlist(conn, active_only=True)}
    newly_added: list[str] = []

    need_resolve = [
        (c, note) for c, note in desired
        if c not in current or (note and note != (current[c]["note"] or ""))
    ]
    if need_resolve:
        def _apply(c_http: httpx.Client) -> None:
            for code, note in need_resolve:
                if code in current:
                    row = current[code]
                    store.upsert_watchlist(
                        conn, code, row["name"], row["exchange"], row["org_id"], note=note
                    )
                    continue
                try:
                    info = resolve_stock(c_http, code)
                    is_new = store.upsert_watchlist(
                        conn, info["code"], info["name"], info["exchange"], info["org_id"], note=note
                    )
                    if is_new:
                        newly_added.append(info["code"])
                        print(f"[清单新增] {info['name']}（{info['code']}.{info['exchange']}）")
                except Exception as exc:  # noqa: BLE001
                    print(f"[清单失败] {code}: {exc}")

        if client is not None:
            _apply(client)
        else:
            with _make_client() as c_http:
                _apply(c_http)

    for code in current:
        if code not in desired_codes:
            store.remove_watchlist(conn, code, purge=False)
            print(f"[清单移出] {code}")

    return newly_added


def _rebuild_site_quietly() -> None:
    from . import site
    path = site.build()
    print(f"网页已更新：{path}（{path.stat().st_size // 1024} KB）")


def sync_stocks(conn, codes: Iterable[str] | None = None,
                ann_days: int = 7, news_days: int = 7,
                client: httpx.Client | None = None,
                rebuild_site: bool = True) -> list[dict]:
    """同步自选股公告与新闻。单只异常不中断其余股票。"""
    watchlist = store.list_watchlist(conn, active_only=True)
    if codes is not None:
        wanted = {normalize_code(c) for c in codes}
        targets = [dict(r) for r in watchlist if r["code"] in wanted]
    else:
        targets = [dict(r) for r in watchlist]

    if not targets:
        print("自选股为空（使用 python -m policy_radar.stocks add 600519 添加）")
        if rebuild_site:
            _rebuild_site_quietly()
        return []

    news_cutoff = (date.today() - timedelta(days=news_days)).isoformat()
    results: list[dict] = []

    def _run_with(c: httpx.Client) -> None:
        for st in targets:
            res = {
                "code": st["code"],
                "name": st["name"],
                "ann_parsed": 0,
                "news_parsed": 0,
                "new_items": 0,
                "important_new": 0,
                "errors": [],
            }
            collected: list[dict] = []

            try:
                anns = fetch_announcements(c, st, days=ann_days)
                res["ann_parsed"] = len(anns)
                collected.extend(anns)
            except Exception as exc:  # noqa: BLE001
                res["errors"].append(f"公告:{type(exc).__name__}: {exc}"[:120])

            try:
                news = fetch_stock_news(c, st, days=news_days)
                res["news_parsed"] = len(news)
                collected.extend(news)
            except Exception as exc:  # noqa: BLE001
                res["errors"].append(f"新闻:{type(exc).__name__}: {exc}"[:120])

            deduped = dedup_stock_news(conn, st["code"], collected, news_cutoff)
            inserted = store.upsert_stock_items(conn, deduped)
            res["new_items"] = inserted
            res["important_new"] = sum(
                1 for x in deduped if x.get("is_important")
            )
            status = "warn" if res["errors"] else "ok"
            err_note = f"  [{'; '.join(res['errors'])}]" if res["errors"] else ""
            print(
                f"[{status:<4}] {st['name']}({st['code']}) "
                f"公告={res['ann_parsed']} 新闻={res['news_parsed']} 新增={inserted}"
                f"{err_note}"
            )
            results.append(res)

    if client is not None:
        _run_with(client)
    else:
        with _make_client() as c:
            _run_with(c)

    if rebuild_site:
        _rebuild_site_quietly()
    return results


# ---------------------------------------------------------------- CLI

def _cmd_add(conn, args) -> int:
    added: list[str] = []
    failed = 0
    with _make_client() as client:
        for raw in args.codes:
            try:
                info = resolve_stock(client, raw)
                is_new = store.upsert_watchlist(
                    conn,
                    info["code"],
                    info["name"],
                    info["exchange"],
                    info["org_id"],
                    note=args.note or "",
                )
                tag = "新增" if is_new else "更新"
                print(f"[{tag}] {info['name']}（{info['code']}.{info['exchange']}）")
                added.append(info["code"])
            except Exception as exc:  # noqa: BLE001
                print(f"[失败] {raw}: {exc}")
                failed += 1

    if added and not args.no_sync:
        print(f"\n回补近 30 天公告与 14 天新闻（{len(added)} 只）…")
        sync_stocks(
            conn,
            codes=added,
            ann_days=30,
            news_days=14,
            rebuild_site=not args.no_site,
        )
    elif not args.no_site:
        _rebuild_site_quietly()

    return 1 if (failed and not added) else 0


def _cmd_remove(conn, args) -> int:
    changed = False
    for raw in args.codes:
        try:
            code = normalize_code(raw)
        except ValueError as exc:
            print(f"[跳过] {exc}")
            continue
        ok = store.remove_watchlist(conn, code, purge=args.purge)
        if ok:
            mode = "已彻底清除" if args.purge else "已移出自选（保留历史）"
            print(f"[{mode}] {code}")
            changed = True
        else:
            print(f"[未找到] {code} 不在自选股列表中")
    if changed and not args.no_site:
        _rebuild_site_quietly()
    return 0


def _cmd_list(conn, _args) -> int:
    rows = store.list_watchlist(conn, active_only=True)
    if not rows:
        print("当前没有关注中的自选股。使用 `python -m policy_radar.stocks add 600519` 添加。")
        return 0

    since = (date.today() - timedelta(days=30)).isoformat()
    stats = store.stock_stats(conn, since)
    print(f"自选股共 {len(rows)} 只（统计近 30 天动态）：")
    for r in rows:
        st = stats.get(r["code"], {"count": 0, "important": 0, "latest": None})
        note = f"  备注:{r['note']}" if r["note"] else ""
        latest = st["latest"] or "-"
        print(
            f"  {r['code']}.{r['exchange']}  {r['name']:<8}  "
            f"近30天={st['count']:<3} 重点={st['important']:<2} "
            f"最新={latest}{note}"
        )
    return 0


def _cmd_sync(conn, args) -> int:
    ann_days = args.ann_days if args.ann_days is not None else args.days
    news_days = args.news_days if args.news_days is not None else args.days
    codes = args.codes or None
    sync_stocks(
        conn,
        codes=codes,
        ann_days=ann_days,
        news_days=news_days,
        rebuild_site=not args.no_site,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="政策雷达 · A 股自选股追踪")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="添加自选股代码")
    p_add.add_argument("codes", nargs="+", help="6 位股票代码，如 600519 300750")
    p_add.add_argument("--note", default="", help="可选备注，如 持仓/观察")
    p_add.add_argument("--no-sync", action="store_true", help="只加入自选，不立即拉取历史")
    p_add.add_argument("--no-site", action="store_true", help="不重建网页")

    p_rm = sub.add_parser("remove", help="移出自选股")
    p_rm.add_argument("codes", nargs="+", help="要移除的股票代码")
    p_rm.add_argument("--purge", action="store_true", help="同时删除历史公告与新闻")
    p_rm.add_argument("--no-site", action="store_true", help="不重建网页")

    sub.add_parser("list", help="查看当前自选股与统计")

    p_sync = sub.add_parser("sync", help="手动同步自选股公告与新闻")
    p_sync.add_argument("codes", nargs="*", help="仅同步指定代码（省略则同步全部）")
    p_sync.add_argument("--days", type=int, default=7, help="回看天数（默认 7）")
    p_sync.add_argument("--ann-days", type=int, default=None, help="公告回看天数")
    p_sync.add_argument("--news-days", type=int, default=None, help="新闻回看天数")
    p_sync.add_argument("--no-site", action="store_true", help="不重建网页")

    args = ap.parse_args(argv)
    conn = store.connect()
    dispatch = {
        "add": _cmd_add,
        "remove": _cmd_remove,
        "list": _cmd_list,
        "sync": _cmd_sync,
    }
    return dispatch[args.cmd](conn, args)


if __name__ == "__main__":
    raise SystemExit(main())
