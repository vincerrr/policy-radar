# -*- coding: utf-8 -*-
"""补抓正文：给还没有 body 的条目抓详情页并提取正文。

用法：
    python -m policy_radar.enrich              # 最多补 20 条
    python -m policy_radar.enrich --limit 50
    python -m policy_radar.enrich --refresh    # 已有正文的也重抓（改了提取器后用）
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import time

import httpx

from . import config, store
from .extract import extract

sys.stdout.reconfigure(encoding="utf-8")

GOV_SEARCH_API = "https://sousuo.www.gov.cn/search-gov/data"
_BOOK_TITLE_RE = re.compile(r"《([^》]{4,60})》")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_LEAD_NOISE_RE = re.compile(r"^(?:【[^】]+】|近日[，,]?|记者(?:今天|日前)?[^，,]*[，,]?)")


def decode(content: bytes) -> str:
    for enc in ("utf-8", "gb18030"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def fetch_bodies(conn, items, quiet: bool = False) -> tuple[int, int, int, int]:
    """给一批条目补正文，返回 (正文, 仅附件, 过短, 失败)。"""
    ok = short = attach_only = failed = 0
    with httpx.Client(follow_redirects=True, timeout=config.TIMEOUT,
                      headers=config.HEADERS, trust_env=False) as client:
        for it in items:
            try:
                resp = client.get(it["url"])
                store.save_raw(conn, it["source_id"] + "_detail", str(resp.url),
                               resp.status_code, resp.content, "html")
                _title, body, attachments = extract(
                    decode(resp.content), it["source_id"], str(resp.url))
                store.set_body(conn, it["id"], body,
                               json.dumps(attachments, ensure_ascii=False))

                if len(body) >= 60:
                    ok += 1
                    if not quiet:
                        print(f"[正文] {it['title'][:30]:<32} {len(body):>5} 字")
                elif attachments:
                    attach_only += 1
                    if not quiet:
                        print(f"[附件] {it['title'][:30]:<32} {len(body):>5} 字 "
                              f"→ 附件 {len(attachments)} 个")
                else:
                    short += 1
                    if not quiet:
                        print(f"[过短] {it['title'][:30]:<32} {len(body):>5} 字")
            except Exception as exc:  # noqa: BLE001
                failed += 1
                if not quiet:
                    print(f"[失败] {it['title'][:30]:<32} {type(exc).__name__}: {exc}"[:110])
            time.sleep(0.4)
    return ok, attach_only, short, failed


def extract_query(title: str) -> str:
    """从媒体快讯标题提取适合政府网政策库检索的关键词。"""
    t = (title or "").strip()
    books = _BOOK_TITLE_RE.findall(t)
    if books:
        return max(books, key=len)[:36]
    t = _LEAD_NOISE_RE.sub("", t).strip()
    t = re.split(r"[，。；：\n]", t)[0].strip()
    return t[:28]


def search_gov_official(title: str, client: httpx.Client) -> tuple[str, str] | None:
    """用政府网政策文件库搜索接口按标题匹配官方原文，返回 (标题, URL) 或 None。"""
    query = extract_query(title)
    if len(query) < 4:
        return None
    resp = client.get(
        GOV_SEARCH_API,
        params={"t": "zhengcelibrary", "q": query, "p": 1, "n": 5},
    )
    if resp.status_code != 200:
        return None
    data = resp.json()
    items = (data.get("searchVO") or {}).get("listVO") or []
    best: tuple[float, str, str] | None = None
    for cand in items:
        raw_title = cand.get("title") or cand.get("name") or ""
        cand_title = " ".join(_HTML_TAG_RE.sub("", str(raw_title)).split())
        cand_url = (cand.get("url") or cand.get("link") or "").strip()
        if not cand_title or not cand_url.startswith("http"):
            continue
        ratio = difflib.SequenceMatcher(None, query, cand_title).ratio()
        if query in cand_title:
            ratio = max(ratio, 0.85)
        if ratio >= 0.45 and (best is None or ratio > best[0]):
            best = (ratio, cand_title, cand_url)
    return (best[1], best[2]) if best else None


def lookup_official_bodies(conn, items, quiet: bool = False) -> dict[int, str]:
    """为 S 级短快讯尝试反查政府网官方原文并更新入库，返回 {id: 新正文}。"""
    updated: dict[int, str] = {}
    if not items:
        return updated
    with httpx.Client(follow_redirects=True, timeout=config.TIMEOUT,
                      headers=config.HEADERS, trust_env=False) as client:
        for it in items:
            old_body = (it["body"] or "").strip()
            try:
                match = search_gov_official(it["title"], client)
                if not match:
                    if not quiet:
                        print(f"  [反查未果] {it['title'][:30]}")
                    continue
                cand_title, cand_url = match
                resp = client.get(cand_url)
                store.save_raw(conn, "gov_search_detail", str(resp.url),
                               resp.status_code, resp.content, "html")
                _t, body, attachments = extract(
                    decode(resp.content), "gov_zuixin", str(resp.url))
                if len(body) >= 200 and len(body) > len(old_body):
                    store.set_body(conn, it["id"], body,
                                   json.dumps(attachments, ensure_ascii=False))
                    updated[it["id"]] = body
                    if not quiet:
                        print(f"  [官方原文] {cand_title[:28]:<30} {len(body)} 字")
                elif not quiet:
                    print(f"  [正文过短] {cand_title[:28]:<30} {len(body)} 字")
            except Exception as exc:  # noqa: BLE001
                if not quiet:
                    print(f"  [反查失败] {it['title'][:28]:<30} {type(exc).__name__}")
            time.sleep(0.3)
    return updated


def main() -> int:
    ap = argparse.ArgumentParser(description="政策雷达 · 补抓正文")
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--refresh", action="store_true", help="已有正文也重抓")
    args = ap.parse_args()

    conn = store.connect()
    items = (store.items_all(conn, args.limit) if args.refresh
             else store.items_without_body(conn, args.limit))
    if not items:
        print("没有待补正文的条目。")
        return 0

    ok, attach_only, short, failed = fetch_bodies(conn, items)
    print(f"\n完成：正文 {ok} / 仅附件 {attach_only} / 过短 {short} / 失败 {failed}")
    if attach_only:
        print("提示：仅附件说明正文在 PDF 里，下一步需要 PDF 解析。")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
