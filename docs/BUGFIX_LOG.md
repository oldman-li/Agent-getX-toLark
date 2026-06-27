# Bugfix Log

This document records production-relevant defects, fixes, verification evidence, and follow-up notes for the Practical AI News to Feishu workflow.

[中文](BUGFIX_LOG_CN.md)

## How to Add a Record

Use this structure for every future bugfix:

- `ID`: stable identifier in the form `BUG-YYYYMMDD-NN`.
- `Date`: local date when the fix was made or verified.
- `Status`: `fixed`, `verified`, `monitoring`, or `reopened`.
- `Severity`: `critical`, `high`, `medium`, or `low`.
- `Area`: affected module or integration.
- `Symptom`: what the user or workflow observed.
- `Reproduction`: link, command, input data, or scheduler evidence.
- `Root Cause`: why the bug happened.
- `Fix`: what changed.
- `Verification`: commands, API responses, extracted fields, or output links.
- `Regression Guard`: what to watch or test next time.

## Records

### BUG-20260628-01: MiniMax-M3 thinking caused long or empty document formatting responses

- `Date`: 2026-06-28
- `Status`: fixed and verified
- `Severity`: high
- `Area`: `ai_news_workflow/minimax_processor.py`
- `Symptom`: Long article formatting through MiniMax-M3 could return empty content or spend output budget on thinking text. The previous `reasoning_split` setting separated reasoning output but did not disable thinking.
- `Reproduction`: Long-form X Article document formatting with MiniMax-M3; user reported repeated too-long or empty responses during Feishu document layout.
- `Root Cause`: MiniMax-M3 enables thinking by default. The workflow sent `reasoning_split`, which only changes output formatting and does not turn off thinking.
- `Fix`: Added `thinking: {"type": "disabled"}` to MiniMax chat-completion payloads, removed `reasoning_split`, and switched the generated-length field to `max_completion_tokens`.
- `Verification`: A payload smoke test confirmed `thinking` is disabled, `max_completion_tokens` is present, and `reasoning_split` / `max_tokens` are absent. A live MiniMax summary probe returned clean Chinese summary text without `<think>` content.
- `Regression Guard`: Any future MiniMax adapter changes must inspect the final request payload and confirm `thinking.type == "disabled"` for MiniMax-M3.

### BUG-20260628-02: X posts containing both video and Article were skipped

- `Date`: 2026-06-28
- `Status`: fixed and verified
- `Severity`: high
- `Area`: `ai_news_workflow/cli.py`, Kimi WebBridge X extraction
- `Symptom`: X status pages that contained an Article and also included video media were skipped by the collector.
- `Reproduction`: `https://x.com/Av1dlive/status/2070824881005223947` contained a readable Article, but the collector skipped it because `has_video` was true.
- `Root Cause`: The visible-post JavaScript filtered out every candidate with `has_video=true`. Python then repeated the same hard skip before checking whether an Article card was present. A secondary issue misclassified social subpages such as `/quotes` as status/article links.
- `Fix`: Removed the JavaScript-level `!post.has_video` filter. Python now skips video only when no Article card exists. Status-link extraction now excludes `/quotes`, `/retweets`, and `/likes`.
- `Verification`: The test status was retained as a candidate with `has_video=true` and `article_text_len=334`. Detail enrichment successfully resolved the nested Article URL `https://x.com/Av1dlive/status/2070548049680892003`, set `fetch_status` to `成功`, and extracted an Article body of 33,885 characters.
- `Regression Guard`: Test future X extraction changes against at least one video-plus-Article post and one pure-video post. The first must be kept when Article text exists; the second may still be skipped.

### BUG-20260628-03: Specific nested X Article workflow verification

- `Date`: 2026-06-28
- `Status`: verified
- `Severity`: medium
- `Area`: Kimi WebBridge extraction, MiniMax processing, Feishu publishing
- `Symptom`: Need to confirm that an input status can resolve into a different nested Article status and still complete the full publishing workflow.
- `Reproduction`: Input URL `https://x.com/rewind02/status/2056850947947827403`.
- `Root Cause`: This was a verification case, not a defect. It exercises the same nested-Article path that can fail when candidate filtering is too strict.
- `Fix`: No code change. Ran a targeted single-link workflow using the existing extraction, MiniMax, Feishu Docs/Base, webhook, and SQLite marking functions.
- `Verification`: The workflow resolved the Article to `https://x.com/0xDepressionn/status/2055999112470839383`, extracted 11,196 body characters, generated a 237-character MiniMax summary, created Feishu doc `https://my.feishu.cn/docx/RWXPdvxPTowSsfxCzytcnnvJngd`, and received Feishu webhook success JSON.
- `Regression Guard`: Keep this URL as a manual smoke-test candidate for nested Article handling, especially after WebBridge DOM selector changes.
