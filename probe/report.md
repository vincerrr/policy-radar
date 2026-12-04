# 源探测报告

生成时间：2026-10-23 13:52:27

## 源

| 源 | HTTP | 条目数 | 字节 | 判定 | 样例 |
|---|---|---|---|---|---|
| 财政部·政策发布 | 200 | 27 | 20830 | `static_ok` | 《城乡义务教育补助经费管理办法》修订印发 |
| 央行·公开市场业务公告 | 200 | 24 | 40343 | `static_ok` | English Version |
| 政府网·最新政策 | 200 | 4 | 21484 | `weak` | 京ICP备05070218号 |
| 政府网·政策文件库 | 200 | 0 | 124 | `needs_render` |  |
| 发改委·政策发布 | 200 | 0 | 54 | `needs_render` |  |
| 证监会·政务公开 | 200 | 33 | 152414 | `static_ok` | http://neris.csrc.gov.cn/portal |
| 新华社·时政 | 200 | 92 | 40150 | `static_ok` | 今日主角 | “敬二舅”刷屏：平凡之光，大有力量 |
| 美联储·新闻稿 | 200 | 20 | 14813 | `static_ok` | Federal Reserve Board announces terminat |
| 美财政部·新闻稿 | 200 | 300 | 71250 | `static_ok` | U.S. Department of the Treasury |

## 细节

### 财政部·政策发布 (`mof_policy`)
- URL: http://www.mof.gov.cn/zhengwuxinxi/zhengcefabu/
- 判定: `static_ok` / HTTP 200 / 154ms
- 页面标题: 政策发布
- 可能的接口: https://search.mof.gov.cn/was5/web/search; http://search.mof.gov.cn/was5/web/search
- 样例: 《城乡义务教育补助经费管理办法》修订印发 → http://jkw.mof.gov.cn/zhengcefabu/202610/t20261014_4002838.htm
- 样例: 财政部 中国人民银行 金融监管总局关于实施居民购房贷款贴息政策的通知 → http://jrs.mof.gov.cn/zhengcefabu/phjr/202609/t20260929_3998312.htm
- 样例: 《紧急采购管理暂行办法》印发 → http://gks.mof.gov.cn/guizhangzhidu/202609/t20260911_3997286.htm

### 央行·公开市场业务公告 (`pbc_omo`)
- URL: https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125469/index.html
- 判定: `static_ok` / HTTP 200 / 74ms
- 页面标题: 公开市场业务公告
- 可能的接口: https://wzdig.pbc.gov.cn/search/pcRender; https://wzdig.pbc.gov.cn/search/pcRender?pageId=ba91211b4019456db06f6678d71f5047
- 样例: English Version → https://www.pbc.gov.cn/en/3688006/index.html
- 样例: 公开市场业务公告 → /zhengcehuobisi/125207/125213/125431/125469/index.html
- 样例: 中国人民银行公开市场业务公告［2026］第11号 → /zhengcehuobisi/125207/125213/125431/125469/2026102009480530002/index.html

### 政府网·最新政策 (`gov_zuixin`)
- URL: https://www.gov.cn/zhengce/zuixin/
- 判定: `weak` / HTTP 200 / 144ms
- 页面标题: 最新政策_政策_中国政府网
- 可能的接口: https://app.www.gov.cn/govdata/html/download.html?from=singlemessage
- 样例: 京ICP备05070218号 → https://beian.miit.gov.cn/#/Integrated/index
- 样例: 京公网安备11010202000001号 → http://www.beian.gov.cn/portal/registerSystemInfo?recordcode=11010202000001
- 样例: 国务院客户端小程序 → https://www.gov.cn/guowuyuan/gwykhdxcx/xiaochengxu.html

### 政府网·政策文件库 (`gov_wjk`)
- URL: https://www.gov.cn/zhengce/zhengcewenjianku/
- 判定: `needs_render` / HTTP 200 / 98ms

### 发改委·政策发布 (`ndrc`)
- URL: https://www.ndrc.gov.cn/xxgk/zcfb/
- 判定: `needs_render` / HTTP 200 / 181ms

### 证监会·政务公开 (`csrc`)
- URL: http://www.csrc.gov.cn/csrc/c101953/zfxxgk_zdgk.shtml
- 判定: `static_ok` / HTTP 200 / 207ms
- 页面标题: 政府信息公开
- 样例: http://neris.csrc.gov.cn/portal → http://neris.csrc.gov.cn/portal
- 样例: 中国证监会政府信息公开申请表.doc → /csrc/c100033/c1320793/1320793/files/7b8dbea5b61a4af9b8d5202ea39c735f.doc
- 样例: 中国证监会2025年政府信息公开工作年度报告 → /csrc/c105752/c7623121/content.shtml

### 新华社·时政 (`xinhua`)
- URL: http://www.news.cn/politics/
- 判定: `static_ok` / HTTP 200 / 767ms
- 页面标题: 时政_新华网
- 样例: 今日主角 | “敬二舅”刷屏：平凡之光，大有力量 → http://www.news.cn/comments/20220728/b8859a78ad1743aeba8fdeadff3651bb/c.html
- 样例: 如何理解文化自信的这一根本性意义？ → http://www.xinhuanet.com/comments/20220604/1f747dd82f284b56849e5d5302d84f22/c.html
- 样例: 新时代中国发展进步的成功之道 → http://www.news.cn/comments/20220507/633c2f34e0744bddac65f88387f168f8/c.html

### 美联储·新闻稿 (`fed_rss`)
- URL: https://www.federalreserve.gov/feeds/press_all.xml
- 判定: `static_ok` / HTTP 200 / 1413ms
- 样例: Federal Reserve Board announces termination of enforcement a →  | Enforcement Actions
- 样例: Minutes of the Board's discount rate meetings on August 17,  →  | Monetary Policy
- 样例: Federal Reserve Board releases results of the 2025 Survey of →  | Other Announcements

### 美财政部·新闻稿 (`treasury`)
- URL: https://home.treasury.gov/news/press-releases
- 判定: `static_ok` / HTTP 200 / 6260ms
- 页面标题: Press Releases | U.S. Department of the Treasury
- 可能的接口: https://fonts.googleapis.com/css2?family=Merriweather:ital,wght@0,300;0,400;0,700;1,300&family=Source+Sans+Pro:wght@300;400;600;700&display=swap; https://fonts.googleapis.com/css?family=Merriweather:400,700,300; https://fonts.googleapis.com/css?family=Source+Sans+Pro:300,400,600,700
- 样例: U.S. Department of the Treasury → /
- 样例: Advanced Search → https://search.usa.gov/search/advanced?affiliate=treas
- 样例: GENERAL INFORMATION → /about/general-information/

## 接口候选

### gov_sousuo_1
- URL: https://sousuo.www.gov.cn/sousuo/search.shtml?code=17da70961a7&searchWord=%E9%99%8D%E5%87%86&dataTypeId=107
- HTTP 200 / 67763 bytes / JSON=False
- 开头: <!doctype html><html lang="zh"><head><meta http-equiv="Content-Type" content="text/html; charset=utf-8"/><meta charset="UTF-8"><title>中国政府网站内搜索</title><meta nam

### gov_sousuo_2
- URL: https://sousuo.www.gov.cn/search-gov/data?t=zhengcelibrary&q=%E9%99%8D%E5%87%86&p=1&n=10
- HTTP 200 / 52400 bytes / JSON=True
- 开头: {"code":200,"msg":"操作成功","data":null,"searchVO":{"searchId":null,"connected":[],"connectedStr":null,"highlights":null,"highlightsStr":"","ip":null,"q":null,"tot
