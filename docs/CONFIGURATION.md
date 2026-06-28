# Configuration Guide

This guide explains the `.env` settings used by the workflow. Start from `config.rss.example.env`, then enable only the integrations you need.

[中文](CONFIGURATION_CN.md)

## Recommended Profiles

### RSS-only, no paid model

Best for first-time users and Windows users.

```env
ENABLE_RSS=1
ENABLE_X=0
ENABLE_WEBBRIDGE_X=0
MINIMAX_ENABLE=0
LARK_BASE_TOKEN=
LARK_TABLE_ID=
```

### X browser collection, no MiniMax

Best when [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge) is available but you do not have a MiniMax token.

```env
ENABLE_RSS=0
ENABLE_X=0
ENABLE_WEBBRIDGE_X=1
WEBBRIDGE_URL=http://127.0.0.1:10086/command
MINIMAX_ENABLE=0
```

### Full Feishu knowledge-base mode

Best for production use.

```env
ENABLE_WEBBRIDGE_X=1
MINIMAX_ENABLE=1
MINIMAX_API_KEY=...
LARK_BASE_TOKEN=...
LARK_TABLE_ID=...
LARK_CREATE_DOCS=1
FEISHU_WEBHOOK_URL=...
```

## Core Delivery

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `FEISHU_WEBHOOK_URL` | Required outside dry-run | empty | Feishu custom bot webhook URL. |
| `FEISHU_SECRET` | Optional | empty | Feishu bot signing secret if your bot enables signing. |
| `OUTPUT_LIMIT` | Optional | `3` | Maximum digest items delivered in one run. |
| `STATE_DB` | Optional | `./runtime/ai_news_state.sqlite3` in template | SQLite dedupe database path. Relative paths are portable across macOS, Linux, and Windows. |

## RSS

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `ENABLE_RSS` | Optional | `1` in template | Enables RSS collection. |
| `RSS_FEEDS` | Optional | built-in AI feeds | Feed URLs as JSON, pipe-separated, comma-separated, or newline-separated text. |
| `MAX_RESULTS` | Optional | `8` | Max items per source. |
| `MIN_SCORE` | Deprecated | `0` | Kept for compatibility. Scoring no longer filters items. |

## X API

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `ENABLE_X` | Optional | `0` | Enables X API recent search. |
| `X_BEARER_TOKEN` | Required when `ENABLE_X=1` | empty | X API v2 bearer token. |
| `X_MAX_RESULTS` | Optional | `50` | Max X API results. |
| `X_QUERY` | Optional | built-in AI query | X recent-search query. |

If X returns `HTTP 402 CreditsDepleted`, the token may be valid but the account has no usable read credits.

## Kimi WebBridge X Collection

[Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge) provides the local browser bridge used by this workflow's X Home collector.

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `ENABLE_WEBBRIDGE_X` | Optional | `0` in template | Enables browser-based X Home collection. |
| `WEBBRIDGE_URL` | Optional | `http://127.0.0.1:10086/command` | Kimi WebBridge command endpoint. |
| `WEBBRIDGE_SESSION` | Optional | `x-home-digest` | Base browser session name. A timestamp suffix is added unless reuse is enabled. |
| `WEBBRIDGE_REUSE_SESSION` | Optional | empty | Set `1` only when you intentionally want a fixed browser session. |
| `WEBBRIDGE_X_URL` | Optional | `https://x.com/home` | Timeline URL to open. |
| `WEBBRIDGE_X_LIMIT` | Optional | `3` | Number of accepted X items. |
| `WEBBRIDGE_X_MIN_TEXT_CHARS` | Optional | `200` | Minimum body length for long posts/articles. |
| `WEBBRIDGE_X_MAX_SCROLLS` | Optional | `40` | Maximum scroll attempts. |
| `WEBBRIDGE_X_REFRESH_ATTEMPTS` | Optional | `0` | Refresh attempts after scrolling. Keep this low to avoid suspicious repeated refreshes. |
| `WEBBRIDGE_FETCH_ARTICLES` | Optional | `1` | Opens status/article pages to fetch full text. |
| `WEBBRIDGE_REQUIRE_ARTICLE_BODY` | Optional | `1` | Keeps only items whose full article body was extracted. |

## MiniMax

If you plan to enable MiniMax processing, review [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan) first. Keep `MINIMAX_ENABLE=0` when you do not have a token or paid plan.

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `MINIMAX_ENABLE` | Optional | `0` in template | Set `1` to use MiniMax. Keep `0` if you have no token or paid plan. |
| `MINIMAX_API_KEY` | Required when enabled | empty | MiniMax API key. |
| `MINIMAX_API_URL` | Optional | `https://api.minimaxi.com/v1/chat/completions` | OpenAI-compatible endpoint. |
| `MINIMAX_MODEL` | Optional | `MiniMax-M3` | Model name. |
| `MINIMAX_TIMEOUT` | Optional | `90` | Request timeout in seconds. |
| `MINIMAX_RETRIES` | Optional | `2` | Retry attempts. |
| `MINIMAX_RETRY_DELAY` | Optional | `2` | Delay between retries in seconds. |
| `MINIMAX_SUMMARY_MAX_INPUT_CHARS` | Optional | `12000` | Max input chars for summary generation. |
| `MINIMAX_SUMMARY_MAX_TOKENS` | Optional | `2048` | Completion budget for summary generation. |
| `MINIMAX_DOC_MAX_INPUT_CHARS` | Optional | `30000` | Max input chars for document formatting. |
| `MINIMAX_DOC_MAX_TOKENS` | Optional | `8192` | Completion budget for document formatting. |
| `MINIMAX_DOC_NO_SPLIT_CHARS` | Optional | `7000` | Do not chunk documents below this size. |
| `MINIMAX_DOC_TARGET_CHUNK_CHARS` | Optional | `6000` | Target chunk size for long documents. |
| `MINIMAX_DOC_MAX_CHUNKS` | Optional | `4` | Maximum document chunks. |
| `MINIMAX_LOG_ENABLE` | Optional | `1` | Enable MiniMax debug logging. |
| `MINIMAX_LOG_PATH` | Optional | `./runtime/minimax_debug.jsonl` | MiniMax JSONL debug log path. For production launchd runs, use `/Users/your-name/.ai-news-workflow/minimax_debug.jsonl`. |
| `MINIMAX_LOG_MAX_CHARS` | Optional | `20000` | Maximum characters kept per logged field. |

MiniMax-M3 requests explicitly disable thinking with `thinking: {"type": "disabled"}` and use `max_completion_tokens`. The workflow does not send `reasoning_split`.

When `MINIMAX_ENABLE=0` or `MINIMAX_API_KEY` is empty, the workflow falls back to local rule-based summaries and original article bodies.
Skips, requests, responses, and errors are written to `MINIMAX_LOG_PATH`, so you can inspect whether a Feishu document came from MiniMax formatting or the local fallback.

## Feishu Base and Docs

Feishu Base and Docs publishing is implemented through [`lark-cli`](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed).

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `LARK_CLI_PATH` | Required only for Base/Docs | `/opt/homebrew/bin/lark-cli` | Path to `lark-cli`. Windows users should set a Windows executable path. |
| `LARK_CLI_AS` | Optional | `user` | Identity passed to `lark-cli --as`. |
| `LARK_BASE_TOKEN` | Required for Base writes | empty | Feishu Base token. Leave empty for bot-only mode. |
| `LARK_TABLE_ID` | Required for Base writes | empty | Feishu Base table id. |
| `LARK_BASE_URL` | Optional | derived from token | Link shown in status text. |
| `LARK_CREATE_DOCS` | Optional | `1` | Creates one Feishu Doc per item when Base output is enabled. |
| `LARK_DOC_MAX_PARAGRAPHS` | Optional | `240` | Safety cap for generated document paragraphs. |
| `LARK_DOC_PARAGRAPH_MAX_CHARS` | Optional | `600` | Safety cap for paragraph length. |

Bot-only mode does not require `lark-cli`.

## References

- [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge)
- [Feishu lark-cli guide](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed)
- [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan)
