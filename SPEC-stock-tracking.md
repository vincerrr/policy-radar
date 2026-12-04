# Spec: A 股上市公司自选追踪 — V1

## Objective
为「政策雷达（Policy Radar）」新增 **A 股自选股信息追踪** 能力：通过命令行维护关注的股票代码，定时或手动同步每家上市公司的 **法定公告（巨潮资讯）** 与 **个股媒体新闻（东方财富）**，使用零大模型消耗的纯规则分类对 `业绩财报` 和 `重大事项` 进行重点标注，并无缝集成至单文件离线网页 `site/index.html` 的「个股追踪」视图中。

## Verified Data Sources & Tech Stack
- **运行环境**：Python + `httpx`（`trust_env=False`）+ `sqlite3`（零新增重型依赖）。
- **股票代码与 `orgId` 反查（巨潮资讯）**：
  - `POST http://www.cninfo.com.cn/new/information/topSearch/query`
  - 请求体：`keyWord=<code>`, `maxNum=10`
  - 精确匹配 `code`，优先选择 `category == "A股"` 且非退市条目，获取简称（`zwjc`）与机构 ID（`orgId`）。
- **法定公告（巨潮资讯）**：
  - `POST http://www.cninfo.com.cn/new/hisAnnouncement/query`
  - 参数：`pageNum`, `pageSize=30`, `column` (`sse`/`szse`/`bj`), `tabName="fulltext"`, `stock="{code},{orgId}"`, `seDate="{start}~{end}"`, `isHLtitle="false"`
  - PDF 原文：`https://static.cninfo.com.cn/{adjunctUrl}`。
- **个股新闻（东方财富）**：
  - `GET https://search-api-web.eastmoney.com/search/jsonp`（`cmsArticleWebOld`，附 `Referer: https://so.eastmoney.com/`）
  - 优先尝试按时间排序（`sort="time"`），若返回异常或空结果自动回退 `sort="default"` 并在本地按发布时间排序；入库前校验标题/摘要包含股票代码或核心简称并过滤 ETF 营销软文，同时做同股标题相似度去重。

## Commands
```powershell
# 添加自选股（支持批量；首次添加自动回补近 30 天公告 + 14 天新闻并重建网页）
python -m policy_radar.stocks add 600519 300750
python -m policy_radar.stocks add 000858 --note 白酒观察

# 查看当前自选股与各股最新动态统计
python -m policy_radar.stocks list

# 移出自选股（默认软隐藏，加 --purge 彻底清除历史数据；同步重建网页）
python -m policy_radar.stocks remove 000858

# 手动同步自选股（默认近 7 天，自动重建 site/index.html）
python -m policy_radar.stocks sync --days 7

# 每日主流程（默认顺带同步自选股并重建网页；可加 --no-stocks 跳过）
python -m policy_radar.daily
python -m policy_radar.daily --no-stocks
```

## Project Structure
- `policy_radar/store.py`：新增 `watchlist` 与 `stock_items` 两张独立表及相关读写辅助函数。
- `policy_radar/stocks.py`：代码标准化、巨潮元数据解析与公告抓取、东财新闻解析与过滤、规则分类、同股新闻去重、同步编排与 CLI。
- `policy_radar/daily.py`：新增 `--no-stocks` 参数；每日主流程结束后自动同步自选股并重建 `site/index.html`。
- `policy_radar/site.py`：导出 `stocks` 内联数据；离线页面新增「宏观政策 | 个股追踪」切换、自选股侧栏、KPI 统计、分类筛选、关键词搜索及重点公告突出高亮。
- `tests/test_stocks.py` / `tests/test_site.py`：离线单测与页面结构/JS 语法验证。

## Data Model & Rule Classification
- **`watchlist`**：`code (PK)`, `name`, `exchange`, `org_id`, `note`, `added_at`, `active`。
- **`stock_items`**：`id (PK)`, `code`, `item_type` (`announcement` | `news`), `category` (`业绩财报` | `重大事项` | `常规公告` | `个股新闻`), `is_important` (`1` | `0`), `source_id`, `source_name`, `title`, `summary`, `url`, `published_at`, `first_seen`，唯一索引 `(code, source_id, url)`。
- **分类与重点标注规则**：
  - `业绩财报`（`is_important=1`）：年报/半年报/季报/业绩预告/业绩快报/主要经营数据/产销快报等（显式排除「业绩说明会」「投资者说明会」）。
  - `重大事项`（`is_important=1`）：增减持、回购、分红/利润分配、定增/可转债、并购重组、重大合同/中标、对外投资、停复牌、诉讼/仲裁、立案/处罚/问询函/监管函、实控人变更、股权激励、解禁等。
  - `常规公告`（`is_important=0`）：其余法定公告。
  - `个股新闻`（`is_important=0`）：个股媒体资讯。

## Testing Strategy & Success Criteria
- 离线单元测试（`tests/test_stocks.py` 与 `tests/test_site.py`）覆盖代码标准化、沪深北交所推断、巨潮搜索与分页解析、东财 JSONP 解析与防串票过滤、规则分类、新闻去重、存储 CRUD、CLI 子命令、`daily.py` 集成和静态页 JSON/JS 合法性。
- 全量 `python -m pytest -q` 通过；`site/index.html` 生成脚本通过 `node --check`；使用真实接口完成端到端只读/隔离库冒烟验证，且不污染用户生产库 `data/policy.db`。

## Boundaries
- **Always**: 保持 `site/index.html` 单文件离线 `file://` 可用（无外部 CDN、无 emoji、转义 `</` 为 `<\/`）；确保原有宏观政策视图与 153 个既有测试不受破坏；单只股票抓取异常不影响其他股票或宏观日报。
- **Ask first**: 改动现有 `news_items` / `analyses` 表结构或接入付费/有 Token 消耗的 LLM 步骤。
- **Never**: 在测试或脚本中向用户生产库 `data/policy.db` 写入未请求的测试自选股，或在代码与输出中暴露 `.env` 密钥。

## Out of Scope (Deferred to V2)
- 重大公告 / 财报 PDF 正文解析与 LLM AI 解读、利好/利空评级（消耗 Token，V1 显式排除）。
- 重大公告微信 / 企业微信主动推送。
- 券商研报、互动易问答、实时行情/估值（PE/PB）与宏观政策行业联动。
- 本地常驻 Web 服务实现浏览器内直接增删自选股。
