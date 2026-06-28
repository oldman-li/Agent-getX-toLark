# Practical AI News to Feishu

> Local-first AI news collector for RSS, X, MiniMax summaries, Feishu Base/Docs, and Feishu bot digests.

[中文](README.md) · [Architecture](docs/ARCHITECTURE.md) · [中文架构](docs/ARCHITECTURE_CN.md) · [Configuration](docs/CONFIGURATION.md) · [中文配置](docs/CONFIGURATION_CN.md) · [Bugfix Log](docs/BUGFIX_LOG.md)

Practical AI News to Feishu collects practical AI news from RSS, the X API, or a logged-in X Home timeline controlled through Kimi WebBridge. It extracts article bodies, creates Chinese summaries, writes structured records to Feishu Base/Docs, and sends a concise Feishu bot digest.

The basic workflow uses only the Python standard library and a Feishu bot webhook. MiniMax, X API, Kimi WebBridge, and Feishu Base/Docs are optional.

## Feature Matrix

| Feature | Required? | Notes |
| --- | --- | --- |
| RSS collection | Optional | Best first-run mode and easiest cross-platform setup. |
| X API collection | Optional | Requires a valid X API bearer token and read credits. |
| Browser-based X Home collection | Optional | Uses [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge) and your real browser login session. |
| SQLite dedupe | Automatic | Prevents repeated delivery. |
| MiniMax summaries/doc formatting | Optional | Falls back to local rule-based summaries when disabled. |
| Feishu bot delivery | Required outside dry-run | Sends the digest. |
| Feishu Base/Docs | Optional | Requires [`lark-cli`](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed), Base token, and table id. |
| Scheduling | Optional | macOS `launchd`, Windows Task Scheduler, or Linux cron. |

## Operating Profiles

### RSS-only, no paid model

```env
ENABLE_RSS=1
ENABLE_X=0
ENABLE_WEBBRIDGE_X=0
MINIMAX_ENABLE=0
LARK_BASE_TOKEN=
LARK_TABLE_ID=
FEISHU_WEBHOOK_URL=...
```

This mode works on macOS, Linux, and Windows without MiniMax, X API, Kimi WebBridge, or `lark-cli`.

### Browser-based X collection, no MiniMax

```env
ENABLE_RSS=0
ENABLE_X=0
ENABLE_WEBBRIDGE_X=1
WEBBRIDGE_URL=http://127.0.0.1:10086/command
MINIMAX_ENABLE=0
FEISHU_WEBHOOK_URL=...
```

The workflow will use local summaries and original extracted article text. See [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge) for the browser bridge feature.

### Full Feishu knowledge-base mode

```env
ENABLE_WEBBRIDGE_X=1
MINIMAX_ENABLE=1
MINIMAX_API_KEY=...
LARK_BASE_TOKEN=...
LARK_TABLE_ID=...
LARK_CREATE_DOCS=1
FEISHU_WEBHOOK_URL=...
```

MiniMax-M3 requests explicitly set `thinking: {"type": "disabled"}` and use `max_completion_tokens`. See [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan) before enabling paid model usage.

## Quick Start

Clone the repository:

```bash
git clone <your-repo-url>
cd ai-news-feishu-workflow
```

Check Python 3.10+:

```bash
python3 --version
```

Windows PowerShell:

```powershell
py -3 --version
```

Copy the environment template:

```bash
cp config.rss.example.env .env
```

Windows PowerShell:

```powershell
Copy-Item config.rss.example.env .env
```

Fill in at least:

```env
FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/...
```

If you do not have a MiniMax token or paid plan:

```env
MINIMAX_ENABLE=0
MINIMAX_API_KEY=
```

Verify the entrypoint and config loading without external collection:

```bash
python3 -m ai_news_workflow --env-file .env --no-rss --dry-run --include-seen
```

Run an RSS dry test:

```bash
python3 -m ai_news_workflow --env-file .env --dry-run --include-seen
```

Windows PowerShell:

```powershell
py -3 -m ai_news_workflow --env-file .env --dry-run --include-seen
```

Send a real Feishu message:

```bash
python3 -m ai_news_workflow --env-file .env
```

## Windows Notes

Start with RSS-only mode:

```env
ENABLE_RSS=1
ENABLE_WEBBRIDGE_X=0
ENABLE_X=0
MINIMAX_ENABLE=0
STATE_DB=./runtime/ai_news_state.sqlite3
```

If you want Feishu Base/Docs on Windows, install [`lark-cli`](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed) and set:

```env
LARK_CLI_PATH=C:\Tools\lark-cli.exe
```

If [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge) is unavailable on your Windows setup, keep `ENABLE_WEBBRIDGE_X=0`.

## Repository Layout

```text
.
├── ai_x_news_workflow.py          # backward-compatible entrypoint
├── ai_news_workflow/
│   ├── __init__.py
│   ├── __main__.py                # python -m ai_news_workflow
│   ├── cli.py                     # workflow orchestration
│   └── minimax_processor.py       # MiniMax summaries and document formatting
├── minimax_processor.py           # legacy import wrapper
├── config.rss.example.env         # environment template
├── com.local.ai-x-news.plist      # macOS launchd template
├── docs/
│   ├── ARCHITECTURE.md
│   ├── ARCHITECTURE_CN.md
│   ├── BUGFIX_LOG.md
│   ├── BUGFIX_LOG_CN.md
│   ├── CONFIGURATION.md
│   ├── CONFIGURATION_CN.md
│   └── PROJECT_INTRO.md
├── README.md
├── README_EN.md
├── LICENSE
└── pyproject.toml
```

## Configuration

See [docs/CONFIGURATION.md](docs/CONFIGURATION.md) for all environment variables.

Important defaults:

- `MINIMAX_ENABLE=0`: no paid model required.
- `STATE_DB=./runtime/ai_news_state.sqlite3`: portable local SQLite state.
- Empty `LARK_BASE_TOKEN` and `LARK_TABLE_ID`: bot-only mode, no `lark-cli` required.

## Scheduling

macOS:

```bash
mkdir -p ~/Library/LaunchAgents
cp com.local.ai-x-news.plist ~/Library/LaunchAgents/com.local.ai-x-news.plist
launchctl load ~/Library/LaunchAgents/com.local.ai-x-news.plist
launchctl print gui/$(id -u)/com.local.ai-x-news
```

Sync the development checkout into the macOS runtime directory:

```bash
python3 scripts/sync_runtime.py
```

The script copies the current code and `.env` into `~/.ai-news-workflow/`, while preserving runtime-specific paths such as `STATE_DB=/Users/your-name/.ai-news-workflow/ai_news_state.sqlite3` and the MiniMax debug log path. It also removes the deprecated `MINIMAX_REASONING_SPLIT` key from the runtime env.

Check whether runtime code matches the repo:

```bash
python3 scripts/sync_runtime.py --check
```

Windows Task Scheduler:

```text
Program: py
Arguments: -3 -m ai_news_workflow --env-file C:\path\to\repo\.env
Start in: C:\path\to\repo
```

Linux cron:

```cron
0 */2 * * * cd /path/to/ai-news-feishu-workflow && python3 -m ai_news_workflow --env-file .env >> runtime/ai_news.out.log 2>> runtime/ai_news.err.log
```

## Debugging

Debug visible X candidates:

```bash
python3 ai_x_news_workflow.py --env-file .env --debug-webbridge-x-candidates
```

Debug one X status:

```bash
python3 ai_x_news_workflow.py --env-file .env --debug-x-status-url 'https://x.com/example/status/1234567890'
```

Syntax check:

```bash
PYTHONPYCACHEPREFIX=./runtime/pycache python3 -m py_compile ai_x_news_workflow.py minimax_processor.py ai_news_workflow/*.py
```

Windows PowerShell:

```powershell
$env:PYTHONPYCACHEPREFIX = ".\runtime\pycache"
py -3 -m py_compile ai_x_news_workflow.py minimax_processor.py ai_news_workflow\__init__.py ai_news_workflow\__main__.py ai_news_workflow\cli.py ai_news_workflow\minimax_processor.py
```

## Local Files Not for Git

- `.env`
- `runtime/`
- `*.log`
- `*.sqlite3`
- `__pycache__/`
- `.DS_Store`

## References

- [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge)
- [Feishu lark-cli guide](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed)
- [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan)

## License

MIT License. See [LICENSE](LICENSE).

## Release Checklist

```bash
git status --short
PYTHONPYCACHEPREFIX=./runtime/pycache python3 -m py_compile ai_x_news_workflow.py minimax_processor.py ai_news_workflow/*.py
python3 -m ai_news_workflow --env-file .env --dry-run --include-seen
```
