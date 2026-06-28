# Practical AI News to Feishu

> Local-first AI news collector for RSS, X, MiniMax summaries, Feishu Base/Docs, and Feishu bot digests.

[English](README_EN.md) · [系统架构](docs/ARCHITECTURE_CN.md) · [配置指南](docs/CONFIGURATION_CN.md) · [Bug 修复记录](docs/BUGFIX_LOG_CN.md)

Practical AI News to Feishu 是一个本地优先的 AI 资讯自动化工作流。它可以从 RSS、X API、或通过 Kimi WebBridge 控制的真实浏览器 X 首页采集内容，抽取长文正文，生成中文摘要，写入飞书多维表格/云文档，并发送飞书机器人通知。

项目默认不依赖第三方 Python 包。基础模式只需要 Python 标准库和一个飞书机器人 webhook；MiniMax、X API、Kimi WebBridge、Feishu Base/Docs 都是可选增强。

## 功能亮点

| 能力 | 默认是否必需 | 说明 |
| --- | --- | --- |
| RSS 采集 | 可选 | 适合跨平台、低依赖的基础模式。 |
| X API 采集 | 可选 | 需要可用的 X API bearer token 和额度。 |
| X 首页浏览器采集 | 可选 | 通过 [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge) 使用你的真实浏览器登录态。 |
| SQLite 去重 | 自动 | 避免重复推送同一条资讯。 |
| MiniMax 摘要/文档排版 | 可选 | 没有 token 时自动使用本地规则摘要和原文正文。 |
| 飞书机器人通知 | 非 dry-run 必需 | 输出稳定的“标题 + AI摘要 + 信息标签”结构。 |
| 飞书 Base/Docs | 可选 | 需要 [`lark-cli`](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed)、Base token 和 table id。 |
| macOS 定时运行 | 可选 | 提供 `launchd` 模板。Windows/Linux 可用系统计划任务或 cron。 |

## 适合谁

- 想定时收集 AI 工具、教程、Prompt、自动化案例和长文的人。
- 想把 X 上的长文沉淀到飞书知识库，而不是只保留原始链接的人。
- 想要一个可以从轻量 RSS-only 模式逐步升级到完整飞书知识库的本地自动化项目。

## 运行模式

### 1. 最小模式：RSS + 飞书机器人

适合第一次试跑、Windows 用户、没有 X API / MiniMax / lark-cli 的用户。

```env
ENABLE_RSS=1
ENABLE_WEBBRIDGE_X=0
ENABLE_X=0
MINIMAX_ENABLE=0
LARK_BASE_TOKEN=
LARK_TABLE_ID=
FEISHU_WEBHOOK_URL=...
```

这个模式会读取 RSS，使用本地规则生成摘要，通过飞书机器人发送通知。

### 2. 浏览器模式：X 首页 + 飞书机器人

适合已经安装 [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge)，并且浏览器里登录了 X 的用户。

```env
ENABLE_RSS=0
ENABLE_WEBBRIDGE_X=1
WEBBRIDGE_URL=http://127.0.0.1:10086/command
MINIMAX_ENABLE=0
FEISHU_WEBHOOK_URL=...
```

没有 MiniMax token 也可以跑。工作流会使用本地摘要和原始正文。

### 3. 完整模式：X + MiniMax + Feishu Base/Docs

适合正式知识库沉淀。MiniMax token 套餐可参考 [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan)。

```env
ENABLE_WEBBRIDGE_X=1
MINIMAX_ENABLE=1
MINIMAX_API_KEY=...
LARK_BASE_TOKEN=...
LARK_TABLE_ID=...
LARK_CREATE_DOCS=1
FEISHU_WEBHOOK_URL=...
```

MiniMax-M3 请求会显式设置 `thinking: {"type": "disabled"}`，并使用 `max_completion_tokens`，避免推理内容拉长上下文或造成空正文。

## 快速开始

### 1. 克隆项目

```bash
git clone <your-repo-url>
cd ai-news-feishu-workflow
```

### 2. 准备 Python

需要 Python 3.10+。

macOS / Linux:

```bash
python3 --version
```

Windows PowerShell:

```powershell
py -3 --version
```

本项目核心逻辑无 Python 第三方依赖，因此不需要 `pip install` 才能运行基础模式。

### 3. 创建 `.env`

macOS / Linux:

```bash
cp config.rss.example.env .env
```

Windows PowerShell:

```powershell
Copy-Item config.rss.example.env .env
```

至少填写：

```env
FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/...
```

如果你没有 MiniMax token 或付费计划，保持：

```env
MINIMAX_ENABLE=0
MINIMAX_API_KEY=
```

工作流仍然会运行，只是摘要会改用本地规则，飞书文档正文会使用原始抽取内容。

### 4. Dry run

只验证入口和配置加载，不采集外部来源：

```bash
python3 -m ai_news_workflow --env-file .env --no-rss --dry-run --include-seen
```

测试 RSS-only 模式：

```bash
python3 -m ai_news_workflow --env-file .env --dry-run --include-seen
```

Windows PowerShell:

```powershell
py -3 -m ai_news_workflow --env-file .env --dry-run --include-seen
```

### 5. 发送到飞书

```bash
python3 -m ai_news_workflow --env-file .env
```

Windows PowerShell:

```powershell
py -3 -m ai_news_workflow --env-file .env
```

## Windows 用户怎么用

Windows 用户建议先从 RSS-only 模式开始：

1. 安装 Python 3.10+。
2. 复制 `.env`。
3. 设置 `ENABLE_RSS=1`、`ENABLE_WEBBRIDGE_X=0`、`MINIMAX_ENABLE=0`。
4. 设置 `STATE_DB=./runtime/ai_news_state.sqlite3`。
5. 使用 `py -3 -m ai_news_workflow --env-file .env --dry-run --include-seen` 测试。

如果要使用 Feishu Base/Docs，需要额外安装 [`lark-cli`](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed)，并把 `LARK_CLI_PATH` 设置为 Windows 可执行文件路径，例如：

```env
LARK_CLI_PATH=C:\Tools\lark-cli.exe
```

如果要使用 X 首页浏览器采集，需要确保 [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge) 在 Windows 上可用并已连接浏览器扩展。否则请保持 `ENABLE_WEBBRIDGE_X=0`。

## 项目结构

```text
.
├── ai_x_news_workflow.py          # 兼容入口，保留给历史命令和 launchd
├── ai_news_workflow/
│   ├── __init__.py
│   ├── __main__.py                # python -m ai_news_workflow
│   ├── cli.py                     # 工作流主编排
│   └── minimax_processor.py       # MiniMax 摘要和文档排版
├── minimax_processor.py           # 旧导入兼容入口
├── config.rss.example.env         # 环境变量模板
├── com.local.ai-x-news.plist      # macOS launchd 模板
├── docs/
│   ├── ARCHITECTURE.md            # 系统架构说明
│   ├── ARCHITECTURE_CN.md         # 系统架构说明（中文）
│   ├── BUGFIX_LOG.md              # Bug 修复和验证记录
│   ├── BUGFIX_LOG_CN.md           # Bug 修复和验证记录（中文）
│   ├── CONFIGURATION.md           # 配置说明
│   ├── CONFIGURATION_CN.md        # 配置说明（中文）
│   └── PROJECT_INTRO.md           # 中文叙事版项目介绍
├── README.md
├── README_EN.md
├── LICENSE
└── pyproject.toml
```

## 输出格式

飞书通知保持稳定结构：

```text
X资讯（时间）

No.1
1. 【标题】标题文本
2. 【AI摘要】:摘要文本
3. 【信息标签】：标签列表
```

如果启用了飞书云文档，标题链接优先指向生成的文档；否则回退到原始链接。

## 定时运行

### macOS launchd

macOS 上建议把运行时文件放到非 Desktop 目录，避免隐私权限拦截：

```text
/Users/your-name/.ai-news-workflow/
├── ai_x_news_workflow.py
├── ai_news_workflow/
├── .env
├── ai_news_state.sqlite3
├── ai_x_news.out.log
└── ai_x_news.err.log
```

安装或刷新 `launchd`：

```bash
mkdir -p ~/Library/LaunchAgents
cp com.local.ai-x-news.plist ~/Library/LaunchAgents/com.local.ai-x-news.plist
launchctl load ~/Library/LaunchAgents/com.local.ai-x-news.plist
```

同步开发目录到执行目录：

```bash
python3 scripts/sync_runtime.py
```

脚本会把当前仓库代码和 `.env` 同步到 `~/.ai-news-workflow/`，并自动保留执行端专属的 `STATE_DB=/Users/your-name/.ai-news-workflow/ai_news_state.sqlite3` 和 MiniMax 调试日志路径。它也会移除已废弃的 `MINIMAX_REASONING_SPLIT`，避免执行端继续使用旧参数。

只检查代码是否一致：

```bash
python3 scripts/sync_runtime.py --check
```

查看运行状态：

```bash
launchctl print gui/$(id -u)/com.local.ai-x-news
```

### Windows Task Scheduler

用“任务计划程序”创建任务，程序选择 Python launcher：

```text
Program: py
Arguments: -3 -m ai_news_workflow --env-file C:\path\to\repo\.env
Start in: C:\path\to\repo
```

### Linux cron

```cron
0 */2 * * * cd /path/to/ai-news-feishu-workflow && python3 -m ai_news_workflow --env-file .env >> runtime/ai_news.out.log 2>> runtime/ai_news.err.log
```

## 调试

调试 X 首页可见候选：

```bash
python3 ai_x_news_workflow.py --env-file .env --debug-webbridge-x-candidates
```

调试单条 X status 正文抽取：

```bash
python3 ai_x_news_workflow.py --env-file .env --debug-x-status-url 'https://x.com/example/status/1234567890'
```

语法检查：

```bash
PYTHONPYCACHEPREFIX=./runtime/pycache python3 -m py_compile ai_x_news_workflow.py minimax_processor.py ai_news_workflow/*.py
```

Windows PowerShell:

```powershell
$env:PYTHONPYCACHEPREFIX = ".\runtime\pycache"
py -3 -m py_compile ai_x_news_workflow.py minimax_processor.py ai_news_workflow\__init__.py ai_news_workflow\__main__.py ai_news_workflow\cli.py ai_news_workflow\minimax_processor.py
```

## 常见问题

### 没有 MiniMax token 能用吗？

可以。设置：

```env
MINIMAX_ENABLE=0
MINIMAX_API_KEY=
```

工作流会使用本地规则摘要，并把原始正文写入通知或文档。

如果后续要启用 MiniMax，可先查看 [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan)，再设置 `MINIMAX_ENABLE=1` 和 `MINIMAX_API_KEY`。

### 不想写入 Feishu Base/Docs，只想发机器人通知？

保持下面两个变量为空：

```env
LARK_BASE_TOKEN=
LARK_TABLE_ID=
```

此时不需要安装 `lark-cli`。

如果需要 Base/Docs 能力，可参考 [`lark-cli` 使用说明](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed)。

### 没有 X API 额度怎么办？

保持：

```env
ENABLE_X=0
```

你可以使用 RSS-only 模式，或者在 Kimi WebBridge 可用时使用浏览器采集模式。

### X 页面里有视频和 Article，是否会被跳过？

不会。项目已经修复“视频 + Article 被误跳过”的问题。相关记录见 [docs/BUGFIX_LOG_CN.md](docs/BUGFIX_LOG_CN.md)。

## 运行态文件

不要提交这些本地文件：

- `.env`
- `runtime/`
- `*.log`
- `*.sqlite3`
- `__pycache__/`
- `.DS_Store`

## 参考链接

- [Kimi WebBridge](https://www.kimi.com/zh-cn/features/webbridge)
- [飞书 lark-cli 使用说明](https://www.xiaohongshu.com/explore/69cbcd750000000023013fce?xsec_token=ABbr1a4uwU5Cuyh3kfZxkuOPjWYIGuENNUlfY8MiL9ono=&xsec_source=pc_search&source=web_explore_feed)
- [MiniMax Token Plan](https://platform.minimaxi.com/subscribe/token-plan)

## License

MIT License. See [LICENSE](LICENSE).

## 发布前检查

```bash
git status --short
PYTHONPYCACHEPREFIX=./runtime/pycache python3 -m py_compile ai_x_news_workflow.py minimax_processor.py ai_news_workflow/*.py
python3 -m ai_news_workflow --env-file .env --dry-run --include-seen
```

## 维护原则

- 根目录入口保持兼容，避免破坏现有手动命令和调度。
- 新功能优先放入 `ai_news_workflow/` 包内。
- 外部服务失败要局部降级。
- Bug 修复要追加到 [docs/BUGFIX_LOG_CN.md](docs/BUGFIX_LOG_CN.md) 和 [docs/BUGFIX_LOG.md](docs/BUGFIX_LOG.md)。
- 不提交密钥、日志、数据库和浏览器会话信息。
