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

### BUG-20260628-04: Feishu Docs silently used original-body fallback when MiniMax was not enabled

- `Date`: 2026-06-28
- `Status`: fixed and monitoring
- `Severity`: medium
- `Area`: MiniMax processing, Feishu Docs publishing, runtime logging
- `Symptom`: The latest scheduled workflow created Feishu documents whose body had no clear formatting and looked like flat original paragraphs.
- `Reproduction`: Inspecting `/Users/wenke/.ai-news-workflow/.env` showed no `MINIMAX_API_KEY` and no explicit `MINIMAX_ENABLE=1`. In that state the workflow falls back to local summaries and original article bodies, so Docs creation still succeeds but the body is not MiniMax-formatted Markdown.
- `Root Cause`: The MiniMax fallback path had poor observability. Missing keys, request failures, empty responses, or too-short document bodies were only partially visible through stderr, making it hard to inspect the actual request, response, and selected document body source.
- `Fix`: Added MiniMax JSONL debug logging for `minimax_skipped`, `minimax_request`, `minimax_response`, `minimax_error`, `minimax_article_result`, and `lark_doc_body_selected`. Logs redact token/key/secret fields and are controlled by `MINIMAX_LOG_PATH`, `MINIMAX_LOG_ENABLE`, and `MINIMAX_LOG_MAX_CHARS`.
- `Verification`: Python compilation passed. Configuration docs and `.env` template now document MiniMax logging variables. After the next production run, `/Users/wenke/.ai-news-workflow/minimax_debug.jsonl` can confirm whether the run missed a key, received a MiniMax response, and used AI-formatted content or fallback content for Feishu Docs.
- `Regression Guard`: Future MiniMax or Feishu Docs publishing changes must preserve observable logs for skip reason, request, response, and final document body source.

### BUG-20260628-05: MiniMax returned formatted Markdown but internal code fences were mistaken for the outer wrapper

- `Date`: 2026-06-28
- `Status`: fixed and verified
- `Severity`: high
- `Area`: `ai_news_workflow/minimax_processor.py`
- `Symptom`: In a real dry-run, MiniMax returned roughly 6,000 characters of formatted Markdown for the document body, but the workflow still reported `MiniMax doc body too short` and fell back to the original article body.
- `Reproduction`: Run dry-run against an X Article containing command examples in fenced code blocks. The MiniMax log showed `minimax_response.content_chars=6060`, but `minimax_article_result.used_ai_doc_body=false` with `input=5580, output=108`.
- `Root Cause`: `clean_markdown_response` used `re.search` to unwrap any Markdown fence. When the formatted body contained a normal internal code block, the cleaner treated the first code block as the entire response and discarded the surrounding formatted document.
- `Fix`: Changed Markdown fence unwrapping to `re.fullmatch`, so it only unwraps when the entire response is wrapped in a single markdown/md code fence. Internal code blocks are preserved.
- `Verification`: A local regression sample confirms that Markdown with internal code blocks is no longer truncated, while fully fenced Markdown responses still unwrap correctly. A follow-up real dry-run no longer entered the too-short fallback.
- `Regression Guard`: Future MiniMax response-cleaning changes must test both fully fenced responses and formatted Markdown containing internal code blocks.
