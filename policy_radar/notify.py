# -*- coding: utf-8 -*-
"""把日报推到微信。

个人微信没有官方接口，所以只有三条间接通道：

- serverchan：微信扫码绑定一个服务号，POST 到 sctapi.ftqq.com/<key>.send
- pushplus：同理，POST JSON 到 pushplus.plus/send
- wecom：企业微信群机器人 webhook（消息在企业微信里，不在微信里）

配置写在项目根目录的 .env，参考 .env.example。

用法：
    python -m policy_radar.notify                      # 推今天的日报
    python -m policy_radar.notify --file x.md --dry-run
"""
from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx

from . import config

sys.stdout.reconfigure(encoding="utf-8")

MAX_BODY = 6000
TIMEOUT = 20


def _read_env() -> dict[str, str]:
    env: dict[str, str] = {}
    path = config.ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if v or k not in env:
                env[k] = v
    for key in ("NOTIFY_PROVIDER", "NOTIFY_KEY", "WECOM_WEBHOOK", "SITE_URL"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


def load_config() -> dict:
    env = _read_env()
    return {
        "provider": (env.get("NOTIFY_PROVIDER") or "serverchan").strip().lower(),
        "key": (env.get("NOTIFY_KEY") or "").strip(),
        "webhook": (env.get("WECOM_WEBHOOK") or "").strip(),
        "site_url": (env.get("SITE_URL") or "").strip(),
    }


# ---------------------------------------------------------------- 内容

def _extract_title_and_headline(text: str) -> tuple[str, str, str]:
    day = date.today().isoformat()
    m = re.search(r"^#\s*(.+)$", text, re.M)
    if m:
        day = m.group(1).replace("政策纪要", "").strip() or day

    headline = ""
    m = re.search(r"^>\s*\*\*(.+?)\*\*", text, re.M)
    if m:
        headline = m.group(1).strip()

    title = f"{day} 政策纪要"
    if headline:
        title += " · " + (headline[:24] + "…" if len(headline) > 24 else headline)
    return day, headline, title


def build_push(brief_text: str, limit: int = MAX_BODY) -> tuple[str, str]:
    """日报 Markdown → 微信可读的 (标题, 正文)。"""
    text = brief_text.strip()
    _day, _headline, title = _extract_title_and_headline(text)

    # 折叠块（B 级明细）在微信里没意义，去掉；表格保留
    body = re.sub(r"<details>.*?</details>", "", text, flags=re.S)
    body = re.sub(r"^#\s*.+$", "", body, count=1, flags=re.M).strip()
    if len(body) > limit:
        body = body[:limit] + "\n\n……（已截断，完整版见本地网页）"
    return title, body


def parse_brief(brief_text: str) -> dict:
    """将 brief.md 解析为结构化字段，供移动端 HTML 卡片渲染。"""
    text = brief_text.strip()
    day, headline, title = _extract_title_and_headline(text)
    clean = re.sub(r"<details>.*?</details>", "", text, flags=re.S)

    why = ""
    m_why = re.search(r"^>\s*\*\*.+?\*\*\s*\n+\*(.+?)\*\s*$", clean, re.M)
    if m_why:
        why = m_why.group(1).strip()

    stats = ""
    m_stats = re.search(r"^(窗口\s+.+)$", clean, re.M)
    if m_stats:
        stats = m_stats.group(1).strip()

    footer = ""
    m_foot = re.search(r"^\*(源\s+.+)\*\s*$", clean, re.M)
    if m_foot:
        footer = m_foot.group(1).strip()

    # 切分 S 级、A 级段落
    s_block = ""
    a_block = ""
    m_s = re.search(r"^##\s*S\s*级\s*\n(.*?)(?=^##\s*A\s*级|^---|\Z)", clean, re.M | re.S)
    if m_s:
        s_block = m_s.group(1).strip()
    m_a = re.search(r"^##\s*A\s*级\s*\n(.*?)(?=^---|\Z)", clean, re.M | re.S)
    if m_a:
        a_block = m_a.group(1).strip()

    s_items: list[dict] = []
    for chunk in re.split(r"^###\s+", s_block, flags=re.M):
        chunk = chunk.strip()
        if not chunk:
            continue
        lines = chunk.splitlines()
        item_title = lines[0].strip()
        rest = "\n".join(lines[1:]).strip()
        item_date, item_src, item_url = "", "", ""
        m_meta = re.match(
            r"^\*([^*\n·]+?)\s*·\s*([^*\n]+?)\s*·\s*\[[^\]]*\]\(([^)]+)\)\*\s*(.*)$",
            rest,
            re.S,
        )
        if m_meta:
            item_date = m_meta.group(1).strip()
            item_src = m_meta.group(2).strip()
            item_url = m_meta.group(3).strip()
            rest = m_meta.group(4).strip()
        paras = [p.strip() for p in re.split(r"\n{2,}", rest) if p.strip()]
        s_items.append({
            "title": item_title,
            "date": item_date,
            "source": item_src,
            "url": item_url,
            "paras": paras,
        })

    a_items: list[dict] = []
    for line in a_block.splitlines():
        line = line.strip()
        m_a_row = re.match(
            r"^-\s*\*\*([^*]+)\*\*\s*\[(.+?)\]\((https?://[^)]+)\)\s*[—\-–]+\s*\*([^*]+)\*\s*$",
            line,
        )
        if m_a_row:
            a_items.append({
                "date": m_a_row.group(1).strip(),
                "title": m_a_row.group(2).strip(),
                "url": m_a_row.group(3).strip(),
                "source": m_a_row.group(4).strip(),
            })

    return {
        "day": day,
        "title": title,
        "headline": headline,
        "why": why,
        "stats": stats,
        "s_items": s_items,
        "a_items": a_items,
        "footer": footer,
    }


def _load_recent_stock_items(days: int = 30, limit: int = 6) -> list[dict]:
    """读取近期自选股动态（优先业绩财报与重大事项）。"""
    try:
        from . import store
        conn = store.connect()
        try:
            wl = store.list_watchlist(conn, active_only=True)
            if not wl:
                return []
            today = date.today()
            cutoff = (today - timedelta(days=days)).isoformat()
            rows = store.stock_items_between(conn, cutoff, today.isoformat())
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return []

    items = [dict(r) for r in rows]
    items.sort(
        key=lambda x: (
            1 if x.get("is_important") else 0,
            x.get("published_at") or "",
            x.get("id") or 0,
        ),
        reverse=True,
    )
    return items[:limit]


def _load_today_macro_updates(target_date: str | None = None) -> list[dict]:
    """读取当日新发布的非日频宏观经济指标（无数据库或异常时返回空）。"""
    try:
        if not config.MACRO_DB_PATH.exists():
            return []
        from .macro import store as macro_store
        day = target_date or date.today().isoformat()
        conn = macro_store.connect()
        try:
            return macro_store.newly_released_on(conn, day, include_daily=False)
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return []


def _load_policy_meta_by_url(urls: list[str]) -> dict[str, dict]:
    """从 policy.db 按 url 批量读取赛道标签与一句话摘要（无库或异常时返回空）。"""
    clean_urls = list(dict.fromkeys(u.strip() for u in urls if u and u.strip()))
    if not clean_urls:
        return {}
    try:
        if not config.DB_PATH.exists():
            return {}
        from . import store
        conn = store.connect()
        try:
            out: dict[str, dict] = {}
            placeholders = ",".join("?" for _ in clean_urls)
            for row in conn.execute(
                f"select url, topic, grade_reason from news_items where url in ({placeholders})",
                clean_urls,
            ):
                out[row["url"]] = {
                    "topic": (row["topic"] or "").strip(),
                    "reason": (row["grade_reason"] or "").strip(),
                }
            return out
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return {}


def _esc(s: object) -> str:
    return html_lib.escape(str(s or ""), quote=True)


def _safe_url(url: str) -> str:
    u = (url or "").strip()
    if u.startswith(("http://", "https://")):
        return _esc(u)
    return "#"


def _trunc(text: str, max_len: int) -> str:
    s = re.sub(r"\s+", " ", (text or "").strip())
    return s if len(s) <= max_len else s[:max_len] + "…"


def build_push_html(brief_text: str, stock_items: list[dict] | None = None,
                    macro_updates: list[dict] | None = None,
                    policy_meta: dict[str, dict] | None = None,
                    site_url: str = "", max_a: int = 8) -> tuple[str, str]:
    """日报 Markdown + 新发布宏观指标 + 自选股重点动态 → 移动端内联 CSS HTML 卡片。"""
    parsed = parse_brief(brief_text)
    stocks_list = list(stock_items or [])
    macro_list = list(macro_updates or [])
    meta_map = policy_meta or {}
    imp_stock_cnt = sum(1 for x in stocks_list if x.get("is_important"))

    parts: list[str] = [
        '<div style="margin:0;padding:12px 10px;background:#F8FAFC;'
        'font-family:-apple-system,BlinkMacSystemFont,\'PingFang SC\',\'Microsoft YaHei\',sans-serif;'
        'color:#0F172A;font-size:14.5px;line-height:1.72;word-break:break-word;">'
    ]

    # 1. 置顶深蓝核心判断卡片
    parts.append(
        '<div style="background:#0F172A;color:#F8FAFC;border-radius:12px;'
        'padding:14px 15px;margin-bottom:12px;border-left:4px solid #D97706;">'
        f'<div style="font-size:11px;font-weight:700;letter-spacing:0.08em;color:#F59E0B;margin-bottom:6px;">'
        f'POLICY RADAR · {_esc(parsed["day"])}</div>'
    )
    if parsed["headline"]:
        parts.append(
            f'<div style="font-size:16px;font-weight:700;line-height:1.52;color:#FFFFFF;margin-bottom:6px;">'
            f'{_esc(parsed["headline"])}</div>'
        )
    if parsed["why"]:
        parts.append(
            f'<div style="font-size:13px;line-height:1.6;color:#CBD5E1;margin-bottom:10px;">'
            f'{_esc(parsed["why"])}</div>'
        )
    pills = [
        f'<span style="display:inline-block;background:rgba(220,38,38,0.22);color:#FCA5A5;'
        f'border:1px solid rgba(248,113,113,0.35);border-radius:6px;padding:2px 8px;font-size:11.5px;'
        f'font-weight:700;margin-right:6px;">S 级 {len(parsed["s_items"])}</span>',
        f'<span style="display:inline-block;background:rgba(217,119,6,0.22);color:#FCD34D;'
        f'border:1px solid rgba(251,191,36,0.35);border-radius:6px;padding:2px 8px;font-size:11.5px;'
        f'font-weight:700;margin-right:6px;">A 级 {len(parsed["a_items"])}</span>',
    ]
    if macro_list:
        pills.append(
            f'<span style="display:inline-block;background:rgba(16,185,129,0.22);color:#6EE7B7;'
            f'border:1px solid rgba(52,211,153,0.35);border-radius:6px;padding:2px 8px;font-size:11.5px;'
            f'font-weight:700;margin-right:6px;">新发布指标 {len(macro_list)}</span>'
        )
    if stocks_list:
        pills.append(
            f'<span style="display:inline-block;background:rgba(59,130,246,0.22);color:#93C5FD;'
            f'border:1px solid rgba(147,197,253,0.35);border-radius:6px;padding:2px 8px;font-size:11.5px;'
            f'font-weight:700;">自选重点 {imp_stock_cnt}</span>'
        )
    parts.append('<div>' + "".join(pills) + '</div></div>')

    # 2. S 级重点解读卡片
    if parsed["s_items"]:
        parts.append(
            '<div style="font-size:12px;font-weight:700;color:#475569;letter-spacing:0.06em;'
            'margin:14px 2px 8px 2px;">S 级重点解读</div>'
        )
        for it in parsed["s_items"]:
            meta_txt = " · ".join(x for x in (it.get("date"), it.get("source")) if x)
            p_meta = meta_map.get(it.get("url") or "") or {}
            topic = (p_meta.get("topic") or "").strip()
            topic_html = (
                f'<span style="display:inline-block;background:#EFF6FF;color:#1E3A8A;border:1px solid #BFDBFE;'
                f'border-radius:5px;padding:1px 6px;font-size:10.5px;font-weight:700;margin-right:6px;">'
                f'{_esc(topic)}</span>'
                if topic and topic != "其他" else ""
            )
            para_html = "".join(
                f'<p style="margin:0 0 8px 0;font-size:14px;line-height:1.72;color:#334155;">{_esc(p)}</p>'
                for p in (it.get("paras") or [])[:4]
            )
            link_html = ""
            if it.get("url"):
                link_html = (
                    f'<a href="{_safe_url(it["url"])}" style="color:#1E3A8A;font-size:12.5px;'
                    f'font-weight:700;text-decoration:none;white-space:nowrap;">查看原文 ›</a>'
                )
            parts.append(
                '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-left:4px solid #DC2626;'
                'border-radius:10px;padding:12px 13px;margin-bottom:10px;">'
                '<div style="margin-bottom:6px;">'
                '<span style="display:inline-block;background:#FEF2F2;color:#B91C1C;border:1px solid #FECACA;'
                'border-radius:5px;padding:1px 7px;font-size:11px;font-weight:700;margin-right:6px;">S 级</span>'
                f'{topic_html}'
                f'<span style="font-size:12px;color:#64748B;">{_esc(meta_txt)}</span>'
                '</div>'
                f'<div style="font-size:15.5px;font-weight:700;line-height:1.48;color:#0F172A;margin-bottom:9px;">'
                f'{_esc(it["title"])}</div>'
                f'{para_html}'
                '<div style="padding-top:6px;border-top:1px dashed #E2E8F0;text-align:right;">'
                f'{link_html}</div>'
                '</div>'
            )

    # 3. 今日新发布宏观指标（仅当有新发布数据时显示）
    if macro_list:
        parts.append(
            '<div style="font-size:12px;font-weight:700;color:#475569;letter-spacing:0.06em;'
            'margin:14px 2px 8px 2px;">今日新发布宏观指标</div>'
            '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-left:4px solid #10B981;'
            'border-radius:10px;padding:4px 13px;margin-bottom:10px;">'
        )
        for idx, m in enumerate(macro_list):
            border_top = "" if idx == 0 else "border-top:1px solid #F1F5F9;"
            cat = m.get("category") or "宏观"
            cat_color = m.get("category_color") or "#10B981"
            short_name = m.get("short_name") or m.get("name") or ""
            latest_date = m.get("latest_date") or ""
            val_disp = m.get("latest_value_display") or "—"
            unit = m.get("unit") or ""
            d_dir = m.get("delta_dir") or "flat"
            d_color = "#DC2626" if d_dir == "up" else ("#059669" if d_dir == "down" else "#64748B")
            d_txt = f"{m.get('delta_arrow') or ''} {m.get('delta_display') or ''}".strip()
            analysis = _trunc(m.get("analysis_text") or "", 120)
            analysis_html = (
                f'<div style="font-size:13px;line-height:1.62;color:#334155;margin-top:5px;">'
                f'{_esc(analysis)}</div>'
                if analysis else ""
            )
            delta_html = (
                f'<span style="font-size:12px;font-weight:600;color:{d_color};margin-left:8px;">'
                f'{_esc(d_txt)} 较上期</span>'
                if d_txt else ""
            )
            upd_date = (
                m.get("updated_date")
                or (m.get("latest_release_date") or "")[:10]
                or (m.get("latest_created_at") or "")[:10]
            )
            upd_html = (
                f'<span style="font-size:11.5px;color:#94A3B8;margin-left:6px;">更新 {_esc(upd_date)}</span>'
                if upd_date else ""
            )
            link_html = (
                f'<a href="{_safe_url(m.get("source_url") or "")}" style="color:#1E3A8A;'
                f'font-weight:600;text-decoration:none;white-space:nowrap;">官方数据 ›</a>'
                if m.get("source_url") else ""
            )
            parts.append(
                f'<div style="{border_top}padding:10px 0;">'
                '<div style="margin-bottom:4px;">'
                f'<span style="display:inline-block;background:{_esc(cat_color)}1A;color:{_esc(cat_color)};'
                f'border:1px solid {_esc(cat_color)}4D;border-radius:5px;padding:1px 6px;'
                f'font-size:11px;font-weight:700;margin-right:6px;">{_esc(cat)}</span>'
                f'<span style="font-size:13.5px;font-weight:700;color:#0F172A;">{_esc(short_name)}</span>'
                f'<span style="font-size:12px;color:#64748B;margin-left:6px;">{_esc(latest_date)}</span>'
                f'{upd_html}'
                '</div>'
                '<div style="line-height:1.4;">'
                f'<span style="font-size:19px;font-weight:800;color:#0F172A;">{_esc(val_disp)}</span>'
                f'<span style="font-size:12px;color:#64748B;margin-left:3px;">{_esc(unit)}</span>'
                f'{delta_html}'
                '</div>'
                f'{analysis_html}'
                '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:11.5px;color:#64748B;margin-top:5px;">'
                f'<span>{_esc(m.get("source_name") or "")}</span>'
                f'{link_html}</div></div>'
            )
        parts.append('</div>')

    # 4. 自选股重点动态（若有）
    if stocks_list:
        parts.append(
            '<div style="font-size:12px;font-weight:700;color:#475569;letter-spacing:0.06em;'
            'margin:14px 2px 8px 2px;">自选股重点动态</div>'
            '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;padding:4px 13px;margin-bottom:10px;">'
        )
        for idx, st in enumerate(stocks_list):
            cat = st.get("category") or "常规公告"
            if cat == "业绩财报":
                c_bg, c_fg, c_bd = "#FEF2F2", "#B91C1C", "#FECACA"
            elif cat == "重大事项":
                c_bg, c_fg, c_bd = "#FFFBEB", "#92400E", "#FDE68A"
            elif cat == "个股新闻":
                c_bg, c_fg, c_bd = "#EFF6FF", "#1E3A8A", "#BFDBFE"
            else:
                c_bg, c_fg, c_bd = "#F1F5F9", "#475569", "#E2E8F0"

            border_top = "" if idx == 0 else "border-top:1px solid #F1F5F9;"
            st_name = st.get("stock_name") or st.get("code") or ""
            st_code = st.get("code") or ""
            is_ann = st.get("item_type") == "announcement"
            pdf_badge = (
                '<span style="display:inline-block;background:#FEF2F2;color:#B91C1C;border:1px solid #FECACA;'
                'border-radius:4px;padding:0 5px;font-size:10.5px;font-weight:700;margin-left:4px;">PDF</span>'
                if is_ann else ""
            )
            link_label = "查看 PDF ›" if is_ann else "查看原文 ›"
            pub = (st.get("published_at") or "")[:16]
            src = st.get("source_name") or ""
            parts.append(
                f'<div style="{border_top}padding:10px 0;">'
                '<div style="margin-bottom:4px;">'
                f'<span style="display:inline-block;background:#F1F5F9;color:#0F172A;border:1px solid #CBD5E1;'
                f'border-radius:5px;padding:1px 6px;font-size:11px;font-weight:700;margin-right:5px;">'
                f'{_esc(st_name)} {_esc(st_code)}</span>'
                f'<span style="display:inline-block;background:{c_bg};color:{c_fg};border:1px solid {c_bd};'
                f'border-radius:5px;padding:1px 6px;font-size:11px;font-weight:700;">{_esc(cat)}</span>'
                f'{pdf_badge}'
                '</div>'
                f'<div style="font-size:14px;font-weight:600;line-height:1.5;color:#0F172A;margin-bottom:4px;">'
                f'{_esc(_trunc(st.get("title") or "", 64))}</div>'
                '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px;color:#64748B;">'
                f'<span>{_esc(pub)} · {_esc(src)}</span>'
                f'<a href="{_safe_url(st.get("url") or "")}" style="color:#1E3A8A;font-weight:700;'
                f'text-decoration:none;white-space:nowrap;">{link_label}</a>'
                '</div></div>'
            )
        parts.append('</div>')

    # 4. A 级政策精选（正常黑字标题 + 尾部轻量原文入口）
    if parsed["a_items"]:
        shown = parsed["a_items"][:max_a]
        omitted = len(parsed["a_items"]) - len(shown)
        parts.append(
            f'<div style="font-size:12px;font-weight:700;color:#475569;letter-spacing:0.06em;'
            f'margin:14px 2px 8px 2px;">A 级政策精选（{len(shown)}/{len(parsed["a_items"])}）</div>'
            '<div style="background:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;padding:4px 13px;margin-bottom:10px;">'
        )
        for idx, it in enumerate(shown):
            border_top = "" if idx == 0 else "border-top:1px solid #F1F5F9;"
            short_date = (it.get("date") or "")[5:10] or (it.get("date") or "")
            p_meta = meta_map.get(it.get("url") or "") or {}
            topic = (p_meta.get("topic") or "").strip()
            reason = (p_meta.get("reason") or "").strip()
            topic_html = (
                f'<span style="display:inline-block;background:#EFF6FF;color:#1E3A8A;border:1px solid #BFDBFE;'
                f'border-radius:4px;padding:0 5px;font-size:10.5px;font-weight:700;margin-right:6px;">'
                f'{_esc(topic)}</span>'
                if topic and topic != "其他" else ""
            )
            reason_html = (
                f'<div style="background:#F8FAFC;border-left:2px solid #CBD5E1;border-radius:0 5px 5px 0;'
                f'padding:4px 8px;margin:4px 0 5px 0;font-size:12.5px;line-height:1.5;color:#334155;">'
                f'<strong style="color:#475569;">摘要：</strong>{_esc(reason)}</div>'
                if reason else ""
            )
            parts.append(
                f'<div style="{border_top}padding:9px 0;">'
                f'<div style="font-size:13.8px;font-weight:500;line-height:1.52;color:#1E293B;margin-bottom:3px;">'
                f'<span style="display:inline-block;background:#FFFBEB;color:#92400E;border:1px solid #FDE68A;'
                f'border-radius:4px;padding:0 5px;font-size:11px;font-weight:700;margin-right:6px;">{_esc(short_date)}</span>'
                f'{topic_html}'
                f'{_esc(_trunc(it["title"], 48))}</div>'
                f'{reason_html}'
                '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px;color:#64748B;">'
                f'<span>{_esc(it["source"])}</span>'
                f'<a href="{_safe_url(it["url"])}" style="color:#1E3A8A;font-weight:600;'
                f'text-decoration:none;white-space:nowrap;">原文 ›</a>'
                '</div></div>'
            )
        if omitted > 0:
            parts.append(
                f'<div style="border-top:1px solid #F1F5F9;padding:8px 0;text-align:center;'
                f'font-size:12px;color:#64748B;">另有 {omitted} 条 A 级动态及 B 级参考，完整版请查看网页</div>'
            )
        parts.append('</div>')

    # 5. 页脚
    foot_note = parsed["footer"] or parsed["stats"] or "完整交互检索请打开本地 site/index.html"
    site_btn = ""
    if site_url:
        site_btn = (
            f'<div style="margin-bottom:8px;"><a href="{_safe_url(site_url)}" '
            f'style="display:inline-block;background:#1E3A8A;color:#FFFFFF;padding:7px 16px;'
            f'border-radius:8px;font-size:12.5px;font-weight:700;text-decoration:none;">打开完整网页版 ›</a></div>'
        )
    parts.append(
        '<div style="text-align:center;font-size:11.5px;color:#64748B;padding:8px 4px 4px 4px;">'
        f'{site_btn}<div>{_esc(foot_note)}</div></div></div>'
    )

    return parsed["title"], "".join(parts)


# ---------------------------------------------------------------- 发送

def send(cfg: dict, title: str, body: str, template: str = "markdown") -> dict:
    provider = cfg.get("provider", "serverchan")
    key = cfg.get("key", "")

    if provider == "wecom":
        url = cfg.get("webhook", "")
        if not url:
            raise RuntimeError("缺少 WECOM_WEBHOOK")
        payload = {"msgtype": "markdown",
                   "markdown": {"content": f"**{title}**\n\n{body[:3800]}"}}
        r = httpx.post(url, json=payload, timeout=TIMEOUT)
        return {"ok": r.status_code == 200, "provider": provider,
                "status": r.status_code, "detail": r.text[:200]}

    if not key:
        raise RuntimeError("缺少 NOTIFY_KEY（Server酱 的 SendKey 或 PushPlus 的 token）")

    if provider == "pushplus":
        r = httpx.post("https://www.pushplus.plus/send",
                       json={"token": key, "title": title,
                             "content": body, "template": template},
                       timeout=TIMEOUT)
        ok = r.status_code == 200 and r.json().get("code") == 200
        return {"ok": ok, "provider": provider, "status": r.status_code,
                "detail": r.text[:200]}

    # 默认 serverchan
    url = f"https://sctapi.ftqq.com/{key}.send"
    r = httpx.post(url, data={"title": title, "desp": body}, timeout=TIMEOUT)
    ok = r.status_code == 200
    try:
        ok = ok and r.json().get("code", 0) == 0
    except ValueError:
        ok = False
    return {"ok": ok, "provider": provider, "status": r.status_code,
            "detail": r.text[:200]}


def _render_for_provider(text: str, cfg: dict,
                         stock_items: list[dict] | None = None,
                         macro_updates: list[dict] | None = None) -> tuple[str, str, str]:
    provider = cfg.get("provider", "serverchan")
    if provider == "pushplus":
        items = _load_recent_stock_items() if stock_items is None else stock_items
        m_items = _load_today_macro_updates() if macro_updates is None else macro_updates
        parsed = parse_brief(text)
        policy_urls = [it.get("url") or "" for it in parsed["s_items"] + parsed["a_items"]]
        p_meta = _load_policy_meta_by_url(policy_urls)
        title, body = build_push_html(
            text,
            stock_items=items,
            macro_updates=m_items,
            policy_meta=p_meta,
            site_url=cfg.get("site_url", ""),
        )
        return title, body, "html"
    title, body = build_push(text)
    return title, body, "markdown"


def push(brief_path: Path | str | None = None, cfg: dict | None = None,
         stock_items: list[dict] | None = None,
         macro_updates: list[dict] | None = None) -> dict:
    cfg = cfg or load_config()
    path = Path(brief_path) if brief_path else (
        config.ARCHIVE / date.today().isoformat() / "brief.md")
    if not path.exists():
        raise FileNotFoundError(f"找不到日报：{path}")
    title, body, template = _render_for_provider(
        path.read_text(encoding="utf-8"),
        cfg,
        stock_items=stock_items,
        macro_updates=macro_updates,
    )
    result = send(cfg, title, body, template=template)
    result["title"] = title
    result["template"] = template
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="政策雷达 · 推送到微信")
    ap.add_argument("--file", default="", help="指定日报路径，默认今天的")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不发送")
    args = ap.parse_args()

    path = Path(args.file) if args.file else (
        config.ARCHIVE / date.today().isoformat() / "brief.md")
    if not path.exists():
        print(f"找不到日报：{path}")
        return 1

    cfg = load_config()
    text = path.read_text(encoding="utf-8")
    title, body, template = _render_for_provider(text, cfg)
    if args.dry_run:
        print(f"provider={cfg['provider']} template={template} "
              f"key={'已配置' if cfg['key'] else '缺失'} len={len(body)}")
        print(f"\n标题：{title}\n\n{body[:800]}")
        return 0

    result = send(cfg, title, body, template=template)
    result["title"] = title
    result["template"] = template
    print(json.dumps(result, ensure_ascii=False, indent=2)[:500])
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
