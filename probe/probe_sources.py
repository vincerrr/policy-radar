# -*- coding: utf-8 -*-
"""源探测 —— 判断每个政策源能否稳定拿到结构化条目。

只用 httpx + lxml，不装浏览器。目的是把"能不能抓"从猜测变成事实：
对每个源记录 HTTP 状态、字节数、正文条目数、样例，并尝试发现背后的 JSON 接口。

用法：python probe/probe_sources.py
输出：控制台摘要 + probe/report.md
"""
from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
from lxml import html as LH

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "probe" / "report.md"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


@dataclass
class Source:
    key: str
    name: str
    url: str
    kind: str = "html"  # html | rss


SOURCES = [
    Source("mof_policy", "财政部·政策发布", "http://www.mof.gov.cn/zhengwuxinxi/zhengcefabu/"),
    Source(
        "pbc_omo",
        "央行·公开市场业务公告",
        "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125469/index.html",
    ),
    Source("gov_zuixin", "政府网·最新政策", "https://www.gov.cn/zhengce/zuixin/"),
    Source("gov_wjk", "政府网·政策文件库", "https://www.gov.cn/zhengce/zhengcewenjianku/"),
    Source("ndrc", "发改委·政策发布", "https://www.ndrc.gov.cn/xxgk/zcfb/"),
    Source("csrc", "证监会·政务公开", "http://www.csrc.gov.cn/csrc/c101953/zfxxgk_zdgk.shtml"),
    Source("xinhua", "新华社·时政", "http://www.news.cn/politics/"),
    Source("fed_rss", "美联储·新闻稿", "https://www.federalreserve.gov/feeds/press_all.xml", kind="rss"),
    Source("treasury", "美财政部·新闻稿", "https://home.treasury.gov/news/press-releases"),
]

# 政府网可能的接口入口，逐一试
API_CANDIDATES = [
    (
        "gov_sousuo_1",
        "https://sousuo.www.gov.cn/sousuo/search.shtml?code=17da70961a7"
        "&searchWord=%E9%99%8D%E5%87%86&dataTypeId=107",
    ),
    (
        "gov_sousuo_2",
        "https://sousuo.www.gov.cn/search-gov/data?t=zhengcelibrary&q=%E9%99%8D%E5%87%86&p=1&n=10",
    ),
]

SPA_MARKERS = ["__NEXT_DATA__", "window.__INITIAL_STATE__", 'id="app"', "id='app'", 'id="root"']
API_HINT_RE = re.compile(r"""["'](https?://[^"'\s]*(?:api|json|data|search)[^"'\s]*)["']""", re.I)


def decode(resp: httpx.Response) -> str:
    """中文站经常 charset 标注错误，按声明优先、其次 utf-8，最后 gbk 兜底。"""
    raw = resp.content
    for enc in ("utf-8", "gb18030", "gbk"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="replace")
    return text


def looks_like_item(text: str, href: str) -> bool:
    """粗略判断一个 <a> 是不是正文条目。"""
    text = (text or "").strip()
    if len(text) < 8:
        return False
    if not href or href.startswith(("#", "javascript")):
        return False
    return True


def probe_html(r: httpx.Response, text: str) -> dict:
    doc = LH.fromstring(text)
    anchors = doc.xpath("//a")
    items = []
    for a in anchors:
        t = " ".join(a.text_content().split())
        href = a.get("href") or ""
        if looks_like_item(t, href):
            items.append((t, href))

    hints = []
    for m in API_HINT_RE.finditer(text):
        u = m.group(1)
        if u not in hints:
            hints.append(u)
        if len(hints) >= 3:
            break

    markers = [m for m in SPA_MARKERS if m in text]
    title = (doc.findtext(".//title") or "").strip()

    if len(items) >= 5:
        verdict = "static_ok"
    elif items:
        verdict = "weak"
    else:
        verdict = "needs_render"

    return {
        "title": title[:60],
        "items": len(items),
        "sample": items[:3],
        "hints": hints,
        "markers": markers,
        "verdict": verdict,
    }


def probe_rss(text: str) -> dict:
    doc = LH.fromstring(text)
    items = doc.xpath("//item")
    sample = []
    for it in items[:3]:
        t = (it.findtext("title") or "").strip()
        d = (it.findtext("pubDate") or "").strip()
        c = (it.findtext("category") or "").strip()
        sample.append((t[:60], f"{d} | {c}"))
    return {
        "title": "",
        "items": len(items),
        "sample": sample,
        "hints": [],
        "markers": [],
        "verdict": "static_ok" if items else "empty",
    }


def run(client: httpx.Client) -> list[dict]:
    rows = []
    for s in SOURCES:
        row = {"key": s.key, "name": s.name, "url": s.url, "kind": s.kind}
        t0 = time.time()
        try:
            r = client.get(s.url, headers=HEADERS, timeout=25)
            row["http"] = r.status_code
            row["bytes"] = len(r.content)
            row["ms"] = int((time.time() - t0) * 1000)
            text = decode(r)
            if s.kind == "rss" or "xml" in (r.headers.get("content-type") or ""):
                row.update(probe_rss(text))
            else:
                row.update(probe_html(r, text))
        except Exception as e:  # noqa: BLE001
            row.update({"http": "ERR", "bytes": 0, "ms": int((time.time() - t0) * 1000),
                        "verdict": "error", "err": f"{type(e).__name__}: {e}",
                        "items": 0, "sample": [], "hints": [], "markers": [], "title": ""})
        rows.append(row)
        print(f"[{row.get('verdict','?'):<12}] {row['name']:<18} "
              f"http={row.get('http')} items={row.get('items',0)} bytes={row.get('bytes',0)}")
        time.sleep(0.8)
    return rows


def run_api_candidates(client: httpx.Client) -> list[dict]:
    out = []
    for key, url in API_CANDIDATES:
        try:
            r = client.get(url, headers=HEADERS, timeout=25)
            body = decode(r)
            out.append({
                "key": key, "url": url, "http": r.status_code,
                "bytes": len(r.content),
                "json_like": body.strip()[:1] in ("{", "["),
                "head": " ".join(body.split())[:160],
            })
        except Exception as e:  # noqa: BLE001
            out.append({"key": key, "url": url, "http": "ERR", "bytes": 0,
                        "json_like": False, "head": f"{type(e).__name__}: {e}"})
        time.sleep(0.8)
    return out


def write_report(rows: list[dict], apis: list[dict]) -> None:
    lines = ["# 源探测报告", "", f"生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}", "", "## 源", ""]
    lines += ["| 源 | HTTP | 条目数 | 字节 | 判定 | 样例 |", "|---|---|---|---|---|---|"]
    for r in rows:
        sample = r["sample"][0][0] if r.get("sample") else ""
        lines.append(
            f"| {r['name']} | {r.get('http')} | {r.get('items', 0)} | {r.get('bytes', 0)} "
            f"| `{r.get('verdict')}` | {sample[:40]} |"
        )
    lines += ["", "## 细节", ""]
    for r in rows:
        lines.append(f"### {r['name']} (`{r['key']}`)")
        lines.append(f"- URL: {r['url']}")
        lines.append(f"- 判定: `{r.get('verdict')}` / HTTP {r.get('http')} / {r.get('ms')}ms")
        if r.get("title"):
            lines.append(f"- 页面标题: {r['title']}")
        if r.get("err"):
            lines.append(f"- 错误: {r['err']}")
        if r.get("markers"):
            lines.append(f"- SPA 标记: {', '.join(r['markers'])}")
        if r.get("hints"):
            lines.append(f"- 可能的接口: {'; '.join(r['hints'])}")
        for t, h in r.get("sample", []):
            lines.append(f"- 样例: {t} → {h}")
        lines.append("")
    lines += ["## 接口候选", ""]
    for a in apis:
        lines.append(f"### {a['key']}")
        lines.append(f"- URL: {a['url']}")
        lines.append(f"- HTTP {a['http']} / {a['bytes']} bytes / JSON={a['json_like']}")
        lines.append(f"- 开头: {a['head']}")
        lines.append("")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    with httpx.Client(follow_redirects=True) as client:
        rows = run(client)
        print("\n--- 接口候选 ---")
        apis = run_api_candidates(client)
        for a in apis:
            print(f"[{a['http']}] {a['key']} json={a['json_like']} bytes={a['bytes']}")
    write_report(rows, apis)
    ok = [r for r in rows if r.get("verdict") == "static_ok"]
    print(f"\n静态可用 {len(ok)}/{len(rows)}；报告已写入 {REPORT}")


if __name__ == "__main__":
    main()
