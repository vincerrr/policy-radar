# -*- coding: utf-8 -*-
"""存储层：SQLite。原始响应落文件，索引与归一化结果入库。"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from . import config
from .sources import Link

SCHEMA = """
create table if not exists raw_documents (
  id           integer primary key,
  source_id    text not null,
  url          text not null,
  fetched_at   text not null,
  http_status  integer,
  content_hash text not null,
  payload_path text not null,
  unique (source_id, content_hash)
);

create table if not exists news_items (
  id           integer primary key,
  source_id    text not null,
  source_name  text not null,
  group_name   text not null,
  url          text not null,
  title        text not null,
  published_at text,
  doc_no       text,
  body         text,
  body_fetched_at text,
  attachments  text,
  grade        text,
  trust        text default 'official',   -- official | media
  source_tags  text default '',
  importance   integer default 0,
  topic        text default '',
  grade_reason text default '',
  first_seen   text not null,
  unique (source_id, url)
);

create table if not exists source_health (
  source_id  text not null,
  run_date   text not null,
  status     text not null,       -- ok | empty | error
  fetched    integer default 0,
  parsed     integer default 0,
  new_items  integer default 0,
  note       text,
  primary key (source_id, run_date)
);

create index if not exists idx_news_pub on news_items (published_at);
create index if not exists idx_news_source on news_items (source_id);

create table if not exists analyses (
  id              integer primary key,
  news_id         integer not null,
  model           text,
  prompt_version  text not null,
  output          text,
  confidence      text,
  input_tokens    integer,
  output_tokens   integer,
  citation_total  integer,
  citation_ok     integer,
  created_at      text not null,
  unique (news_id, prompt_version)
);

-- 每日一句话判断：按（日期, 指纹）缓存，S 级集合没变就不重复调模型
create table if not exists daily_digests (
  run_date     text not null,
  fingerprint  text not null,
  output       text,
  created_at   text not null,
  primary key (run_date, fingerprint)
);

-- 自选股清单
create table if not exists watchlist (
  code      text primary key,
  name      text not null,
  exchange  text not null,
  org_id    text not null,
  note      text default '',
  added_at  text not null,
  active    integer not null default 1
);

-- 上市公司公告与个股新闻
create table if not exists stock_items (
  id           integer primary key,
  code         text not null,
  item_type    text not null,       -- announcement | news
  category     text not null,       -- 业绩财报 | 重大事项 | 常规公告 | 个股新闻
  is_important integer not null default 0,
  source_id    text not null,
  source_name  text not null,
  title        text not null,
  summary      text default '',
  url          text not null,
  published_at text,
  first_seen   text not null,
  unique (code, source_id, url)
);
create index if not exists idx_stock_items_code_pub on stock_items (code, published_at desc);
create index if not exists idx_stock_items_pub on stock_items (published_at desc);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _migrate(conn)
    conn.commit()
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """给旧库补列，避免删库重来。"""
    cols = {r[1] for r in conn.execute("pragma table_info(news_items)")}
    for col, decl in (("body", "text"), ("body_fetched_at", "text"),
                      ("attachments", "text"), ("grade", "text"),
                      ("trust", "text default 'official'"),
                      ("source_tags", "text default ''"),
                      ("importance", "integer default 0"),
                      ("topic", "text default ''"),
                      ("grade_reason", "text default ''")):
        if col not in cols:
            conn.execute(f"alter table news_items add column {col} {decl}")


def items_without_body(conn: sqlite3.Connection, limit: int = 50) -> list[sqlite3.Row]:
    return list(conn.execute(
        "select * from news_items where body is null or length(body) = 0 "
        "order by published_at desc limit ?", (limit,)
    ))


def items_all(conn: sqlite3.Connection, limit: int = 50) -> list[sqlite3.Row]:
    return list(conn.execute(
        "select * from news_items order by published_at desc limit ?", (limit,)
    ))


def get_item(conn: sqlite3.Connection, item_id: int) -> sqlite3.Row | None:
    return conn.execute("select * from news_items where id = ?", (item_id,)).fetchone()


def pick_for_analysis(conn: sqlite3.Connection,
                      prompt_version: str = "policy-v1") -> sqlite3.Row | None:
    """挑一条有正文、在该模式下还没解读过、正文最长的。"""
    return conn.execute(
        "select * from news_items n "
        "where length(coalesce(n.body,'')) >= 200 "
        "  and not exists (select 1 from analyses a "
        "                  where a.news_id = n.id and a.prompt_version = ?) "
        "order by length(n.body) desc limit 1",
        (prompt_version,),
    ).fetchone()


def save_analysis(conn: sqlite3.Connection, news_id: int, model: str,
                  prompt_version: str, output: str, confidence: str,
                  usage: dict, stats: dict) -> None:
    conn.execute(
        "insert or replace into analyses"
        "(news_id,model,prompt_version,output,confidence,input_tokens,"
        " output_tokens,citation_total,citation_ok,created_at) "
        "values (?,?,?,?,?,?,?,?,?,?)",
        (news_id, model, prompt_version, output, confidence,
         usage.get("prompt_tokens"), usage.get("completion_tokens"),
         stats.get("total"), stats.get("cited"),
         datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()


def set_body(conn: sqlite3.Connection, item_id: int, body: str,
             attachments: str = "") -> None:
    conn.execute(
        "update news_items set body = ?, attachments = ?, body_fetched_at = ? where id = ?",
        (body, attachments, datetime.now().isoformat(timespec="seconds"), item_id),
    )
    conn.commit()


def set_grade(conn: sqlite3.Connection, item_id: int, grade: str,
              topic: str | None = None, reason: str | None = None) -> None:
    if topic is not None or reason is not None:
        conn.execute(
            "update news_items set grade = ?, topic = ?, grade_reason = ? where id = ?",
            (grade, (topic or "").strip(), (reason or "").strip(), item_id),
        )
    else:
        conn.execute("update news_items set grade = ? where id = ?", (grade, item_id))
    conn.commit()


def get_digest(conn: sqlite3.Connection, run_date: str, fingerprint: str) -> str | None:
    row = conn.execute(
        "select output from daily_digests where run_date = ? and fingerprint = ?",
        (run_date, fingerprint)).fetchone()
    return row[0] if row else None


def get_latest_digest_entry(conn: sqlite3.Connection) -> tuple[str | None, dict | None]:
    row = conn.execute(
        "select run_date, output from daily_digests order by run_date desc, created_at desc limit 1"
    ).fetchone()
    if not row:
        return None, None
    try:
        parsed = json.loads(row[1])
    except (json.JSONDecodeError, TypeError):
        return None, None
    if isinstance(parsed, dict) and parsed.get("headline"):
        return row[0], parsed
    return None, None


def get_latest_digest(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute(
        "select output from daily_digests order by run_date desc, created_at desc limit 1"
    ).fetchone()
    if not row:
        return None
    try:
        return json.loads(row[0])
    except (json.JSONDecodeError, TypeError):
        return None


def get_digest_for_date(conn: sqlite3.Connection, run_date: str) -> dict | None:
    row = conn.execute(
        "select output from daily_digests where run_date = ? "
        "order by created_at desc limit 1", (run_date,)).fetchone()
    if not row:
        return None
    try:
        return json.loads(row[0])
    except (json.JSONDecodeError, TypeError):
        return None


def digests_between(conn: sqlite3.Connection, start_date: str, end_date: str) -> dict[str, dict]:
    """返回日期区间内每天最新一条核心判断，按 YYYY-MM-DD 索引。"""
    out: dict[str, dict] = {}
    for row in conn.execute(
        "select run_date, output from daily_digests "
        "where run_date >= ? and run_date <= ? "
        "order by run_date asc, created_at asc",
        (start_date, end_date),
    ):
        try:
            parsed = json.loads(row[1])
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(parsed, dict) and parsed.get("headline"):
            out[row[0]] = parsed
    return out


def save_digest(conn: sqlite3.Connection, run_date: str, fingerprint: str,
                output: str) -> None:
    conn.execute(
        "insert or replace into daily_digests (run_date, fingerprint, output, created_at) "
        "values (?,?,?,?)",
        (run_date, fingerprint, output, datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()


def briefs_for(conn: sqlite3.Connection, prompt_version: str) -> dict[int, str]:
    """已有的解读正文，按 news_id 索引，避免重复调模型。"""
    out: dict[int, str] = {}
    for row in conn.execute(
            "select news_id, output from analyses where prompt_version = ?",
            (prompt_version,)):
        try:
            out[row[0]] = json.loads(row[1]).get("text", "")
        except (json.JSONDecodeError, TypeError):
            # 只吞"这条不是合法 JSON"，别吞掉 NameError 之类的真 bug
            continue
    return out


def save_raw(conn: sqlite3.Connection, source_id: str, url: str, status: int,
             content: bytes, ext: str) -> str:
    """原始响应写盘 + 登记哈希。同一内容重复抓不会重复写。"""
    digest = hashlib.sha256(content).hexdigest()
    day = datetime.now().strftime("%Y-%m-%d")
    folder = config.RAW / day
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{source_id}-{digest[:12]}.{ext}"
    if not path.exists():
        path.write_bytes(content)
    conn.execute(
        "insert or ignore into raw_documents"
        "(source_id,url,fetched_at,http_status,content_hash,payload_path) "
        "values (?,?,?,?,?,?)",
        (source_id, url, datetime.now().isoformat(timespec="seconds"),
         status, digest, str(path.relative_to(config.ROOT))),
    )
    conn.commit()
    return str(path)


def upsert_news(conn: sqlite3.Connection, source_name: str, links: list[Link]) -> int:
    """按 (source_id, url) 幂等插入，返回真正新增的条数。"""
    now = datetime.now().isoformat(timespec="seconds")
    inserted = 0
    for link in links:
        cur = conn.execute(
            "insert or ignore into news_items"
            "(source_id,source_name,group_name,url,title,published_at,doc_no,"
            " trust,source_tags,importance,body,first_seen) "
            "values (?,?,?,?,?,?,?,?,?,?,?,?)",
            (link.source_id, source_name, link.group, link.url, link.title,
             link.published_at, link.doc_no, link.trust,
             getattr(link, "source_tags", "") or "",
             int(getattr(link, "importance", 0) or 0),
             link._full or None, now),
        )
        inserted += cur.rowcount
    conn.commit()
    return inserted


def record_health(conn: sqlite3.Connection, source_id: str, run_date: str,
                  status: str, fetched: int, parsed: int, new_items: int,
                  note: str = "") -> None:
    conn.execute(
        "insert or replace into source_health"
        "(source_id,run_date,status,fetched,parsed,new_items,note) values (?,?,?,?,?,?,?)",
        (source_id, run_date, status, fetched, parsed, new_items, note),
    )
    conn.commit()


def items_between(conn: sqlite3.Connection, start: str, end: str) -> list[sqlite3.Row]:
    return list(conn.execute(
        "select * from news_items where published_at is null "
        "or (published_at >= ? and published_at <= ?) order by published_at desc, id desc",
        (start, end),
    ))


def total_count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("select count(*) from news_items").fetchone()[0])


def health_rows(conn: sqlite3.Connection, run_date: str) -> list[sqlite3.Row]:
    return list(conn.execute(
        "select * from source_health where run_date = ?", (run_date,)
    ))


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


# ---------------------------------------------------------------- 自选股存储

def upsert_watchlist(conn: sqlite3.Connection, code: str, name: str,
                     exchange: str, org_id: str, note: str = "") -> bool:
    """新增或重新激活自选股。仅当新插入或从停用恢复时返回 True。"""
    now = datetime.now().isoformat(timespec="seconds")
    prev = conn.execute(
        "select active from watchlist where code = ?", (code,)
    ).fetchone()
    if prev is None:
        conn.execute(
            "insert into watchlist(code, name, exchange, org_id, note, added_at, active) "
            "values (?,?,?,?,?,?,1)",
            (code, name, exchange, org_id, note, now),
        )
        conn.commit()
        return True

    if note:
        conn.execute(
            "update watchlist set name = ?, exchange = ?, org_id = ?, note = ?, active = 1 "
            "where code = ?",
            (name, exchange, org_id, note, code),
        )
    else:
        conn.execute(
            "update watchlist set name = ?, exchange = ?, org_id = ?, active = 1 "
            "where code = ?",
            (name, exchange, org_id, code),
        )
    conn.commit()
    return int(prev["active"]) == 0


def remove_watchlist(conn: sqlite3.Connection, code: str, purge: bool = False) -> bool:
    """停用或彻底删除自选股。目标存在时返回 True。"""
    row = conn.execute("select code from watchlist where code = ?", (code,)).fetchone()
    if not row:
        return False
    if purge:
        conn.execute("delete from stock_items where code = ?", (code,))
        conn.execute("delete from watchlist where code = ?", (code,))
    else:
        conn.execute("update watchlist set active = 0 where code = ?", (code,))
    conn.commit()
    return True


def list_watchlist(conn: sqlite3.Connection, active_only: bool = True) -> list[sqlite3.Row]:
    sql = "select * from watchlist"
    if active_only:
        sql += " where active = 1"
    sql += " order by added_at asc, code asc"
    return list(conn.execute(sql))


def get_watchlist_stock(conn: sqlite3.Connection, code: str) -> sqlite3.Row | None:
    return conn.execute("select * from watchlist where code = ?", (code,)).fetchone()


def upsert_stock_items(conn: sqlite3.Connection, items: list[dict]) -> int:
    """按 (code, source_id, url) 幂等写入个股动态，返回新增条数。"""
    if not items:
        return 0
    now = datetime.now().isoformat(timespec="seconds")
    inserted = 0
    for it in items:
        cur = conn.execute(
            "insert or ignore into stock_items"
            "(code, item_type, category, is_important, source_id, source_name,"
            " title, summary, url, published_at, first_seen) "
            "values (?,?,?,?,?,?,?,?,?,?,?)",
            (
                it["code"],
                it["item_type"],
                it["category"],
                int(bool(it.get("is_important", 0))),
                it["source_id"],
                it["source_name"],
                it["title"],
                it.get("summary") or "",
                it["url"],
                it.get("published_at"),
                now,
            ),
        )
        inserted += cur.rowcount
    conn.commit()
    return inserted


def stock_items_between(conn: sqlite3.Connection, start: str, end: str,
                        codes: list[str] | None = None) -> list[sqlite3.Row]:
    """查询指定日期区间内的自选股动态（默认仅返回 active=1 的股票）。"""
    params: list = [start, end]
    if codes is not None:
        if not codes:
            return []
        placeholders = ",".join("?" for _ in codes)
        filter_sql = f"s.code in ({placeholders})"
        params.extend(codes)
    else:
        filter_sql = "w.active = 1"

    sql = (
        "select s.*, w.name as stock_name, w.exchange as exchange "
        "from stock_items s "
        "join watchlist w on w.code = s.code "
        "where (s.published_at is null "
        "       or (substr(s.published_at, 1, 10) >= ? "
        "           and substr(s.published_at, 1, 10) <= ?)) "
        f"  and {filter_sql} "
        "order by s.published_at desc, s.id desc"
    )
    return list(conn.execute(sql, params))


def stock_item_titles(conn: sqlite3.Connection, code: str, since: str) -> list[str]:
    return [
        r[0]
        for r in conn.execute(
            "select title from stock_items where code = ? "
            "and (published_at is null or substr(published_at, 1, 10) >= ?)",
            (code, since),
        )
    ]


def stock_stats(conn: sqlite3.Connection, since: str) -> dict[str, dict]:
    """按股票汇总自 since 以来的条数、重点数与最新时间。"""
    rows = conn.execute(
        "select code, count(*) as cnt, "
        "coalesce(sum(is_important), 0) as imp, "
        "max(published_at) as latest "
        "from stock_items "
        "where published_at is null or substr(published_at, 1, 10) >= ? "
        "group by code",
        (since,),
    ).fetchall()
    return {
        r["code"]: {
            "count": int(r["cnt"]),
            "important": int(r["imp"]),
            "latest": r["latest"],
        }
        for r in rows
    }
