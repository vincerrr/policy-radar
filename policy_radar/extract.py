# -*- coding: utf-8 -*-
"""正文提取：先试已知容器，再退回通用启发式。

两条来自实测的教训：
1. 不要用整页 text_content() 判断有没有正文——政府网整树 2053 字，
   正文容器里却有 3768 字。
2. 提取前必须删掉 script/style，否则老站点会把 JS 当正文吐出来
   （发改委那页就抓回一段 `var jdFlag=0;...`）。
"""
from __future__ import annotations

import re
from urllib.parse import urljoin

from lxml import html as LH

SELECTORS: dict[str, list[str]] = {
    "gov_zuixin": [
        '//*[@id="UCAP-CONTENT"]',
        '//div[contains(@class,"pages_content")]',
    ],
    "mof_policy": [
        '//div[contains(@class,"TRS_Editor")]',
        '//*[@id="Zoom"]',
        '//div[contains(@class,"content")]',
    ],
    "pbc_omo": [
        '//*[@id="zoom"]',
        '//div[contains(@class,"content")]',
    ],
    "ndrc_rules": [
        '//div[contains(@class,"article_con")]',
        '//div[contains(@class,"TRS_Editor")]',
        '//div[contains(@class,"article")]',
    ],
}

GENERIC = [
    '//*[@id="UCAP-CONTENT"]',
    '//article',
    '//div[contains(@class,"article")]',
    '//div[contains(@class,"TRS_Editor")]',
    '//div[contains(@class,"content")]',
    '//div[contains(@class,"zoom")]',
]

NOISE = re.compile(
    r"^(扫一扫在手机打开当前页|【打印】|【关闭】|责任编辑[:：].*|分享到.*|"
    r"相关稿件.*|附件[:：]?$|上一篇[:：]?|下一篇[:：]?|相关链接.*)$"
)

ATTACH = re.compile(r"\.(pdf|docx?|wps|xlsx?|zip|rar)$", re.I)
MIN_BODY = 60


def _strip_js(doc) -> None:
    for bad in doc.xpath("//script|//style|//noscript"):
        parent = bad.getparent()
        if parent is not None:
            parent.remove(bad)


def _paragraphs(node) -> str:
    chunks: list[str] = []
    for p in node.xpath(".//p"):
        t = " ".join(p.text_content().split())
        if len(t) >= 2 and not NOISE.match(t):
            chunks.append(t)
    if not chunks:
        raw = " ".join("".join(node.itertext()).split())
        return raw
    out: list[str] = []
    for c in chunks:
        if not out or out[-1] != c:
            out.append(c)
    return "\n\n".join(out)


def _attachments(doc, base_url: str) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    for a in doc.xpath("//a"):
        href = (a.get("href") or "").strip()
        if not ATTACH.search(href):
            continue
        full = urljoin(base_url, href)
        if full in seen:
            continue
        seen.add(full)
        name = " ".join(a.text_content().split())[:80] or full.rsplit("/", 1)[-1]
        out.append({"name": name, "url": full})
    return out


def extract(html_text: str, source_id: str = "",
            base_url: str = "") -> tuple[str, str, list[dict]]:
    """返回 (标题, 正文, 附件列表)。"""
    try:
        doc = LH.fromstring(html_text)
    except Exception:  # noqa: BLE001
        return "", "", []

    title = ""
    for xp in ('//h1', '//*[contains(@class,"article_title")]', "//title"):
        els = doc.xpath(xp)
        if els:
            title = " ".join(els[0].text_content().split())
            if title:
                break
    title = re.sub(r"[-_—|].{0,20}(中国政府网|国家发展和改革委员会|中国人民银行).*$",
                   "", title).strip()

    attachments = _attachments(doc, base_url or "https://www.gov.cn/")
    _strip_js(doc)

    chain = SELECTORS.get(source_id, []) + GENERIC
    best = ""
    for sel in chain:
        for el in doc.xpath(sel):
            body = _paragraphs(el)
            if len(body) > len(best):
                best = body
        if len(best) >= MIN_BODY:
            break

    if len(best) < MIN_BODY:
        chunks = []
        for p in doc.xpath("//p"):
            t = " ".join(p.text_content().split())
            if len(t) >= 12 and not NOISE.match(t):
                chunks.append(t)
        best = "\n\n".join(chunks[:400])

    return title, best.strip(), attachments
