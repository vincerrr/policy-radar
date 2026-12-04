# 接续点

> 2026-12-04 16:30 存档。下次从这里继续。

## 现在能跑

```powershell
python -m policy_radar.daily            # 宏观采集 → 正文 → LLM分级 → 解读 → 日报 → 自选股同步 → 网页更新
python -m policy_radar.daily --no-llm   # 只采集与规则分级（不调模型）
python -m policy_radar.daily --no-stocks --notify  # 跳过自选股同步并推送微信
python -m policy_radar.stocks add 600519 300750    # 添加自选股（自动回补30天公告+14天新闻并更新网页）
python -m policy_radar.stocks list                 # 查看自选股清单与近30天统计
python -m policy_radar.stocks sync --days 7        # 手动同步自选股动态并更新网页
python -m policy_radar.stocks remove 600519        # 移出自选（加 --purge 彻底清除历史）
python -m policy_radar.site --days 60              # 单独重建离线网页
python -m policy_radar.interpret --brief --news-id 1
```

产物与当前数据状态：

| 路径 | 内容与当前状态 |
|---|---|
| `archive/<日期>/brief.md` | 日报（最近已生成 `archive/2026-12-03/brief.md`） |
| `site/index.html` | 离线单文件双视图网页（约 113 KB，双击即开） |
| `data/policy.db` | SQLite：宏观 `news_items=59`、`analyses=6`；自选股 `watchlist=1`（`603871.SH 嘉友国际`）、`stock_items=6`（重点 2 条） |
| `data/raw/<日期>/` | 原始响应，可按哈希重放 |
| `SPEC-stock-tracking.md` | A 股自选股追踪 V1 规格文档 |

## 已完成

- **宏观政策信源重构为纯媒体双源**：`华尔街见闻·直播`（`api-one-wscn.awtmt.com`）+ `新浪财经·7x24`（`zhibo.sina.com.cn`），带跨媒体标题去重（`dedup_media`）；已停用并清理历史 4 个官网源数据。
- **LLM 智能分级 + 政府网按需补全文**：`grade_with_llm` 按「是否官方政策发布（`is_official_policy`）+ 影响强度（`impact 1-5`）」判 S/A/B，S 级每日上限 3 条；推理模型（如 `k3`）HTTP 400 自动以 `temperature=1` 重试；S 级短快讯自动通过 `sousuo.www.gov.cn` 按需反查官方原文。
- **A 股上市公司自选追踪（V1）**：`policy_radar/stocks.py` + `watchlist`/`stock_items` 表，支持巨潮资讯法定公告（直链 PDF）+ 东方财富个股媒体新闻，纯规则（零 Token）重点标注 `业绩财报` 与 `重大事项`（已补充 `合作备忘录`、`合作框架协议`），并与 `daily.py` 默认联动。
- **离线单文件网页升级**：按极简金融风重构浅/深色双主题页面，新增「宏观政策 | 个股追踪」视图切换、自选股侧栏、KPI 筛选、`业绩财报`/`重大事项`重点视觉标注、`/` 快捷键与关键词高亮。
- **微信移动端卡片推送 + 云端 GitHub Actions 就绪**：`notify.py` 针对 PushPlus 升级内联 CSS 移动端卡片并合并自选股动态；`interpret.py` 支持环境变量读取密钥；新增 `watchlist.txt` 清单同步、`requirements.txt`、`.gitignore` 与 `.github/workflows/daily.yml`（北京时间每天 20:00 自动跑批并回写数据库/网页）。
- **单元测试全部通过**：`python -m pytest -q` 全绿（不联网），15 个集成测试默认跳过。

## 已知注意点（下次别重复踩）

1. **Windows 本机代理与 TLS 握手**：抓取国内数据源的 `httpx.Client` 需带 `trust_env=False`（`daily.py`、`enrich.py`、`stocks.py` 已配置）；当前执行环境沙盒默认禁外网，跑真实采集需允许出网。
2. **推理模型参数限制**：`k3` 只接受 `temperature=1`，且会消耗 `reasoning_tokens`，`max_tokens` 不能设得过小。
3. **`--no-llm` 规则兜底未含 `sina_live`**：`grade.py` 的规则兜底函数中仅将 `wscn_live` 映射为 `A`，`sina_live` 仍落入 `B`（仅在 `--no-llm` 或模型异常回退时触发）。
4. **`tests/test_integration.py` 含旧官网源用例**：`sources.SOURCES` 已切换为双媒体源，但集成测试里还保留对旧官网源的断言。
5. **定时任务与新闻窗口观察**：`run_daily.cmd` 需用户在本机以普通权限注册 `schtasks`；部分中小盘自选股新闻频率较低（如 `603871` 最近新闻在 14 天外），首次可按需用 `sync --days 30` 补抓。

## 下次接这里（待办清单）

### 1. 立即可做 / 运维与收尾
1. 补跑今天的宏观日报（`2026-12-04`）：`python -m policy_radar.daily`
2. 把你关注的其他自选股加入追踪（或对 `603871` 补拉近 30 天新闻 `python -m policy_radar.stocks sync 603871 --days 30`）
3. 本机注册 Windows 定时任务（`schtasks`），并按需配置 `.env` 的微信推送通道（Server酱 / PushPlus / 企微）
4. 小修复清理：`grade.py` 规则兜底补上 `sina_live`；更新 `tests/test_integration.py` 与双媒体源/自选股对齐

### 2. 个股追踪（V2）
1. 提升新闻信噪比（只保留标题含公司简称/代码的个股新闻，过滤正文顺带提及的盘面汇总文）
2. 重大公告（财报/增减持/重大合同/问询函等）PDF 文本抽取 + AI 解读与利好利空研判
3. 重大公告/触发条件接入微信推送通知
4. 扩展维度：券商研报、互动易/上证 e 互动问答、基础估值/行情快照、宏观政策与个股行业联动

### 3. 宏观政策路线图（原设计方案剩余项）
1. `v2 schema`（claims 拆 `fact` / `inference` 并用 `based_on` 指向依据）与 `events` / `threads` 主线追踪
2. 历史政策对照（借助政府网检索同类旧文件，填充 `different_from_last_time`）
3. PDF 附件正文解析与 6 段式日报增强（昨日核查表、问答 CLI `ask` 等）

## 说明

`probe/` 下是一次性调查脚本，不是产品代码，留着当证据。真正维护的核心模块都在 `policy_radar/`。
