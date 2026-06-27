# Practical AI News to Feishu

This workflow collects practical AI news from RSS feeds or the logged-in X home timeline via Kimi WebBridge, deduplicates already-sent items, writes full article records to Feishu Base, and sends a short Feishu bot notification.

## Files

- `ai_x_news_workflow.py`: RSS collector, Kimi WebBridge X collector, full-text fetcher, deduper, Feishu Base writer, optional Feishu doc creator, and Feishu sender.
- `minimax_processor.py`: MiniMax OpenAI-compatible API adapter for AI summaries and conservative Feishu-doc body formatting.
- `config.rss.example.env`: environment variable template.
- `com.local.ai-x-news.plist`: macOS `launchd` hourly schedule template.

## Setup

1. Copy `config.rss.example.env` to `.env`.
2. Fill in `FEISHU_WEBHOOK_URL`.
3. If your Feishu bot uses signing, fill in `FEISHU_SECRET`.
4. Test the Kimi WebBridge X workflow without sending:

```bash
python3 /Users/wenke/Desktop/Code/temp/ai_x_news_workflow.py --env-file /Users/wenke/Desktop/Code/temp/.env --webbridge-x --no-rss --dry-run --include-seen
```

5. Test a real Feishu push:

```bash
python3 /Users/wenke/Desktop/Code/temp/ai_x_news_workflow.py --env-file /Users/wenke/Desktop/Code/temp/.env --webbridge-x --no-rss
```

## Daytime Automation on macOS

The installed `launchd` job runs from:

- `/Users/wenke/.ai-news-workflow/ai_x_news_workflow.py`
- `/Users/wenke/.ai-news-workflow/.env`
- `/Users/wenke/.ai-news-workflow/ai_news_state.sqlite3`

The schedule runs every two hours from 08:00 through 22:00:

- 08:00
- 10:00
- 12:00
- 14:00
- 16:00
- 18:00
- 20:00
- 22:00

Install or refresh the `launchd` job:

```bash
mkdir -p ~/Library/LaunchAgents
cp /Users/wenke/Desktop/Code/temp/com.local.ai-x-news.plist ~/Library/LaunchAgents/com.local.ai-x-news.plist
launchctl load ~/Library/LaunchAgents/com.local.ai-x-news.plist
```

Stop the job:

```bash
launchctl unload ~/Library/LaunchAgents/com.local.ai-x-news.plist
```

Logs are written to:

- `/Users/wenke/.ai-news-workflow/ai_x_news.out.log`
- `/Users/wenke/.ai-news-workflow/ai_x_news.err.log`

## Selection Logic

The workflow no longer uses a practical-news score to select or rank items. For the browser-based X source, it keeps items in discovery order and only accepts records whose detail page or nested article/status page can be opened and extracted successfully.

Each Feishu notification item is formatted as:

- Header: `X资讯（时间）`
- `No.1`, `No.2`, etc.
- `1. 【标题】`, linked to the generated Feishu cloud document when available
- `2. 【AI摘要】:`, at least about 200 characters when enough article text is available
- `3. 【信息标签】：`, generated from the title, summary, and extracted article body

Adjust `OUTPUT_LIMIT`, `WEBBRIDGE_X_LIMIT`, `WEBBRIDGE_X_MAX_SCROLLS`, and `RSS_FEEDS` in `.env` to tune collection volume. `MIN_SCORE` is kept only for compatibility and no longer controls filtering.

## Optional X Source

X is disabled by default because it requires usable X API credits. To re-enable it later, set:

```bash
ENABLE_X=1
X_BEARER_TOKEN=...
```

## Kimi WebBridge X Source

The browser-based X source is enabled with:

```bash
ENABLE_WEBBRIDGE_X=1
ENABLE_RSS=0
WEBBRIDGE_URL=http://127.0.0.1:10086/command
WEBBRIDGE_SESSION=x-home-digest
WEBBRIDGE_X_URL=https://x.com/home
WEBBRIDGE_X_LIMIT=3
WEBBRIDGE_X_MIN_TEXT_CHARS=200
WEBBRIDGE_X_MAX_SCROLLS=40
WEBBRIDGE_X_REFRESH_ATTEMPTS=0
WEBBRIDGE_FETCH_ARTICLES=1
WEBBRIDGE_REQUIRE_ARTICLE_BODY=1
OUTPUT_LIMIT=3
```

It uses your real browser session, opens X Home, keeps scrolling when needed until it finds up to 3 complete items, skips video posts, accepts posts with readable Article cards or ordinary long posts, opens the article/status page to extract full text, records sent links in SQLite, writes full records to Feishu Base when configured, and then sends the digest to Feishu when `FEISHU_WEBHOOK_URL` is configured.

Debug one X status extraction:

```bash
python3 /Users/wenke/Desktop/Code/temp/ai_x_news_workflow.py --env-file /Users/wenke/Desktop/Code/temp/.env --debug-x-status-url 'https://x.com/yunxi0623/status/2070816412088807594'
```

## MiniMax AI Processing

MiniMax is optional. When `MINIMAX_API_KEY` is set, the workflow asks MiniMax to produce the AI summary and a Feishu-doc-ready `doc_body`. Summary generation and doc-body formatting are separate API calls, so one failure only falls back that one field. The `doc_body` prompt is intentionally conservative: it asks MiniMax to preserve the original article content and order while only improving line breaks, sections, and list formatting. Without the key, it falls back to the local rule-based summary and original extracted body.

```bash
MINIMAX_ENABLE=1
MINIMAX_API_KEY=...
MINIMAX_API_URL=https://api.minimaxi.com/v1/chat/completions
MINIMAX_MODEL=MiniMax-M3
MINIMAX_TIMEOUT=90
MINIMAX_REASONING_SPLIT=1
MINIMAX_RETRIES=2
MINIMAX_RETRY_DELAY=2
MINIMAX_MAX_INPUT_CHARS=30000
MINIMAX_MAX_TOKENS=8192
MINIMAX_SUMMARY_MAX_INPUT_CHARS=12000
MINIMAX_SUMMARY_MAX_TOKENS=2048
MINIMAX_DOC_MAX_INPUT_CHARS=30000
MINIMAX_DOC_MAX_TOKENS=8192
MINIMAX_DOC_NO_SPLIT_CHARS=7000
MINIMAX_DOC_TARGET_CHUNK_CHARS=6000
MINIMAX_DOC_MAX_CHUNKS=4
LARK_DOC_MAX_PARAGRAPHS=240
LARK_DOC_PARAGRAPH_MAX_CHARS=600
```

## Feishu Base and Docs Output

The workflow can write structured article records to Feishu Base through `lark-cli`:

```bash
LARK_CLI_PATH=/opt/homebrew/bin/lark-cli
LARK_CLI_AS=user
LARK_BASE_TOKEN=...
LARK_TABLE_ID=...
LARK_CREATE_DOCS=1
```

When `LARK_CREATE_DOCS=1`, each article also gets a Feishu doc containing the AI summary, tags, source metadata, author follow status, and extracted article text. The Base record stores the doc URL, original URL, fetch status, whether you follow the author on X, archive status, source, and summary. New records default `归档情况` to `未归档`. The Feishu bot message no longer includes the original article URL.
