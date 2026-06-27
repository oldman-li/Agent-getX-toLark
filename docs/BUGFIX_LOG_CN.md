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
