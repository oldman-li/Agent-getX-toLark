# 系统架构

本文档说明 Practical AI News to Feishu 的项目结构、运行边界和外部集成流程。

[English](ARCHITECTURE.md)

## 设计目标

- 保持现有命令行契约稳定，避免破坏手动运行和 `launchd` 调度。
- 将代码从根目录散脚本逐步迁移到 Python 包结构。
- 密钥、日志、浏览器状态和 SQLite 运行态数据不进入 Git。
- 外部服务尽量可选，并在失败时局部降级。
- 保持飞书通知格式稳定，方便读者长期阅读和归档。

## 高层流程

```text
                 ┌────────────────────┐
                 │ launchd / terminal │
                 └─────────┬──────────┘
                           │
                           v
                 ┌────────────────────┐
                 │ ai_x_news_workflow │
                 │ 兼容入口            │
                 └─────────┬──────────┘
                           │
                           v
                 ┌────────────────────┐
                 │ ai_news_workflow   │
                 │ .cli main()        │
                 └─────┬──────┬───────┘
                       │      │
        ┌──────────────┘      └──────────────┐
        v                                    v
┌───────────────┐                    ┌───────────────┐
│ source layer  │                    │ state layer   │
│ RSS / X / Web │                    │ SQLite dedupe │
└───────┬───────┘                    └───────┬───────┘
        │                                    │
        v                                    v
┌─────────────────────────────────────────────────────┐
│ NewsItem records                                    │
│ title, summary, url, source, body, doc_url, status  │
└────────────────────────┬────────────────────────────┘
                         │
                         v
        ┌──────────────────────────────────┐
        │ enrichment and publishing layer  │
        │ MiniMax, lark-cli, Feishu bot    │
        └──────────────────────────────────┘
```

## 源码布局

```text
ai_x_news_workflow.py
```

根目录兼容入口。它导入 `ai_news_workflow.cli.main` 并返回其退出码。保留这个文件是为了让历史命令和现有 `launchd` 调度不需要立刻改动。

```text
ai_news_workflow/cli.py
```

主编排模块。当前包含 CLI 参数解析、环境变量加载、数据源采集、WebBridge 浏览器抽取、SQLite 去重、飞书消息格式化和发布逻辑。后续更深层重构应继续从这里拆分独立模块。

```text
ai_news_workflow/minimax_processor.py
```

MiniMax 适配器。负责摘要生成、飞书文档正文排版、长文分块、重试和保守降级。

```text
minimax_processor.py
```

旧导入兼容入口。仍然支持从仓库根目录导入 `minimax_processor` 的旧代码。

```text
config.rss.example.env
```

环境变量模板，也承担配置文档的作用。每个可操作开关都应该能在这里被发现。

```text
com.local.ai-x-news.plist
```

macOS `launchd` 调度模板。生产运行建议指向隐藏运行目录，而不是直接指向 Desktop。

## 运行边界

仓库是源码目录。建议的 macOS 定时运行目录是：

```text
/Users/your-name/.ai-news-workflow/
```

这层隔离很重要，因为 macOS 隐私权限可能阻止 `launchd` 读取 Desktop 路径。运行目录通常包含：

- `ai_x_news_workflow.py`
- `ai_news_workflow/`
- `.env`
- SQLite 状态数据库
- stdout/stderr 日志文件

以下运行态文件会被 Git 忽略：

- `.env`
- `runtime/`
- `*.log`
- `*.sqlite3`
- `__pycache__/`
- `.DS_Store`

为了方便跨平台本地运行，默认 SQLite 路径是 `runtime/ai_news_state.sqlite3`。macOS `launchd` 生产部署仍然可以通过 `STATE_DB` 改成隐藏 home 目录路径，例如 `/Users/your-name/.ai-news-workflow/ai_news_state.sqlite3`。

## 数据模型

核心内存记录是 `NewsItem`：

```text
item_id
source
title
summary
published_at
url
score
reasons
kind
article_body
doc_url
fetch_status
original_url
author_follow_status
doc_body
```

稳定去重身份存储在 SQLite：

```sql
CREATE TABLE IF NOT EXISTS seen_items (
  item_id TEXT PRIMARY KEY,
  first_seen_at TEXT NOT NULL,
  score INTEGER NOT NULL,
  source TEXT NOT NULL
);
```

## 外部集成

### RSS

RSS 使用 Python 标准库抓取，并通过 `xml.etree.ElementTree` 解析。单个 feed 失败会被收集到错误列表，不会阻塞其他来源。

### X API

X API 来源默认关闭。`HTTP 402 CreditsDepleted` 应被理解为账号额度或计费问题，而不是 token 格式错误。

### Kimi WebBridge

WebBridge 来源通过本地命令端点控制用户的真实浏览器。它打开 X 首页，抽取可见候选，过滤短内容，进入 status 或 article 页面，展开隐藏文本，并尽量读取完整正文。参考：[Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge)。

重要运行规则：避免反复刷新。当前配置默认 `WEBBRIDGE_X_REFRESH_ATTEMPTS=0`，主要依靠滚动发现内容。

### MiniMax

MiniMax 是可选能力。摘要生成和文档正文排版是两个独立调用；其中一个失败时，只降级对应字段，不丢弃整条文章。

MiniMax-M3 请求会显式设置 `thinking` 为 `{"type": "disabled"}`，并使用 `max_completion_tokens`。工作流不再设置 `reasoning_split`，因为摘要和排版不需要思考过程。参考：[MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan)。

### 飞书 Base 和 Docs

结构化写入通过 `lark-cli` 完成。这样可以减少 Python 依赖，并把飞书认证集中交给 CLI 工具。写入记录前，工作流会先校验 Base 必需字段。参考：[飞书 lark-cli 使用说明](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed)。

### 飞书机器人

非 dry-run 发送时必须配置机器人 webhook。开启签名的机器人可通过 `FEISHU_SECRET` 支持。

## 错误和降级策略

- 非 dry-run 且缺少 `FEISHU_WEBHOOK_URL` 时快速失败。
- RSS 来源失败会汇总到简报提示中，不阻塞其他来源。
- WebBridge 正文抽取失败时，如果要求完整正文，则移除该条候选。
- MiniMax 失败会降级到本地摘要或原始正文。
- Feishu Base 字段不匹配时，明确列出缺失字段。
- 去重标记发生在输出处理之后；使用 `--include-seen` 时跳过去重标记。

运行 Bug 修复和验证证据记录在 `docs/BUGFIX_LOG.md` / `docs/BUGFIX_LOG_CN.md`。当问题影响抽取、外部 API、投递或调度行为时，应追加记录，写清复现输入、根因、修复和验证结果。

## 重构路线

当前分支建立了包边界，并保持旧入口兼容。下一批低风险拆分方向：

- `config.py`：dotenv 加载、环境变量解析、默认值。
- `models.py`：`NewsItem` 和类型化 payload。
- `text_utils.py`：HTML 清理、截断、日期解析、稳定 ID。
- `state.py`：SQLite schema 和去重操作。
- `sources/rss.py`：RSS 解析和抓取错误。
- `sources/x_api.py`：X API recent search 映射。
- `sources/webbridge.py`：WebBridge 命令、浏览器抽取和 JavaScript 片段。
- `publishers/feishu.py`：飞书机器人格式化和签名。
- `publishers/lark_base.py`：通过 `lark-cli` 创建 Base/Docs。

每次拆分都应先保持根目录脚本和包入口可运行，再继续迁移下一个模块。
