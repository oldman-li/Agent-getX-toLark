# 项目介绍

Practical AI News to Feishu 是一个本地优先的 AI 资讯自动化项目。

它的目标很简单，把散落在 RSS、X API、X 首页长文里的 AI 信息收集起来，去重、抽正文、生成摘要，然后通过飞书机器人、飞书多维表格和飞书云文档沉淀成一个可持续更新的个人知识流。

这个项目不是一个大型平台，也不是一个 SaaS 服务。它更像是一个能跑在自己电脑上的小型信息管道。

## 它解决什么问题

AI 资讯太多了。

RSS 里有公司博客，X 上有一手长帖，社区里有教程、Prompt、工具更新和经验分享。如果每天靠手刷，很容易漏，也很容易重复看。

这个项目做的是几件具体的事：

- 定时采集 RSS、X API 或 X 首页内容。
- 只保留没有推送过的新内容。
- 对 X Article 和长帖尽量抽取完整正文。
- 没有 MiniMax token 时，用本地规则生成摘要。
- 有 MiniMax token 时，生成更好的中文摘要和飞书文档正文。
- 可选写入飞书 Base 和飞书 Docs。
- 最后通过飞书机器人发送稳定格式的简报。

## 推荐使用路径

第一次使用，建议从 RSS-only 模式开始。

这个模式不需要 MiniMax，不需要 X API，不需要 Kimi WebBridge，也不需要 `lark-cli`。只要 Python 3.10+ 和飞书机器人 webhook 就能 dry-run。

跑通之后，再按需开启：

- Kimi WebBridge，用真实浏览器登录态读取 X 首页。
- MiniMax，用于更好的中文摘要和文档排版。
- Feishu Base/Docs，用于长期知识库沉淀。
- macOS `launchd`、Windows Task Scheduler 或 Linux cron，用于定时运行。

## 为什么是本地优先

因为这个项目会碰到很多个人上下文。

浏览器登录态、飞书 webhook、飞书 Base token、SQLite 去重状态、调试日志，这些都不应该随便放到远端服务里。

所以项目默认把敏感配置放在 `.env`，把运行态文件放在 `runtime/` 或用户自己的隐藏目录，并通过 `.gitignore` 避免提交到 GitHub。

## 当前状态

当前版本已经完成：

- Python 包结构入口。
- 根目录兼容脚本。
- RSS、X API、Kimi WebBridge 三类来源。
- SQLite 去重。
- MiniMax-M3 thinking 关闭和本地降级。
- Feishu bot、Base、Docs 输出。
- 中英文 README。
- 中英文配置、架构、Bug 修复记录。

后续重构会继续把 `ai_news_workflow/cli.py` 中的功能拆成更清晰的模块，比如 `sources/`、`publishers/`、`state.py` 和 `text_utils.py`。
