from __future__ import annotations

import html
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_API_URL = "https://api.minimaxi.com/v1/chat/completions"
DEFAULT_MODEL = "MiniMax-M3"


@dataclass(frozen=True)
class MiniMaxResult:
    summary: str
    doc_body: str
    summary_error: str = ""
    doc_body_error: str = ""


def process_article(title: str, body: str) -> MiniMaxResult:
    summary = ""
    doc_body = ""
    summary_error = ""
    doc_body_error = ""

    try:
        summary = process_summary(title, body)
    except Exception as exc:
        summary_error = str(exc)

    try:
        doc_body = format_doc_body(title, body)
    except Exception as exc:
        doc_body_error = str(exc)

    return MiniMaxResult(
        summary=summary,
        doc_body=doc_body,
        summary_error=summary_error,
        doc_body_error=doc_body_error,
    )


def process_summary(title: str, body: str) -> str:
    max_input_chars = int(os.environ.get("MINIMAX_SUMMARY_MAX_INPUT_CHARS", "12000"))
    source_body = truncate_min_chars(body, max_input_chars, min(2000, max_input_chars))
    prompt = (
        f"标题：{title}\n\n"
        f"原文：\n{source_body}\n\n"
        "请生成 180-260 个中文字符的摘要，说明核心信息、适用场景和读者价值。"
        "必须准确克制，不要加入原文没有的信息。"
        "直接返回摘要正文，不要返回 JSON，不要使用代码块。"
    )
    payload = build_chat_payload(
        "你是一个面向普通人的 AI 资讯编辑。直接返回摘要正文。",
        prompt,
        max_tokens=int(os.environ.get("MINIMAX_SUMMARY_MAX_TOKENS", "2048")),
        response_format=False,
        debug_context={"phase": "summary", "title": title, "input_chars": len(source_body)},
    )
    summary = strip_html(clean_markdown_response(run_chat_completion(payload))).strip()
    if not summary:
        retry_payload = build_chat_payload(
            "你是中文摘要助手。直接输出一段中文摘要，不要解释，不要思考过程。",
            f"请用 180-260 个中文字符摘要下面内容，不要返回 JSON，不要代码块。\n\n标题：{title}\n\n正文：{source_body}",
            max_tokens=int(os.environ.get("MINIMAX_SUMMARY_MAX_TOKENS", "2048")),
            response_format=False,
            debug_context={"phase": "summary_retry_empty", "title": title, "input_chars": len(source_body)},
        )
        summary = strip_html(clean_markdown_response(run_chat_completion(retry_payload))).strip()
    if not summary:
        raise RuntimeError("MiniMax returned empty summary")
    return summary


def format_doc_body(title: str, body: str) -> str:
    max_input_chars = int(os.environ.get("MINIMAX_DOC_MAX_INPUT_CHARS", os.environ.get("MINIMAX_MAX_INPUT_CHARS", "30000")))
    source_body = truncate_min_chars(body, max_input_chars, min(2000, max_input_chars))
    chunks = split_text_chunks(source_body)
    if len(chunks) > 1:
        formatted_chunks: list[str] = []
        for index, chunk in enumerate(chunks, start=1):
            try:
                formatted = format_doc_chunk(title, chunk, index=index, total=len(chunks))
            except Exception:
                formatted = fallback_chunk(title, chunk, index=index, total=len(chunks))
            formatted_chunks.append(formatted)
        return "\n\n".join(formatted_chunks).strip()
    return format_doc_chunk(title, source_body, index=1, total=1)


def format_doc_chunk(title: str, body: str, *, index: int, total: int) -> str:
    chunk_label = f"这是全文第 {index}/{total} 个片段。" if total > 1 else "这是全文。"
    prompt = (
        f"标题：{title}\n\n"
        f"{chunk_label}\n"
        f"原文片段：\n{body}\n\n"
        "请把原文整理成适合写入飞书云文档的 Markdown 正文。\n"
        "硬性要求：\n"
        "1. 只做排版，不做总结、摘要、改写、缩写、删减或合并信息。\n"
        "2. 尽量保留原文完整内容、原文顺序、原文语气和具体例子。\n"
        "3. 必须有明显排版痕迹：使用 #/##/### 标题、空行、项目符号或编号列表。\n"
        "4. 如果原文出现“第一/第二/第三/步骤/原因/方法/注意”等结构，请拆成小标题或列表。\n"
        "5. 如果单段超过 120 个中文字符，请按原文语义边界拆成更短段落，但不要删减内容。\n"
        "6. 不要加入原文没有的信息，不要删除看似重复但属于原文表达的内容。\n"
        "7. 直接返回 Markdown 正文，不要返回 JSON，不要用代码块包裹。\n"
        "8. 如果这是分块片段，不要补写其他片段的内容。"
    )
    payload = build_chat_payload(
        "你是飞书云文档排版助手。你的任务是保真排版，不是总结或改写。",
        prompt,
        max_tokens=int(os.environ.get("MINIMAX_DOC_MAX_TOKENS", os.environ.get("MINIMAX_MAX_TOKENS", "8192"))),
        response_format=False,
        debug_context={"phase": "doc_chunk", "title": title, "chunk_index": index, "chunk_total": total, "input_chars": len(body)},
    )
    formatted = clean_markdown_response(run_chat_completion(payload))
    if not formatted:
        retry_prompt = (
            f"标题：{title}\n\n"
            f"原文片段（第 {index}/{total} 段）：\n{body}\n\n"
            "请直接返回 Markdown 排版后的正文。只排版，不总结，不删减，不改写。"
            "使用标题、空行和列表，让结构清楚。不要返回 JSON。"
        )
        retry_payload = build_chat_payload(
            "你是飞书文档排版助手。直接输出 Markdown 正文。",
            retry_prompt,
            max_tokens=int(os.environ.get("MINIMAX_DOC_MAX_TOKENS", os.environ.get("MINIMAX_MAX_TOKENS", "8192"))),
            response_format=False,
            debug_context={"phase": "doc_chunk_retry_empty", "title": title, "chunk_index": index, "chunk_total": total, "input_chars": len(body)},
        )
        formatted = clean_markdown_response(run_chat_completion(retry_payload))
    if not formatted:
        raise RuntimeError("MiniMax returned empty doc body")
    if doc_body_too_short(formatted, body):
        retry_prompt = (
            f"标题：{title}\n\n"
            f"原文片段（第 {index}/{total} 段）：\n{body}\n\n"
            "上一次排版结果遗漏了大量原文。请重新输出 Markdown 正文："
            "必须保留原文绝大部分内容、顺序、例子和代码/链接，只允许增加标题、换行和列表。"
            "不要摘要，不要只输出代码块，不要省略步骤。"
        )
        retry_payload = build_chat_payload(
            "你是飞书文档保真排版助手。必须保留原文内容，只改善结构。",
            retry_prompt,
            max_tokens=int(os.environ.get("MINIMAX_DOC_MAX_TOKENS", os.environ.get("MINIMAX_MAX_TOKENS", "8192"))),
            response_format=False,
            debug_context={"phase": "doc_chunk_retry_too_short", "title": title, "chunk_index": index, "chunk_total": total, "input_chars": len(body)},
        )
        formatted = clean_markdown_response(run_chat_completion(retry_payload))
    if doc_body_too_short(formatted, body):
        raise RuntimeError(
            f"MiniMax doc body too short: input={len(strip_html_preserve_lines(body))}, output={len(strip_html_preserve_lines(formatted))}"
        )
    return formatted


def doc_body_too_short(formatted: str, source: str) -> bool:
    source_text = strip_html_preserve_lines(source)
    formatted_text = strip_html_preserve_lines(formatted)
    if len(source_text) < 800:
        return False
    return len(formatted_text) < max(300, int(len(source_text) * 0.45))


def fallback_chunk(title: str, body: str, *, index: int, total: int) -> str:
    heading = f"## 正文整理（{index}/{total}）" if total > 1 else f"# {title}"
    return f"{heading}\n\n{strip_html_preserve_lines(body)}"


def split_text_chunks(value: str) -> list[str]:
    text = strip_html_preserve_lines(value)
    max_chunks = max(1, int(os.environ.get("MINIMAX_DOC_MAX_CHUNKS", "4")))
    no_split_chars = int(os.environ.get("MINIMAX_DOC_NO_SPLIT_CHARS", "7000"))
    target_chunk_chars = int(os.environ.get("MINIMAX_DOC_TARGET_CHUNK_CHARS", "6000"))
    if len(text) <= no_split_chars:
        return [text] if text else []
    estimated_chunks = (len(text) + target_chunk_chars - 1) // target_chunk_chars
    chunk_count = min(max_chunks, max(2, estimated_chunks))
    target_size = max(1, (len(text) + chunk_count - 1) // chunk_count)
    parts = re.split(r"(\n{2,}|(?<=[。！？.!?])\s+)", text)
    chunks: list[str] = []
    current = ""
    for part in parts:
        if not part:
            continue
        candidate = f"{current}{part}" if current else part
        if len(candidate) <= target_size or len(chunks) >= chunk_count - 1:
            current = candidate
            continue
        if current.strip():
            chunks.append(current.strip())
            current = ""
        while len(part) > target_size and len(chunks) < chunk_count - 1:
            cut = natural_cut(part, target_size)
            chunks.append(cut.strip())
            part = part[len(cut):].strip()
        current = part
    if current.strip():
        chunks.append(current.strip())
    return chunks


def natural_cut(value: str, max_chars: int) -> str:
    cut = value[:max_chars]
    punctuation = max(cut.rfind(mark) for mark in ("。", "！", "？", "\n", ".", "!", "?"))
    if punctuation >= max_chars // 2:
        return value[: punctuation + 1]
    return cut


def build_chat_payload(
    system_prompt: str,
    user_prompt: str,
    *,
    max_tokens: int,
    response_format: bool,
    debug_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": os.environ.get("MINIMAX_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "thinking": {"type": "disabled"},
        "temperature": 0.2,
        "max_completion_tokens": max_tokens,
    }
    if response_format and os.environ.get("MINIMAX_RESPONSE_FORMAT", "0").strip() == "1":
        payload["response_format"] = {"type": "json_object"}
    if debug_context:
        payload["__debug_context"] = debug_context
    return payload


def run_chat_completion(payload: dict[str, Any]) -> str:
    api_key = required_env("MINIMAX_API_KEY")
    api_url = os.environ.get("MINIMAX_API_URL", DEFAULT_API_URL).strip() or DEFAULT_API_URL
    timeout = int(os.environ.get("MINIMAX_TIMEOUT", "90"))
    attempts = max(1, int(os.environ.get("MINIMAX_RETRIES", "2")))
    debug_context = payload.get("__debug_context", {})
    api_payload = {key: value for key, value in payload.items() if not key.startswith("__")}
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            log_event(
                "minimax_request",
                attempt=attempt,
                api_url=api_url,
                timeout=timeout,
                context=debug_context,
                payload=payload_for_log(api_payload),
            )
            result = request_json(
                api_url,
                method="POST",
                headers={"Authorization": f"Bearer {api_key}"},
                payload=api_payload,
                timeout=timeout,
            )
            content = extract_chat_message_content(result)
            log_event(
                "minimax_response",
                attempt=attempt,
                context=debug_context,
                content_chars=len(content),
                content=content,
                response_meta=response_meta_for_log(result),
            )
            if content.strip():
                return content
            last_error = RuntimeError("MiniMax returned empty content")
        except Exception as exc:
            last_error = exc
            log_event(
                "minimax_error",
                attempt=attempt,
                context=debug_context,
                error_type=exc.__class__.__name__,
                error=str(exc),
            )
        if attempt < attempts:
            time.sleep(float(os.environ.get("MINIMAX_RETRY_DELAY", "2")))
    raise last_error or RuntimeError("MiniMax request failed")


def minimax_log_path() -> Path:
    configured = os.environ.get("MINIMAX_LOG_PATH", "").strip()
    if configured:
        return Path(configured).expanduser()
    state_db = os.environ.get("STATE_DB", "").strip()
    if state_db:
        return Path(state_db).expanduser().parent / "minimax_debug.jsonl"
    return Path("runtime") / "minimax_debug.jsonl"


def log_event(event: str, **fields: Any) -> None:
    if os.environ.get("MINIMAX_LOG_ENABLE", "1").strip() == "0":
        return
    try:
        path = minimax_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "event": event,
            **sanitize_for_log(fields),
        }
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        return


def sanitize_for_log(value: Any) -> Any:
    max_chars = max(200, int(os.environ.get("MINIMAX_LOG_MAX_CHARS", "20000")))
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            key_text = str(key)
            if re.search(r"(api[_-]?key|access[_-]?token|bearer|secret|authorization)", key_text, re.I):
                cleaned[key_text] = "<redacted>"
            else:
                cleaned[key_text] = sanitize_for_log(item)
        return cleaned
    if isinstance(value, list):
        return [sanitize_for_log(item) for item in value]
    if isinstance(value, str):
        if len(value) > max_chars:
            return value[:max_chars] + f"...<truncated {len(value) - max_chars} chars>"
        return value
    return value


def payload_for_log(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": payload.get("model"),
        "thinking": payload.get("thinking"),
        "temperature": payload.get("temperature"),
        "max_completion_tokens": payload.get("max_completion_tokens"),
        "response_format": payload.get("response_format"),
        "messages": [
            {
                "role": message.get("role"),
                "content_chars": len(str(message.get("content", ""))),
                "content": message.get("content", ""),
            }
            for message in payload.get("messages", [])
            if isinstance(message, dict)
        ],
    }


def response_meta_for_log(result: dict[str, Any]) -> dict[str, Any]:
    choices = result.get("choices")
    first_choice = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
    return {
        "id": result.get("id"),
        "model": result.get("model"),
        "usage": result.get("usage"),
        "finish_reason": first_choice.get("finish_reason") if isinstance(first_choice, dict) else None,
    }


def request_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    request_headers = {"User-Agent": "ai-news-feishu-workflow/1.0"}
    if headers:
        request_headers.update(headers)
    if payload is not None:
        request_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            text = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        detail = re.sub(r"\s+", " ", detail).strip()
        raise RuntimeError(f"HTTP {exc.code} from MiniMax: {truncate(detail, 300)}") from exc
    return json.loads(text) if text else {}


def extract_chat_message_content(result: dict[str, Any]) -> str:
    choices = result.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0]
        if isinstance(first, dict):
            message = first.get("message")
            if isinstance(message, dict):
                content = message.get("content")
                if isinstance(content, str):
                    return content
            if isinstance(first.get("text"), str):
                return str(first["text"])
    reply = result.get("reply")
    if isinstance(reply, str):
        return reply
    output = result.get("output")
    if isinstance(output, str):
        return output
    return json.dumps(result, ensure_ascii=False)


def parse_json_object(value: str) -> dict[str, Any]:
    text = strip_think(value)
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    if not text.startswith("{"):
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            text = match.group(0)
    parsed = json.loads(text)
    return parsed if isinstance(parsed, dict) else {}


def clean_markdown_response(value: str) -> str:
    text = strip_think(value)
    fenced = re.fullmatch(r"\s*```(?:markdown|md)?\s*(.*?)\s*```\s*", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    return strip_html_preserve_lines(text)


def strip_think(value: str) -> str:
    text = (value or "").strip()
    return re.sub(r"(?is)<think>.*?</think>", "", text).strip()


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def strip_html(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", value)
    value = re.sub(r"(?s)<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def strip_html_preserve_lines(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "\n", value)
    value = re.sub(r"(?i)<\s*br\s*/?\s*>", "\n", value)
    value = re.sub(r"(?s)<[^>]+>", " ", value)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in value.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def truncate(value: str, limit: int) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    if len(value) <= limit:
        return value
    return value[: limit - 1].rstrip() + "…"


def truncate_min_chars(value: str, max_chars: int, min_chars: int) -> str:
    value = re.sub(r"\s+", " ", strip_html(value)).strip()
    if len(value) <= max_chars:
        return value
    cut = value[:max_chars].rstrip()
    punctuation = max(cut.rfind(mark) for mark in ("。", "！", "？", "；", "：", "，", ".", "!", "?", ";", ":", ","))
    if punctuation >= min_chars:
        return cut[: punctuation + 1]
    cut = cut[: max_chars - 1].rstrip() + "…"
    return cut
