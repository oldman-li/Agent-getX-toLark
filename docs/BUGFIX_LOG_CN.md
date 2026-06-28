# Bug 修复记录

本文档记录 Practical AI News to Feishu 中与生产运行相关的缺陷、修复、验证证据和后续注意事项。

[English](BUGFIX_LOG.md)

## 如何追加记录

后续每次修复 Bug，都按这个结构追加：

- `ID`：稳定编号，格式为 `BUG-YYYYMMDD-NN`。
- `Date`：修复或验证发生的本地日期。
- `Status`：`fixed`、`verified`、`monitoring` 或 `reopened`。
- `Severity`：`critical`、`high`、`medium` 或 `low`。
- `Area`：受影响模块或外部集成。
- `Symptom`：用户或工作流观察到的现象。
- `Reproduction`：复现链接、命令、输入数据或调度证据。
- `Root Cause`：根因。
- `Fix`：修复方式。
- `Verification`：命令、API 响应、抽取字段或输出链接。
- `Regression Guard`：后续要监控或回归测试的内容。

## 记录

### BUG-20260628-01：MiniMax-M3 thinking 导致文档排版响应过长或为空

- `Date`：2026-06-28
- `Status`：fixed and verified
- `Severity`：high
- `Area`：`ai_news_workflow/minimax_processor.py`
- `Symptom`：长文通过 MiniMax-M3 排版时，可能返回空内容，或把输出预算消耗在 thinking 文本上。之前的 `reasoning_split` 只能拆分 reasoning 输出，并不能关闭 thinking。
- `Reproduction`：使用 MiniMax-M3 对 X Article 长文做飞书文档排版；用户反馈多次出现过长或空返回。
- `Root Cause`：MiniMax-M3 默认开启 thinking。工作流发送了 `reasoning_split`，但该参数只是输出格式开关，不会关闭 thinking。
- `Fix`：在 MiniMax chat-completion payload 中加入 `thinking: {"type": "disabled"}`，移除 `reasoning_split`，并将生成长度字段切换为 `max_completion_tokens`。
- `Verification`：payload smoke test 确认 `thinking` 已关闭、`max_completion_tokens` 存在、`reasoning_split` / `max_tokens` 不存在。MiniMax 真实摘要探针返回了干净中文摘要，没有 `<think>` 内容。
- `Regression Guard`：后续修改 MiniMax adapter 时，必须检查最终请求 payload，确认 MiniMax-M3 下 `thinking.type == "disabled"`。

### BUG-20260628-02：同时包含视频和 Article 的 X 帖子被跳过

- `Date`：2026-06-28
- `Status`：fixed and verified
- `Severity`：high
- `Area`：`ai_news_workflow/cli.py`，Kimi WebBridge X 抽取
- `Symptom`：包含 Article 且同时包含视频媒体的 X status 被采集器跳过。
- `Reproduction`：`https://x.com/Av1dlive/status/2070824881005223947` 包含可读 Article，但因为 `has_video=true` 被跳过。
- `Root Cause`：可见帖子抽取 JavaScript 过滤了所有 `has_video=true` 的候选。Python 层又在检查是否存在 Article 卡片前重复硬跳过。另一个次要问题是 `/quotes` 等社交子页面被误识别成 status/article 链接。
- `Fix`：移除 JavaScript 层 `!post.has_video` 过滤。Python 现在只在“有视频但没有 Article 卡片”时跳过。status 链接抽取排除 `/quotes`、`/retweets`、`/likes`。
- `Verification`：测试 status 被保留为候选，字段为 `has_video=true`、`article_text_len=334`。详情增强成功解析嵌套 Article URL `https://x.com/Av1dlive/status/2070548049680892003`，`fetch_status` 为 `成功`，抽取正文 33,885 字符。
- `Regression Guard`：后续改 X 抽取逻辑时，至少用一个“视频 + Article”帖子和一个纯视频帖子测试。前者有 Article 文本时必须保留，后者可继续跳过。

### BUG-20260628-03：指定嵌套 X Article 工作流验证

- `Date`：2026-06-28
- `Status`：verified
- `Severity`：medium
- `Area`：Kimi WebBridge 抽取、MiniMax 处理、飞书发布
- `Symptom`：需要确认输入 status 可以解析到另一个嵌套 Article status，并完整跑通发布链路。
- `Reproduction`：输入 URL `https://x.com/rewind02/status/2056850947947827403`。
- `Root Cause`：这是验证用例，不是缺陷。它覆盖了候选过滤过严时容易失败的嵌套 Article 路径。
- `Fix`：无代码改动。使用现有抽取、MiniMax、Feishu Docs/Base、webhook 和 SQLite 标记函数跑了定向单链接工作流。
- `Verification`：工作流解析到 Article `https://x.com/0xDepressionn/status/2055999112470839383`，抽取正文 11,196 字符，生成 237 字符 MiniMax 摘要，创建飞书文档 `https://my.feishu.cn/docx/RWXPdvxPTowSsfxCzytcnnvJngd`，并收到飞书 webhook success JSON。
- `Regression Guard`：将该 URL 保留为嵌套 Article 处理的手动 smoke test，尤其是在 WebBridge DOM selector 改动后。

### BUG-20260628-04：MiniMax 未启用时云文档静默使用原文兜底

- `Date`：2026-06-28
- `Status`：fixed and monitoring
- `Severity`：medium
- `Area`：MiniMax 处理、飞书 Docs 发布、运行日志
- `Symptom`：最新定时工作流创建的飞书云文档正文没有明显排版痕迹，内容看起来像原文平铺段落。
- `Reproduction`：检查生产运行目录 `/Users/wenke/.ai-news-workflow/.env`，未设置 `MINIMAX_API_KEY`，也未显式设置 `MINIMAX_ENABLE=1`。当前代码在缺少 key 时直接回退到本地摘要和原始正文，导致 Docs 创建仍成功，但正文不会经过 MiniMax Markdown 排版。
- `Root Cause`：MiniMax 降级路径缺少可观测性。缺少 key、请求失败、空返回或正文过短时，只能从 stderr 看到少量信息，无法直接检查请求、返回、最终是否使用 AI 排版。
- `Fix`：新增 MiniMax JSONL 调试日志。记录 `minimax_skipped`、`minimax_request`、`minimax_response`、`minimax_error`、`minimax_article_result` 和 `lark_doc_body_selected` 事件。日志会遮蔽 token/key/secret，并通过 `MINIMAX_LOG_PATH`、`MINIMAX_LOG_ENABLE`、`MINIMAX_LOG_MAX_CHARS` 控制。
- `Verification`：语法编译通过。配置文档和 `.env` 模板补充 MiniMax 日志变量。下一次生产运行后可查看 `/Users/wenke/.ai-news-workflow/minimax_debug.jsonl`，确认是否缺少 key、是否收到 MiniMax 返回、飞书 Docs 使用的是 AI 排版正文还是 fallback 正文。
- `Regression Guard`：后续任何 MiniMax 或飞书 Docs 发布改动，都必须保留“跳过原因、请求、响应、最终正文来源”的可观测日志。

### BUG-20260628-05：MiniMax 已返回排版正文但内部代码块被误当成外层 Markdown fence

- `Date`：2026-06-28
- `Status`：fixed and verified
- `Severity`：high
- `Area`：`ai_news_workflow/minimax_processor.py`
- `Symptom`：真实 dry-run 中 MiniMax 文档排版返回了 6000 字左右的 Markdown，但工作流仍提示 `MiniMax doc body too short`，最终飞书文档正文使用原文 fallback。
- `Reproduction`：对包含命令示例代码块的 X Article 执行 dry-run。MiniMax 日志中 `minimax_response.content_chars` 为 6060，但 `minimax_article_result.used_ai_doc_body=false`，错误信息为 `input=5580, output=108`。
- `Root Cause`：`clean_markdown_response` 使用 `re.search` 查找任意 Markdown fence。只要 MiniMax 返回正文里包含普通代码块，就会把第一个代码块内容误当成完整响应，丢弃代码块前后的全部排版正文。
- `Fix`：将 Markdown fence 拆壳逻辑改为 `re.fullmatch`，只在“整个响应被一个 markdown/md 代码块包裹”时拆壳；正文内部代码块保持原样。
- `Verification`：本地复现样例确认含内部代码块的 Markdown 不再被截断，完整外层 fenced Markdown 仍可正常拆壳。真实 dry-run 重新跑通后，MiniMax 文档排版不再进入 too-short fallback。
- `Regression Guard`：后续修改 MiniMax 响应清洗逻辑时，必须同时测试“整个响应被代码块包裹”和“正文内部包含代码块”两种情况。
