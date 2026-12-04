# 财经资讯 AI 政策解读系统 · 设计 v1.1

> 状态：**定稿**（v1.0 2026-10-23 → v1.1 同日，采集层按实测结果修正）。
> v1.1 修正：**不需要 Playwright**。政府网提供静态 JSON，发改委是跳转不是防护。详见 §3.1。

---

## 0. 决策记录

| # | 决策 | 结论 | 依据 |
|---|---|---|---|
| 1 | 定位 | **自用研究工具**，不对多用户、不商业化 | 不背合规与计费复杂度 |
| 2 | 内容范围 | **只做政策**：不碰个股、行情、公司新闻、市场传闻 | 窄而深，政策是主轴 |
| 3 | 市场范围 | 中国政策全量 + 美联储/美财政部两条线 | 跨市场传导链才有差异化 |
| 4 | 时效 | **每日一刊，20:00** | 政策解读的价值不在秒级 |
| 5 | 输出形态 | **Markdown 落盘 + 静态网页**（数据内联，`file://` 可开） | 无服务器、可手改、可进 git |
| 6 | 归档 | 事件 + 主题线 + 政策原文，**支持提问** | 归档的价值出口是"追一条线" |
| 7 | 部署 | 本地 Windows，计划任务每日 20:00 跑批 | 零运维 |
| 8 | 重算 | 不批量重跑历史，按需单条；旧版本保留 | 成本可控、可解释 |

**已放弃**：实时告警、分钟级延迟、多用户、移动端、个股映射。

---

## 1. 产品定义

> 每天晚上 20:00，给你一份 5 分钟能读完的**政策变化纪要**：今天什么变了、为什么变、影响谁、昨天说的事兑现了没有、明天盯什么。
> 想追一条线时，能问归档：「化债这条线现在什么状态」，答案带出处。

### 用户故事

1. 20:05 打开 `site/index.html`，先看一句话判断，判断今天值不值得细读。
2. 有 S 级事件，展开看机制链和引用；没有，看短刊的三条观察。
3. 扫一眼「昨日清单兑现」——昨天说盯 MLF 续作，今天续作了没有。
4. 周末想复盘，`ask "过去三个月房地产政策是怎么演进的"`，得到带引用的时间线。

### 明确不做

- 不做行情看板（用同花顺/东财）
- 不做个股影响（只到行业/资产类别）
- 不做实时推送（会毁掉"每天 5 分钟"的定位）
- 不做情感分析、热度排行（噪音）

---

## 2. 系统结构

```
data/
  raw/2026-10-23/*.json        # 原始响应，只追加，永不修改
  policy.db                    # SQLite：news / events / threads / docs / analyses / asks
archive/
  2026-10-23/
    brief.md                   # 日报（源头，可手改）
    evt/<event_id>.md          # 单事件解读
  notes/*.md                   # ask 沉淀的笔记
site/
  index.html                   # 时间线 / 筛选 / 搜索
  2026-10-23.html              # 当日简报
```

**顺序很重要**：Markdown 是源头，HTML 是派生物。反过来的话，手改一行要改两处，而且 diff 不可读。

### 每日时刻表

| 时间 | 动作 |
|---|---|
| 19:30 | 抓取 8 个源（全 HTTP，合计约 15 秒） |
| 19:40 | 归一化、去重、事件聚合、thread 归属 |
| 19:50 | 分流 → 解读（S/A 级才深度解读） |
| 20:00 | 生成 `brief.md` → 渲染 `site/` |
| 20:05 | 打开浏览器；若源异常，简报第 0 段就是红色告警 |

---

## 3. 采集层（已实测，这是本版最大的变化）

### 3.1 实测结果（2026-10-23）

| 源 | 入口 | 方式 | 状态 |
|---|---|---|---|
| 政府网 · 最新政策 | `gov.cn/zhengce/zuixin/ZUIXINZHENGCE.json` | **静态 JSON**（266 KB） | ✅ 首选。字段 `TITLE`/`URL`/`DOCRELPUBTIME` |
| 财政部 · 政策发布 | `mof.gov.cn/zhengwuxinxi/zhengcefabu/` | 静态 HTML，27 条 | ✅ |
| 央行 · 公开市场公告 | `pbc.gov.cn/…/125431/125469/index.html` | 静态 HTML，24 条 | ✅ 老 CMS，结构脏 |
| 发改委 · 法规发布 | `ndrc.gov.cn/xxgk/zcfb/fzggwl/` | 静态 HTML，50 条含年份 | ✅ 原入口 302 到此处 |
| 美联储 | `federalreserve.gov/feeds/press_all.xml` | RSS | ✅ 含 `category`/`pubDate` |
| 美财政部 | `home.treasury.gov/news/press-releases` | 静态 HTML | ✅ 但 6.2 s，最慢 |
| 证监会 | `csrc.gov.cn/…/zfxxgk_zdgk.shtml` | 静态，但列表未确认 | ⚠️ 抓到的多是导航链接 |
| 新华社 | `news.cn/politics/` | 静态，但内容偏旧 | ⚠️ 需换到通稿栏目 |

**结论：8 个源里 6 个纯 HTTP 可用，不需要浏览器。**

之前判断"一半要渲染"是错的，根因是两个误判：

1. `zhengcewenjianku/` 返回 124 字节，`ndrc.gov.cn/xxgk/zcfb/` 返回 54 字节——都不是防护，而是 **`window.location.href` 跳转**。跟着跳转就拿到了静态页（发改委），或找到了真正的数据文件（政府网）。
2. 政府网「最新政策」把列表放在一个**静态 JSON 文件**里（`ZUIXINZHENGCE.json`），页面本身只是渲染壳。

### 3.2 单一 driver + 一个教训

```python
class Source(Protocol):
    id: str                  # "gov_zuixin"
    name: str
    kind: Literal["json", "html", "rss"]
    url: str
    def items(self) -> list[Link]        # 喂入原始字节，产出条目
    def fetch_item(self, link) -> RawDoc # 详情页 → 原文
```

全部用 `httpx` + `lxml`，Playwright 降级为备选（仅当证监会/新华社最终确认不可抓时才引入）。

**探测顺序固定为三步，别再跳过：**

1. 看原始字节——是 HTML、JSON 还是 `location.href` 跳转
2. 若是跳转，跟过去再判断
3. 若是 SPA 壳，去它的 JS bundle 里搜 `/data`、`.json`、`api`

第 3 步这次直接命中了 `./ZUIXINZHENGCE.json`。**先读 20 行原始响应，再决定要不要装浏览器**——省下的不只是 200 MB 依赖。

### 3.2.1 政策文件库的搜索接口（备用）

`https://sousuo.www.gov.cn/search-gov/data?t=zhengcelibrary&q=<关键词>&p=1&n=10`

返回 JSON，`listVO` 里带**发文字号 `fwzh`**、**发文单位 `fwdw`**、`title`、`pubtimeStr`。实测 `q=降准` 命中 1823 条。

限制：`q` 为空时返回空列表——**这是搜索接口，不是列表接口**，不能用来拉"最新"。用途是两个：补文号与发文单位；按主题回溯历史文件。

采信原则：`ZUIXINZHENGCE.json` 负责"今天有什么"，搜索接口负责"这条线的历史文件"，两者不互相替代。

### 3.3 增量与幂等

- 增量靠 **URL 集合差**：URL 是天然的稳定主键，比日期可靠（同一日期可能多次发布）
- 去重靠 **`sha256(正文)`**：内容相同的转载只留一条
- 永不覆盖：同一 URL 内容变更是合规的（政策文件有修订），存为新版本，`news_items` 保留 `version`

### 3.4 静默检测

| 规则 | 动作 |
|---|---|
| 某源当日 0 条（且是工作日） | 简报顶部黄色告警 |
| 连续 2 个工作日 0 条 | 红色告警 + 该源标为 `broken` |
| 抓取异常（超时/非 200） | 记 `source_health`，不影响其他源 |

节假日误报靠"工作日"判断 + 人工白名单（春节、国庆）。自用场景，误报不可怕，漏报才可怕。

---

## 4. 数据模型

```sql
-- 原始层：只追加
create table raw_documents (
  id           integer primary key,
  source_id    text not null,
  url          text not null,
  fetched_at   text not null,
  http_status  integer,
  content_hash text not null,
  payload      text not null,              -- 原始 HTML / XML / JSON
  unique (source_id, content_hash)
);

create table news_items (
  id           integer primary key,
  raw_id       integer references raw_documents(id),
  source_id    text not null,
  url          text not null,
  published_at text,
  title        text not null,
  body         text,
  doc_no       text,                       -- 文号，如"国发〔2024〕1号"
  issuer       text,                       -- 发文机关
  fingerprint  text,                       -- simhash
  version      integer default 1,
  created_at   text not null
);
create unique index on news_items (url, version);

create table events (
  id              integer primary key,
  canonical_title text,
  first_seen_at   text,
  last_seen_at    text,
  source_count    integer default 1,
  severity        text,                    -- S / A / B
  status          text default 'active'
);

create table event_items (
  event_id integer references events(id),
  news_id  integer references news_items(id),
  primary key (event_id, news_id)
);

-- 主题线：政策脉络的骨架
create table threads (
  id           integer primary key,
  slug         text unique,                -- "housing"
  name         text,                       -- "房地产"
  thesis       text,                       -- 当前判断，会被事件修订
  status       text default 'active',      -- active / dormant / closed
  updated_at   text
);

create table thread_events (
  thread_id integer references threads(id),
  event_id  integer references events(id),
  stance    text,                          -- supports / weakens / neutral
  note      text,
  primary key (thread_id, event_id)
);

-- 权威语料
create table policy_docs (
  id           integer primary key,
  issuer       text, doc_no text, title text,
  doc_type     text,                       -- 法律/行政法规/部门规章/规范性文件/会议通稿
  published_at text, effective_at text,
  status       text,                       -- 现行有效 / 已废止
  url          text, full_text text
);

create table policy_chunks (
  id        integer primary key,
  doc_id    integer references policy_docs(id),
  ord       integer, text text, meta text
);

-- 解读：多版本共存
create table analyses (
  id             integer primary key,
  event_id       integer references events(id),
  version        integer not null,
  model          text not null,
  prompt_version text not null,
  output         text not null,            -- JSON 字符串
  confidence     text,
  input_tokens   integer, output_tokens integer,
  cost_cny       real,
  created_at     text not null
);

-- 问答与笔记
create table asks (
  id           integer primary key,
  question     text, question_hash text,
  answer       text, citations text,
  thread_ids   text, created_at text, saved_as text
);
```

向量检索先用 **SQLite + 余弦暴力计算**（几千条事件、几万条 chunk，毫秒级），不要一上来上向量库。规模到十万级再换。

---

## 5. 事件与主题线

### 5.1 两级结构

```
thread（主题线，长期）
  └── event（事件，一次政策动作）
        └── news_items（多源报道）
```

- **event** 是"发生了什么"，一次降准、一份文件、一场会议
- **thread** 是"这条线怎么演变的"，跨月跨年

没有 thread，三个月后你得到的是一堆孤立事件，"政策脉络"就做不出来——而那恰好是归档最值钱的部分。

### 5.2 初始 10 条 thread

| slug | 名称 | 关注什么 |
|---|---|---|
| `monetary` | 货币政策与利率 | 降准降息、MLF/OMO、LPR、存款利率 |
| `fiscal` | 财政与化债 | 专项债、特别国债、隐债置换、赤字率 |
| `housing` | 房地产 | 限购、房贷利率、收储、保交楼 |
| `capital_market` | 资本市场制度 | IPO、减持、分红、退市、中长期资金 |
| `industry` | 产业政策与补贴 | 新质生产力、AI、半导体、新能源 |
| `platform` | 平台经济与数据监管 | 反垄断、数据出境、算法备案 |
| `fx` | 汇率与跨境资金 | 中间价、跨境理财、外资准入 |
| `energy` | 能源与双碳 | 电价、碳市场、消纳、绿证 |
| `demographics` | 人口就业与社保 | 生育、养老金、延迟退休 |
| `consumption` | 消费与内需 | 以旧换新、消费券、服务业 |

**人工定，AI 只能提议新增、你确认。** 纯自动生成会漂：三个月后你会得到 40 条边界模糊的线，等于没有。

### 5.3 thread 的运作

新事件进来自动回答三个问题：

1. 属于哪条线？（可归多条，可新建）
2. 对这条线的 `thesis` 是 supports / weakens / neutral？
3. `thesis` 要不要改写？

`dormant` 状态的线（如某主题 60 天无事件）不进日报，避免凑字数。

---

## 6. 解读引擎

### 6.1 三层价值

| 层级 | 回答 | 难度 | 本系统 |
|---|---|---|---|
| L1 摘要 | 说了什么 | 低 | 只用于 B 级 |
| L2 机制 | 通过什么路径、影响谁、多久 | 中 | A 级 |
| L3 预期差 | 与已定价的相比新在哪 | 高 | S 级 |

L3 需要两个前提：历史同类政策库 + 当时市场反应。所以行情数据（akshare）不是可选项。

### 6.2 输出 schema

```json
{
  "event_id": "evt_20261023_001",
  "headline": "央行下调存款准备金率 0.5 个百分点",
  "what_happened": "事实摘要，只能来自原文",
  "policy_type": "货币政策/数量型工具",
  "issuer": "中国人民银行",
  "doc_no": "银发〔2026〕xx号",

  "threads": [
    { "thread": "monetary", "stance": "supports",
      "note": "与 9 月降准同向，确认宽松周期未结束" }
  ],

  "facts":     [{ "text": "...", "citations": [{"doc_id": 12, "span": [120, 186]}] }],
  "inference": [{ "text": "...", "citations": [...], "confidence": 0.7 }],

  "market_priced": {
    "consensus": "此前市场预期 10 月降准概率约 40%",
    "surprise": "偏鸽",
    "evidence": ["..."]
  },

  "mechanism": [
    { "step": 1, "from": "降准 0.5pct",     "to": "释放长期资金约 1 万亿元" },
    { "step": 2, "from": "银行负债成本下降", "to": "信贷投放能力提升" },
    { "step": 3, "from": "实体融资成本下行", "to": "社融企稳，时滞 1-2 季度" }
  ],

  "affected": [
    { "target": "利率债", "direction": "positive", "horizon": "1-2周",
      "confidence": 0.75, "basis": "历史 12 次降准后 10Y 收益率 5 日内平均下行…" },
    { "target": "银行净息差", "direction": "neutral", "horizon": "1-2季度",
      "confidence": 0.4, "basis": "本次同步下调存款利率，成本端对冲" }
  ],

  "precedent": [
    { "date": "2023-08-15", "event": "MLF 降息 15bp",
      "reaction": "10Y 国债 3 日内下行 5bp，银行股跑输" }
  ],

  "different_from_last_time": "上次降准在汇率 7.30 上方，本次汇率压力缓解，宽松空间更大",

  "uncertainties": ["财政是否配合加码未知"],
  "watch_next":   ["本月 MLF 续作利率", "国常会是否部署增量财政工具"],

  "confidence": "medium",
  "model": "…", "prompt_version": "policy-v1"
}
```

刻意的设计：

- `facts` 与 `inference` **分成两个数组**。事实必须全部有引用；推断允许无引用但要标置信度。前端用不同颜色，你一眼知道哪句能信。
- `mechanism` 是**链条不是段落**。逼模型把因果拆成可检查的步骤，编造会在某一环露馅。
- `different_from_last_time` 是必填项。降准不稀奇，"这次和上次哪里不一样"才是信息。
- `watch_next` 让解读**可被验证**，是质量提升的唯一闭环。

### 6.3 传导模板（货币政策）

```
工具层：降准 / 降息 / MLF·OMO / 结构性工具 / 窗口指导
   ↓
数量与价格：释放多少流动性、资金利率变动多少 bp
   ↓
金融中介：银行负债成本、净息差、信贷意愿
   ↓
实体：融资成本、社融、地产销售、制造业投资
   ↓
资产：利率债、信用债、汇率、银行股 / 地产股 / 成长股
   ↓
时滞与不对称：多久见效、谁敏感、谁钝化
```

每个模板的灵魂是一句追问：**「这次和上一次同类操作，哪里不一样？」**

### 6.4 Prompt 骨架

**分流（小模型）**

```
判断这条政策信息是否"可执行"：官方机构发布的规则、工具、口径、表态的变化。
不算：传闻、观点、旧闻重发、纯程序性通知。

输出 JSON：{"is_policy": bool, "policy_type": "...", "importance": 1-5,
            "threads": ["..."], "reason": "一句话"}
不要推测影响。
```

**解读（强模型）**

```
角色：宏观政策研究员。
输入：A) 事件与多源报道  B) 检索到的政策原文片段  C) 同类历史政策及市场反应

规则：
1. facts 只能来自 A/B，每条必须带 citations（doc_id + 字符区间）。
2. inference 必须标置信度；无证据的环节写进 uncertainties，不要写成结论。
3. 必须回答"这次和上次同类操作有什么不同"。
4. 区分"政策已明确"与"市场推测"：前者进 facts，后者进 market_priced。
5. 不给买卖建议、不预测点位、不做收益承诺。
6. 证据不足时 confidence=low，并说明缺什么。

输出：<schema>
```

### 6.5 拒答（必须有）

| 条件 | 动作 |
|---|---|
| 引用原文与事件的文号/时间对不上 | 拒答，进人工队列 |
| 只有单一非官方来源 | 输出「待确认」，不做机制分析 |
| 引用校验失败率 > 30% | 整条丢弃 |
| 输出不符 schema | 重试一次，仍失败降级为纯摘要 |
| 当日无任何有效政策 | 出短刊，不硬凑 |

**一个会拒答的系统，才敢让人依赖。**

---

## 7. 日报生成

### 7.1 六段结构

```
0. 源健康告警（仅异常时出现）
1. 一句话判断          今天最重要的一件事 + 方向
2. S 级事件（0-3 条）   事实 / 机制 / 影响 / 证据 / 置信度
3. 主题线更新（3-5 条） 进展 + thesis 修订
4. 昨日清单兑现        昨天说盯什么，今天怎么样了     ← 信任来源
5. 政策 vs 价格        市场是否同意你的解读           ← 防自嗨
6. 明日盯什么（3 条）
```

第 4、5 段是别人不会做的，也是能不能活过一个月的地方：

- **第 4 段**把解读变成可证伪的预测，每天强制对账
- **第 5 段**是校准器：解读说利好债市，但 10Y 没动，这个矛盾本身就是信息

### 7.2 分级

| 级别 | 判据 | 处理 |
|---|---|---|
| **S** | 全国性、跨行业、改变规则或价格中枢 | 单独成节，完整解读 + 引用 |
| **A** | 行业级、有明确工具和对象 | 进主题线更新，短解读 |
| **B** | 程序性、例行、单一主体 | 只进列表，一句话 |

**硬约束：S 级每天不超过 3 条。** 超过就说明分级失效了，宁可提级 A。

### 7.3 短刊

当日无 S 级且 thread 无实质变化 → 出短刊：一句话判断 + 3 条观察 + 昨日兑现。**不断更**，断更三天你就再也不会打开了。

### 7.4 日报模板片段

```markdown
# 2026-10-23 政策纪要

> 央行降准 0.5 个百分点，且同步下调存款利率——数量与价格双宽，
> 这是 2024 年以来第一次"组合拳"，信号强于单纯的降准。 `[S]`

## 一、央行降准 + 降存款利率

**发生了什么.** 中国人民银行决定下调金融机构存款准备金率 0.5 个百分点…
（来源：[央行公告](http://…)，2026-10-23）

**怎么传导.**
1. 降准 0.5pct → 释放长期资金约 1 万亿元
2. 银行负债成本下降 → 信贷投放能力提升
3. 实体融资成本下行 → 社融企稳，时滞 1-2 季度

**影响谁.**
| 对象 | 方向 | 期限 | 置信度 | 依据 |
|---|---|---|---|---|
| 利率债 | 利好 | 1-2 周 | 0.75 | 历史 12 次降准后… |
| 银行净息差 | 中性 | 1-2 季度 | 0.40 | 存款利率同步下调对冲 |

**这次和上次不同.** 上次降准在汇率 7.30 上方，本次汇率压力缓解，宽松空间更大。

**存疑.** 财政是否配合加码未知。

<details><summary>证据与引用</summary>
- 央行公告第 2 段：……（doc_id 12, span 120-186）
</details>

## 二、主题线更新
- **货币政策**（`monetary`）：thesis 由「观望」改为「宽松周期未结束」。支持。
- **房地产**（`housing`）：无新事件，dormant 第 12 天。

## 三、昨日清单兑现
| 昨日说盯 | 今日情况 | 结论 |
|---|---|---|
| MLF 续作利率 | 未到续作日 | 待观察 |
| 国常会财政工具 | 无 | 未兑现 |

## 四、政策 vs 价格
降准落地，10Y 国债收益率下行 2bp（弱于历史均值 5bp），
银行股微涨 0.3%。市场反应偏谨慎，可能已提前定价。

## 五、明日盯什么
1. 本周 MLF 续作是否跟随调降
2. 财政部是否就增量工具表态
3. 人民币中间价是否顺势走强
```

---

## 8. 归档与问答

### 8.1 CLI 契约

```
ask "城投那条线现在什么状态"                 # 全库检索
ask "房地产政策演进" --since 2026-07          # 限定时间
ask "..." --thread housing                   # 限定主题线
ask "..." --save                             # 答案存为笔记
```

流程：问题规范化 → 混合检索（thread 摘要 + event 摘要 + 政策原文 chunk）→ 组上下文 → LLM 回答 → **强制引用** → 打印。

### 8.2 三条硬规则

1. **答案必须带引用**，且引用能定位到 `archive/` 里的具体文件与段落，不能只给 URL。
2. **相同问题缓存**：`sha256(规范化问题)` 命中直接返回。政策档案是只增的，答案不该每次都不一样。
3. **`--save` 存成笔记**，进 `archive/notes/`，下次检索能被召回。这是"归档"变"资产"的关键一步——问答产生的理解本身应该被沉淀。

### 8.3 检索维度

时间、主题线、发文机关、政策工具类型、受影响资产、事件级别。网页端按前两个做筛选，CLI 支持全部。

---

## 9. 站点生成

```
build_site.py
  ├─ 读 SQLite
  ├─ 内联数据 → site/data.js   (window.DATA = {...})
  └─ 渲染 → site/index.html, site/2026-10-23.html
```

关键点：**`file://` 下不能 fetch**，所以数据必须内联成 `<script src="data.js">`，不能是 JSON 请求。这是实现时最容易踩的坑。

页面：首页（时间线 + 主题筛选 + 关键词过滤，纯前端）、日刊页、事件页、主题线页。全部静态，不需要端口、进程、开机自启。

---

## 10. 评测

**黄金集 30 条起**：覆盖「该报的 / 不该报的 / 边界模糊的」三类各 10 条。

| 指标 | 定义 | 目标 |
|---|---|---|
| 分流召回 | 真政策中被解读的比例 | > 95% |
| 分流精确 | 解读中真正有效的比例 | > 60% |
| 引用有效率 | 引用确实支持该判断 | > 95% |
| 幻觉率 | 抽检发现的无据判断 | < 3% |
| 单条成本 | 平均 | < ¥0.2 |
| 漏报 | 重要政策未出解读 | 0（每周人工复盘） |

分流召回优先于精确——漏一条重要政策的代价，远大于多看十条噪音。

---

## 11. 风险

| 风险 | 概率 | 应对 |
|---|---|---|
| 政府网渲染失败 / 改版 | 中 | 浏览器 driver + 源健康告警；接受偶发漏抓 |
| 央行页面结构脏，解析脆弱 | 高 | 只取标题/链接/日期三个字段，正文用正则兜底 |
| Playwright 在 Windows 不稳定 | — | 已不需要：全部源可 HTTP 直抓 |
| 日报越写越长，最后不看 | 中 | 硬约束：S 级 ≤ 3 条，正文 ≤ 1500 字 |
| 模型幻觉 | 高 | 引用校验 + 拒答 + 每周抽检 5 条 |
| 只做到 L1（摘要） | 中 | `different_from_last_time` 设为 schema 必填 |

---

## 12. 里程碑

| 阶段 | 内容 | 验收 |
|---|---|---|
| **M0** 3–5 天 | ~~源探测~~（**已完成**）+ 4 个源跑通 + 原始存档 + 纯列表日报 | 连续 3 天不断流，断流能告警 |
| **M1** 1–2 周 | 事件聚合 + thread + 政策库 + 解读 + 六段日报 | 任取 10 条，引用可验证；至少 1 条正确拒答 |
| **M2** 1–2 周 | 静态站点 + `ask` 问答 | 能追问一条线并拿到带引用的时间线 |
| **M3** 持续 | 评测集、抽检、成本与质量看板 | 幻觉率 < 3% |

M0 的源探测已完成（见 `probe/`），结论：全部核心源可纯 HTTP 抓取。下一步直接写采集器。

---

## 附录：验证记录

| 项 | 状态 | 结论 / 影响 |
|---|---|---|
| 政府网是否有稳定接口 | ✅ 已验证 | `ZUIXINZHENGCE.json` 静态 JSON，纯 HTTP 可取 |
| 发改委返回空的真实原因 | ✅ 已查清 | 是 `location.href` 跳转到 `/fzggwl/`，非防护 |
| 政府网政策文件库 | ✅ 已查清 | Vue SPA + 搜索接口 `/search-gov/data`，仅支持按关键词 |
| 央行各栏目列表页 | ⚠️ 部分 | 已验证公开市场公告栏目；其余栏目 URL 待补 |
| 证监会政策列表页 | ❌ 待确认 | 当前抓到的多为导航，需定位真正的政策栏目 |
| 新华社会议通稿栏目 | ❌ 待确认 | `news.cn/politics/` 内容偏旧，需换到通稿专页 |
| 交易所（沪深北）规则页 | ❌ 未测 | 影响 `capital_market` 线完整度 |
| akshare 取政策相关资产价格 | ❌ 未测 | 影响 L3「预期差」能力 |

M0 收尾时把后三项补上；前三项已足够开始写采集器。

---

*版本：v0.1 讨论稿（同日）→ v1.0 定稿。*
