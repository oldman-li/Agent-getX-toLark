# 配置指南

本文档说明工作流使用的 `.env` 配置。建议从 `config.rss.example.env` 复制，然后只启用自己需要的集成。

[English](CONFIGURATION.md)

## 推荐配置档位

### RSS-only，无付费模型

适合第一次试跑和 Windows 用户。

```env
ENABLE_RSS=1
ENABLE_X=0
ENABLE_WEBBRIDGE_X=0
MINIMAX_ENABLE=0
LARK_BASE_TOKEN=
LARK_TABLE_ID=
```

### X 浏览器采集，无 MiniMax

适合已经可以使用 [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge)，但没有 MiniMax token 的用户。

```env
ENABLE_RSS=0
ENABLE_X=0
ENABLE_WEBBRIDGE_X=1
WEBBRIDGE_URL=http://127.0.0.1:10086/command
MINIMAX_ENABLE=0
```

### 完整飞书知识库模式

适合正式生产使用。

```env
ENABLE_WEBBRIDGE_X=1
MINIMAX_ENABLE=1
MINIMAX_API_KEY=...
LARK_BASE_TOKEN=...
LARK_TABLE_ID=...
LARK_CREATE_DOCS=1
FEISHU_WEBHOOK_URL=...
```

## 核心投递

| 变量 | 是否必需 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `FEISHU_WEBHOOK_URL` | 非 dry-run 必需 | 空 | 飞书自定义机器人 webhook URL。 |
| `FEISHU_SECRET` | 可选 | 空 | 如果机器人启用了签名，填写签名密钥。 |
| `OUTPUT_LIMIT` | 可选 | `3` | 单次最多投递条数。 |
| `STATE_DB` | 可选 | 模板中为 `./runtime/ai_news_state.sqlite3` | SQLite 去重数据库路径。相对路径更适合 macOS、Linux、Windows 跨平台运行。 |

## RSS

| 变量 | 是否必需 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `ENABLE_RSS` | 可选 | 模板中为 `1` | 是否启用 RSS 采集。 |
| `RSS_FEEDS` | 可选 | 代码内置 AI feed | Feed URL，可用 JSON、竖线、逗号或换行分隔。 |
| `MAX_RESULTS` | 可选 | `8` | 每个来源最多读取条数。 |
| `MIN_SCORE` | 已废弃 | `0` | 仅保留兼容。当前打分不再过滤内容。 |

## X API

| 变量 | 是否必需 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `ENABLE_X` | 可选 | `0` | 是否启用 X API recent search。 |
| `X_BEARER_TOKEN` | `ENABLE_X=1` 时必需 | 空 | X API v2 bearer token。 |
| `X_MAX_RESULTS` | 可选 | `50` | X API 最多读取条数。 |
| `X_QUERY` | 可选 | 内置 AI 查询语句 | X recent-search 查询语句。 |

如果 X 返回 `HTTP 402 CreditsDepleted`，通常说明 token 可能有效，但账号没有可用读取额度。

## Kimi WebBridge X 采集

[Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge) 是本工作流用于 X 首页采集的本地浏览器桥接能力。

| 变量 | 是否必需 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `ENABLE_WEBBRIDGE_X` | 可选 | 模板中为 `0` | 是否启用基于浏览器的 X 首页采集。 |
| `WEBBRIDGE_URL` | 可选 | `http://127.0.0.1:10086/command` | Kimi WebBridge 命令端点。 |
| `WEBBRIDGE_SESSION` | 可选 | `x-home-digest` | 浏览器 session 基础名。默认会追加时间戳后缀。 |
| `WEBBRIDGE_REUSE_SESSION` | 可选 | 空 | 只有确实想复用固定 session 时才设为 `1`。 |
| `WEBBRIDGE_X_URL` | 可选 | `https://x.com/home` | 要打开的时间线 URL。 |
| `WEBBRIDGE_X_LIMIT` | 可选 | `3` | 接受的 X 内容数量。 |
| `WEBBRIDGE_X_MIN_TEXT_CHARS` | 可选 | `200` | 长帖或文章的最小正文长度。 |
| `WEBBRIDGE_X_MAX_SCROLLS` | 可选 | `40` | 最大滚动次数。 |
| `WEBBRIDGE_X_REFRESH_ATTEMPTS` | 可选 | `0` | 滚动后刷新次数。建议保持较低，避免异常刷新行为。 |
| `WEBBRIDGE_FETCH_ARTICLES` | 可选 | `1` | 是否打开 status/article 页面抽全文。 |
| `WEBBRIDGE_REQUIRE_ARTICLE_BODY` | 可选 | `1` | 是否只保留成功抽到完整正文的条目。 |

## MiniMax

如果计划启用 MiniMax，请先查看 [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan)。没有 token 或付费计划时保持 `MINIMAX_ENABLE=0`。

| 变量 | 是否必需 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `MINIMAX_ENABLE` | 可选 | 模板中为 `0` | 设为 `1` 才使用 MiniMax。没有 token 或付费计划时保持 `0`。 |
| `MINIMAX_API_KEY` | 启用时必需 | 空 | MiniMax API key。 |
| `MINIMAX_API_URL` | 可选 | `https://api.minimaxi.com/v1/chat/completions` | OpenAI 兼容接口地址。 |
| `MINIMAX_MODEL` | 可选 | `MiniMax-M3` | 模型名称。 |
| `MINIMAX_TIMEOUT` | 可选 | `90` | 请求超时时间，单位秒。 |
| `MINIMAX_RETRIES` | 可选 | `2` | 重试次数。 |
| `MINIMAX_RETRY_DELAY` | 可选 | `2` | 重试间隔，单位秒。 |
| `MINIMAX_SUMMARY_MAX_INPUT_CHARS` | 可选 | `12000` | 摘要生成最大输入字符数。 |
| `MINIMAX_SUMMARY_MAX_TOKENS` | 可选 | `2048` | 摘要生成输出预算。 |
| `MINIMAX_DOC_MAX_INPUT_CHARS` | 可选 | `30000` | 文档排版最大输入字符数。 |
| `MINIMAX_DOC_MAX_TOKENS` | 可选 | `8192` | 文档排版输出预算。 |
| `MINIMAX_DOC_NO_SPLIT_CHARS` | 可选 | `7000` | 低于该长度不分块。 |
| `MINIMAX_DOC_TARGET_CHUNK_CHARS` | 可选 | `6000` | 长文分块目标长度。 |
| `MINIMAX_DOC_MAX_CHUNKS` | 可选 | `4` | 最大分块数量。 |
| `MINIMAX_LOG_ENABLE` | 可选 | `1` | 是否记录 MiniMax 调试日志。 |
| `MINIMAX_LOG_PATH` | 可选 | `./runtime/minimax_debug.jsonl` | MiniMax JSONL 调试日志路径。生产运行建议设为 `/Users/your-name/.ai-news-workflow/minimax_debug.jsonl`。 |
| `MINIMAX_LOG_MAX_CHARS` | 可选 | `20000` | 单个日志字段最多保留字符数，防止长文日志无限增大。 |

MiniMax-M3 请求会显式关闭 thinking：`thinking: {"type": "disabled"}`，并使用 `max_completion_tokens`。工作流不会发送 `reasoning_split`。

当 `MINIMAX_ENABLE=0` 或 `MINIMAX_API_KEY` 为空时，工作流会降级到本地规则摘要和原始正文。
降级、请求、响应和错误都会写入 `MINIMAX_LOG_PATH`，便于检查云文档正文到底来自 MiniMax 排版还是本地兜底。

## 飞书 Base 和 Docs

飞书 Base 和 Docs 发布通过 [`lark-cli`](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed) 实现。

| 变量 | 是否必需 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `LARK_CLI_PATH` | 仅 Base/Docs 必需 | `/opt/homebrew/bin/lark-cli` | `lark-cli` 路径。Windows 用户应设置为 Windows 可执行文件路径。 |
| `LARK_CLI_AS` | 可选 | `user` | 传给 `lark-cli --as` 的身份。 |
| `LARK_BASE_TOKEN` | 写入 Base 时必需 | 空 | 飞书 Base token。只发机器人通知时留空。 |
| `LARK_TABLE_ID` | 写入 Base 时必需 | 空 | 飞书 Base table id。 |
| `LARK_BASE_URL` | 可选 | 根据 token 推导 | 状态文本中展示的链接。 |
| `LARK_CREATE_DOCS` | 可选 | `1` | 启用 Base 输出时，是否为每条内容创建飞书文档。 |
| `LARK_DOC_MAX_PARAGRAPHS` | 可选 | `240` | 生成文档段落数量上限。 |
| `LARK_DOC_PARAGRAPH_MAX_CHARS` | 可选 | `600` | 单段字符上限。 |

只使用机器人通知时，不需要安装 `lark-cli`。

## 参考链接

- [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge)
- [飞书 lark-cli 使用说明](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed)
- [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan)
