# System Architecture

This document describes the project structure, runtime boundaries, and integration flow for the Practical AI News to Feishu workflow.

[中文](ARCHITECTURE_CN.md)

## Design Goals

- Keep the existing command-line contract stable for manual runs and `launchd`.
- Move source code toward a package layout instead of root-level scripts.
- Keep secrets, logs, browser state, and SQLite runtime data outside Git.
- Treat external services as optional or failure-isolated where possible.
- Preserve the Feishu digest format expected by downstream readers.

## High-Level Flow

```text
                 ┌────────────────────┐
                 │ launchd / terminal │
                 └─────────┬──────────┘
                           │
                           v
                 ┌────────────────────┐
                 │ ai_x_news_workflow │
                 │ compatibility shim │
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

## Source Layout

```text
ai_x_news_workflow.py
```

Backward-compatible root entrypoint. It imports `ai_news_workflow.cli.main` and exits with its return code. This file exists so existing `launchd` jobs and historical shell commands do not need to change immediately.

```text
ai_news_workflow/cli.py
```

Main orchestration module. It currently contains CLI parsing, environment loading, source collection, WebBridge browser extraction, SQLite deduplication, Feishu output formatting, and publishing. This is the next target for deeper extraction into dedicated modules.

```text
ai_news_workflow/minimax_processor.py
```

MiniMax adapter. It owns summary generation, Feishu document body formatting, chunking, retries, and conservative fallback handling.

```text
minimax_processor.py
```

Compatibility import wrapper for old code that may still import `minimax_processor` from the repository root.

```text
config.rss.example.env
```

Environment template. This is documentation as much as configuration: every operational switch should be discoverable here.

```text
com.local.ai-x-news.plist
```

macOS `launchd` schedule template. Production runs should point to the hidden runtime directory, not directly to Desktop.

## Runtime Boundaries

The repository is the source tree. The recommended scheduled runtime is:

```text
/Users/your-name/.ai-news-workflow/
```

This separation matters because macOS privacy controls can block `launchd` from reading Desktop paths. The runtime directory should contain a copy of:

- `ai_x_news_workflow.py`
- `ai_news_workflow/`
- `.env`
- SQLite state database
- stdout/stderr log files

Runtime-only files remain ignored by Git:

- `.env`
- `runtime/`
- `*.log`
- `*.sqlite3`
- `__pycache__/`
- `.DS_Store`

For portable local runs, the default SQLite path is `runtime/ai_news_state.sqlite3`. Production macOS `launchd` deployments may still override `STATE_DB` to a hidden home-directory runtime path such as `/Users/your-name/.ai-news-workflow/ai_news_state.sqlite3`.

## Data Model

The central in-memory record is `NewsItem`:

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

The stable dedupe identity is stored in SQLite:

```sql
CREATE TABLE IF NOT EXISTS seen_items (
  item_id TEXT PRIMARY KEY,
  first_seen_at TEXT NOT NULL,
  score INTEGER NOT NULL,
  source TEXT NOT NULL
);
```

## External Integrations

### RSS

RSS feeds are fetched with the Python standard library and parsed with `xml.etree.ElementTree`. Feed failures are collected into an error list and do not stop other feeds.

### X API

The X API source is optional and disabled by default. `HTTP 402 CreditsDepleted` should be treated as an account credit/billing condition, not a token formatting issue.

### Kimi WebBridge

The WebBridge source controls the user's real browser through a local command endpoint. It opens X Home, extracts visible candidate posts, filters video/short content, opens status or article pages, expands hidden text, and reads the full body when possible. Reference: [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge).

Important operational rule: avoid repeated refresh loops. The current configuration keeps `WEBBRIDGE_X_REFRESH_ATTEMPTS=0` by default and relies on scrolling.

### MiniMax

MiniMax is optional. Summary generation and document body formatting are separate calls. If either fails, the workflow falls back only for that field rather than discarding the article.

MiniMax-M3 requests explicitly set `thinking` to `{"type": "disabled"}` and use `max_completion_tokens`. The workflow does not set `reasoning_split`, because thinking output is not needed for summary or document formatting. Reference: [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan).

### Feishu Base and Docs

Structured writes use `lark-cli`. This keeps Python dependencies minimal and centralizes Feishu auth in the CLI tool. The workflow validates required Base fields before writing records. Reference: [Feishu lark-cli guide](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed).

### Feishu Bot

The bot webhook is required for non-dry-run delivery. Signed bots are supported through `FEISHU_SECRET`.

## Error and Fallback Strategy

- Missing `FEISHU_WEBHOOK_URL` fails fast for non-dry-run delivery.
- RSS source failures are aggregated and reported in the digest.
- WebBridge article extraction failure removes the item when full body is required.
- MiniMax failures fall back to local summaries or original bodies.
- Feishu Base field mismatch fails with an explicit missing-field list.
- Dedupe marking happens after output processing and is skipped when `--include-seen` is used.

Operational bugfixes and verification evidence are tracked in `docs/BUGFIX_LOG.md`. When a bug affects extraction, external APIs, delivery, or scheduling behavior, add a record there with reproduction input, root cause, fix, and verification notes.

## Refactoring Roadmap

The current branch establishes a package boundary while preserving compatibility. The next low-risk extractions are:

- `config.py`: dotenv loading, environment parsing, defaults.
- `models.py`: `NewsItem` and typed payload objects.
- `text_utils.py`: HTML stripping, truncation, date parsing, stable IDs.
- `state.py`: SQLite schema and dedupe operations.
- `sources/rss.py`: RSS parsing and fetch errors.
- `sources/x_api.py`: X API recent search mapping.
- `sources/webbridge.py`: WebBridge commands, browser extraction, and JavaScript snippets.
- `publishers/feishu.py`: Feishu bot formatting and signing.
- `publishers/lark_base.py`: Base/Docs creation through `lark-cli`.

Each extraction should keep the root script and package entrypoint working before moving to the next module.
