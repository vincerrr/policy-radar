# 政策雷达（Policy Radar）

面向宏观政策与 A 股自选公司的双视图情报系统：自动采集财经媒体政策快讯与上市公司公告/新闻，结合大模型筛选 S 级重要政策生成解读与 5 分钟日报，并渲染为一个双击即可打开的离线单文件网页。

> 当前进度：**双媒体政策采集 + LLM 智能分级解读 + A 股自选股追踪 V1 + 离线双视图网页已跑通**。

## 现在能做什么

```powershell
# 每日全流程：宏观采集 → 补正文 → LLM分级 → S级解读 → 生成日报 → 同步自选股 → 重建网页
python -m policy_radar.daily
python -m policy_radar.daily --no-llm           # 只采集和规则分级，不调模型
python -m policy_radar.daily --no-stocks        # 跳过自选股同步
python -m policy_radar.daily --days 30          # 回看 30 天

# A 股自选股管理与同步
python -m policy_radar.stocks add 600519 300750 --note 观察
python -m policy_radar.stocks list
python -m policy_radar.stocks sync --days 14
python -m policy_radar.stocks remove 600519     # 默认软隐藏；加 --purge 清除历史

# 单模块运行
python -m policy_radar.site --days 60           # 单独重建 site/index.html
python -m policy_radar.enrich                   # 单独补抓正文
python -m policy_radar.interpret --brief --news-id 3
```

产物：

| 路径 | 内容 |
|---|---|
| `archive/<日期>/brief.md` | 当日宏观政策纪要（Markdown） |
| `site/index.html` | 离线单文件双视图网页（`宏观政策` + `个股追踪`，支持浅/深色切换与全本地搜索） |
| `data/policy.db` | SQLite：宏观条目/正文/分级/解读/核心判断 + 自选股 `watchlist` 与 `stock_items` |
| `data/raw/<日期>/` | 原始 HTTP 响应存档，按哈希去重 |

## 宏观政策模块

### 信源与去重
- 当前主采集源为双媒体快讯：**华尔街见闻·直播**（`wscn_live`）与 **新浪财经·7x24**（`sina_live`），覆盖国务院及各部委动态，并内置跨媒体标题相似度去重（`dedup_media`）。
- 历史 4 个官网源适配代码仍保留在 `policy_radar/sources.py` 供单测与参考，已从默认采集列表移除。
- 对判定为 **S 级** 且正文不足 500 字的媒体快讯，自动通过中国政府网检索接口（`sousuo.www.gov.cn`）按需反查官方原文补全正文。

### 大模型分级（`grade_with_llm`）与两档解读

| 级别 | 判据（大模型判定） | 处理 |
|---|---|---|
| **S** | `is_official_policy = true` 且 `impact >= 4`（每日上限 3 条，超出按影响力和时间降为 A） | 单独成节，生成 AI 政策解读 + 跨条汇总「核心判断」 |
| **A** | `is_official_policy = true` 且 `impact <= 3` | 进 A 级列表展示标题与摘要 |
| **B** | `is_official_policy = false`（非官方政策/市场杂讯） | 次要展示 |

支持结构化（表格 + 传导链 + 引用校验）与 `--brief`（四段散文 + 引号/数字核对）两档解读；若传入 `--no-llm` 或未配置密钥，自动回退为规则分级。兼容要求 `temperature=1` 的推理模型（如 `k3`）。

## A 股自选股追踪（V1）

详见设计规格 [SPEC-stock-tracking.md](SPEC-stock-tracking.md)：
- **股票反查与法定公告**：接入巨潮资讯网公开接口，兼容沪/深/北交所，公告直链官方 PDF 原文。
- **个股媒体新闻**：接入东方财富资讯检索接口，自动过滤 ETF 营销软文并按同股标题相似度去重。
- **零 Token 重点标注**：不调大模型，纯规则把公告归类为 **`业绩财报`**、**`重大事项`**（如增减持、回购、分红、定增、并购重组、重大合同/合作备忘录、诉讼立案等）与 `常规公告`，并在网页「个股追踪」标签中对前两类做红/琥珀色重点高亮。

## 目录

```text
policy_radar/
  config.py     路径、UA、抓取参数
  sources.py    媒体快讯源（华尔街见闻 + 新浪财经）与历史官网适配器
  extract.py    正文提取（已知容器 + 通用兜底）
  enrich.py     补抓正文 + S 级短快讯反查政府网原文
  grade.py      LLM 分级（S/A/B + S 级上限）与规则兜底
  interpret.py  AI 解读、引用核对与每日「核心判断」
  stocks.py     A 股自选股管理、巨潮公告与东财新闻采集、规则重点标注
  store.py      SQLite 读写与迁移
  daily.py      每日主流程（宏观日报 + 自选股联动 + 网页重建）
  site.py       离线单文件双视图静态网页生成器
  notify.py     微信/企微推送
tests/          单元测试（178 个离线用例）与集成测试（15 个在线用例）
```

## 测试

```powershell
python -m pytest -q                # 178 passed（纯离线，不联网）
python -m pytest -m integration    # 15 个集成测试（真实网络 + 模型调用，跑在临时库）
```

## 每日定时

```powershell
schtasks /Create /TN "政策雷达-每日采集" /TR "\"D:\File\VibeCodingProject\Financial information collection\run_daily.cmd\"" /SC DAILY /ST 20:00 /F
```

## 推送到微信

个人微信没有官方接口——可行的是三条间接通道：

| 通道 | 配置 | 消息落在哪 |
|---|---|---|
| **serverchan**（推荐） | `NOTIFY_PROVIDER=serverchan` + `NOTIFY_KEY=SendKey` | 微信里收到服务号消息 |
| pushplus | `NOTIFY_PROVIDER=pushplus` + `NOTIFY_KEY=token` | 同上 |
| wecom | `NOTIFY_PROVIDER=wecom` + `WECOM_WEBHOOK=…` | 企业微信群（不在微信里） |

**配置（3 分钟）**

1. 打开 <https://sct.ftqq.com>，微信扫码登录，复制 SendKey
2. 把 `.env.example` 复制成 `.env`，填入 `NOTIFY_KEY`
3. 预览：`python -m policy_radar.notify --dry-run`
4. 发送：`python -m policy_radar.notify`（或在 `run_daily.cmd` 中给 `daily` 加上 `--notify`）

推送内容是宏观日报正文（去掉 B 级折叠块，超 6000 字截断）。

## 下一步

- **近期**：更新 `tests/test_integration.py` 与纯媒体信源对齐；为 `grade.py` 规则兜底补充 `sina_live`；优化个股新闻相关性过滤。
- **自选股 V2**：重大公告 PDF 解析与 AI 解读、重大公告微信提醒、研报/互动易/行业政策联动。
- **宏观路线图**：`v2 schema`（fact / inference 分离）、历史同类政策对照、PDF 正文解析、`ask` 问答命令。
