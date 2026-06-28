#!/usr/bin/env python3
"""
Hourly practical AI news collector for Feishu.

Required environment variables:
  FEISHU_WEBHOOK_URL   Feishu bot webhook URL

Optional environment variables:
  FEISHU_SECRET        Feishu bot signing secret
  RSS_FEEDS            JSON list or newline/pipe/comma separated feed URLs
  ENABLE_X             Set to 1 to also fetch X recent search
  X_BEARER_TOKEN       X API v2 bearer token, only needed when ENABLE_X=1
  X_QUERY              X recent-search query
  ENABLE_WEBBRIDGE_X   Set to 1 to collect the logged-in X home timeline via Kimi WebBridge
  WEBBRIDGE_URL        Kimi WebBridge daemon command URL
  WEBBRIDGE_SESSION    Kimi WebBridge session name
  WEBBRIDGE_X_URL      X timeline URL to open
  WEBBRIDGE_X_LIMIT    Number of timeline tweets to collect
  WEBBRIDGE_X_MIN_TEXT_CHARS
                       Minimum non-whitespace text length for long X posts
  WEBBRIDGE_X_MAX_SCROLLS
                       Maximum scroll attempts when looking for enough posts
  WEBBRIDGE_X_REFRESH_ATTEMPTS
                       Maximum refresh attempts when scrolling is not enough
  OUTPUT_LIMIT         Number of digest items to send
  WEBBRIDGE_REQUIRE_ARTICLE_BODY
                       Only keep X items whose full article/status text was fetched
  LARK_BASE_TOKEN      Optional Feishu Base token for writing full article records
  LARK_TABLE_ID        Optional Feishu Base table id for writing full article records
  LARK_BASE_URL        Optional Feishu Base URL for notification messages
  LARK_CREATE_DOCS     Set to 1 to create one Feishu doc per article
  LARK_CLI_PATH        lark-cli path, defaults to /opt/homebrew/bin/lark-cli
  MINIMAX_API_KEY      Optional MiniMax API key for AI summary/doc formatting
  MINIMAX_API_URL      Optional MiniMax chat-completions endpoint
  MINIMAX_MODEL        Optional MiniMax model name
  MAX_RESULTS          Number of results per source
  MIN_SCORE            Deprecated compatibility setting; scoring no longer filters items
  STATE_DB             SQLite database path for deduplication
"""

from __future__ import annotations

import argparse
import base64
import email.utils
import hashlib
import hmac
import html
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import minimax_processor


DEFAULT_RSS_FEEDS = [
    "https://openai.com/news/rss.xml",
    "https://blog.google/technology/ai/rss/",
    "https://blog.google/products/gemini/rss/",
    "https://www.deepmind.com/blog/rss.xml",
    "https://huggingface.co/blog/feed.xml",
    "https://github.blog/ai-and-ml/feed/",
]
DEFAULT_X_QUERY = (
    '(AI OR "artificial intelligence" OR "LLM" OR "large language model" '
    'OR OpenAI OR Anthropic OR Gemini OR Claude OR "AI agent" OR "machine learning") '
    'lang:en -is:retweet -is:reply'
)

DEFAULT_STATE_DB = Path("runtime") / "ai_news_state.sqlite3"
X_SEARCH_URL = "https://api.x.com/2/tweets/search/recent"
DEFAULT_WEBBRIDGE_URL = "http://127.0.0.1:10086/command"
DEFAULT_WEBBRIDGE_SESSION = "x-home-digest"
DEFAULT_WEBBRIDGE_X_URL = "https://x.com/home"
DEFAULT_WEBBRIDGE_X_MIN_TEXT_CHARS = 200
DEFAULT_WEBBRIDGE_X_MAX_SCROLLS = 40
DEFAULT_WEBBRIDGE_X_REFRESH_ATTEMPTS = 0
DEFAULT_LARK_CLI_PATH = "/opt/homebrew/bin/lark-cli"
USER_AGENT = "ai-news-feishu-workflow/1.0 (+https://local.workflow)"

PRACTICAL_KEYWORDS = {
    "available": 12,
    "now available": 14,
    "new feature": 14,
    "launch": 12,
    "introducing": 12,
    "release": 10,
    "update": 8,
    "chatgpt": 12,
    "claude": 12,
    "gemini": 12,
    "copilot": 10,
    "notebooklm": 10,
    "perplexity": 10,
    "cursor": 9,
    "app": 8,
    "mobile": 8,
    "desktop": 8,
    "browser": 7,
    "voice": 10,
    "image": 8,
    "video": 10,
    "search": 8,
    "agent": 9,
    "automation": 9,
    "workspace": 8,
    "docs": 7,
    "sheets": 7,
    "slides": 7,
    "writing": 8,
    "coding": 8,
    "design": 8,
    "learning": 8,
    "course": 10,
    "academy": 10,
    "guide": 8,
    "tips": 8,
    "free": 10,
    "pricing": 12,
    "plan": 8,
    "subscription": 8,
    "privacy": 8,
    "safety": 6,
    "security": 7,
    "how to": 8,
    "prompt": 14,
    "prompts": 14,
    "prompting": 14,
    "prompt engineering": 16,
    "skill": 10,
    "skills": 10,
    "tutorial": 10,
    "template": 8,
    "templates": 8,
    "workflow": 10,
    "workflows": 10,
    "tool": 10,
    "tools": 10,
    "extension": 8,
    "plugin": 8,
    "no-code": 10,
    "creator": 8,
    "monetize": 14,
    "monetization": 14,
    "make money": 16,
    "side hustle": 16,
    "income": 12,
    "small business": 10,
    "ordinary users": 12,
    "everyone": 8,
    "beginner": 12,
    "beginners": 12,
    "office": 10,
    "productivity": 10,
    "figma": 10,
    "canva": 10,
    "creative": 8,
}
LOWER_PRIORITY_KEYWORDS = {
    "research": -5,
    "paper": -7,
    "benchmark": -6,
    "eval": -5,
    "architecture": -6,
    "dataset": -4,
    "technical report": -8,
    "funding": -8,
    "raises": -8,
    "investment": -8,
    "enterprise": -14,
    "enterprises": -14,
    "business": -6,
    "partnership": -10,
    "partner": -10,
    "partners": -10,
    "aws": -12,
    "oracle": -12,
    "cloud": -8,
    "procurement": -10,
    "economic research": -12,
    "economic research exchange": -18,
    "agi": -12,
    "cognitive framework": -14,
    "framework": -8,
    "evaluation": -8,
    "evaluations": -8,
    "kaggle": -8,
    "encoder-free": -8,
    "multimodal model": -6,
    "astrophysicist": -14,
    "black hole": -14,
    "black holes": -14,
    "simulate": -8,
    "simulation": -8,
}
AI_RELEVANCE_PATTERN = re.compile(
    r"\b(ai|artificial intelligence|chatgpt|openai|anthropic|claude|gemini|copilot|"
    r"perplexity|hugging face|llm|agent|generative)\b",
    re.IGNORECASE,
)

TOPIC_KEYWORDS = {
    "AI技能学习": (
        "skill", "skills", "course", "academy", "tutorial", "guide", "learn",
        "learning", "beginner", "beginners", "how to", "get started",
    ),
    "新AI工具": (
        "tool", "tools", "app", "apps", "launch", "introducing", "new feature",
        "now available", "available", "extension", "plugin", "release", "update",
    ),
    "AI赚钱/商业化": (
        "make money", "monetize", "monetization", "income", "side hustle",
        "creator", "small business", "business", "sell", "revenue", "customers",
    ),
    "普通人可用": (
        "ordinary users", "everyone", "anyone", "beginner", "beginners",
        "you can", "users can", "try", "use", "help you",
    ),
    "AI办公": (
        "office", "productivity", "work", "workflow", "workflows", "meeting",
        "email", "document", "docs", "sheets", "slides", "presentation",
        "workspace", "notion", "copilot",
    ),
    "AI设计/创作": (
        "design", "image", "video", "music", "creative", "creator", "figma",
        "canva", "visual", "generate images", "editing",
    ),
    "AI Prompt": (
        "prompt", "prompts", "prompting", "prompt engineering", "system prompt",
        "instructions", "custom instructions",
    ),
    "AI编程": (
        "coding", "code", "developer", "developers", "github", "copilot",
        "codex", "cli", "terminal",
    ),
}


@dataclass(frozen=True)
class NewsItem:
    item_id: str
    source: str
    title: str
    summary: str
    published_at: str
    url: str
    score: int
    reasons: list[str]
    kind: str = "rss"
    article_body: str = ""
    doc_url: str = ""
    fetch_status: str = ""
    original_url: str = ""
    author_follow_status: str = "未识别"
    doc_body: str = ""


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required environment variable: {name}")
    return value


def request_bytes(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> bytes:
    body = None
    request_headers = {"User-Agent": USER_AGENT}
    if headers:
        request_headers.update(headers)
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=body, method=method, headers=request_headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        detail = re.sub(r"\s+", " ", detail).strip()
        detail = truncate(detail, 300)
        raise RuntimeError(f"HTTP {exc.code} from {url}: {detail}") from exc


def request_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    raw = request_bytes(url, method=method, headers=headers, payload=payload, timeout=timeout)
    text = raw.decode("utf-8", errors="replace")
    return json.loads(text) if text else {}


def webbridge_command(
    action: str,
    args: dict[str, Any] | None = None,
    *,
    session: str | None = None,
    timeout: int = 45,
) -> dict[str, Any]:
    command_url = os.environ.get("WEBBRIDGE_URL", DEFAULT_WEBBRIDGE_URL).strip() or DEFAULT_WEBBRIDGE_URL
    payload = {
        "action": action,
        "args": args or {},
        "session": session or os.environ.get("WEBBRIDGE_SESSION", DEFAULT_WEBBRIDGE_SESSION),
    }
    result = request_json(command_url, method="POST", payload=payload, timeout=timeout)
    if "data" in result and isinstance(result.get("data"), dict):
        if result.get("ok") is False:
            detail = result.get("error") or result.get("message") or result
            raise RuntimeError(f"Kimi WebBridge {action} failed: {detail}")
        result = result["data"]
    if result.get("success") is False:
        detail = result.get("error") or result.get("message") or result
        raise RuntimeError(f"Kimi WebBridge {action} failed: {detail}")
    return result


def ensure_webbridge_ready() -> None:
    try:
        webbridge_command("list_tabs", timeout=10)
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "Kimi WebBridge daemon is not reachable. Start it with "
            "~/.kimi-webbridge/bin/kimi-webbridge start"
        ) from exc
    except RuntimeError as exc:
        if "tab was closed" in str(exc):
            return
        raise


def init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS seen_items (
            item_id TEXT PRIMARY KEY,
            first_seen_at TEXT NOT NULL,
            score INTEGER NOT NULL,
            source TEXT NOT NULL
        )
        """
    )
    return conn


def seen_item_ids(conn: sqlite3.Connection, item_ids: list[str]) -> set[str]:
    if not item_ids:
        return set()
    placeholders = ",".join("?" for _ in item_ids)
    rows = conn.execute(
        f"SELECT item_id FROM seen_items WHERE item_id IN ({placeholders})",
        item_ids,
    ).fetchall()
    return {row[0] for row in rows}


def mark_seen(conn: sqlite3.Connection, items: list[NewsItem]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    conn.executemany(
        "INSERT OR IGNORE INTO seen_items(item_id, first_seen_at, score, source) VALUES (?, ?, ?, ?)",
        [(item.item_id, now, item.score, item.source) for item in items],
    )
    conn.commit()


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
    return value[: limit - 1].rstrip() + "..."


def stable_id(source: str, url: str, title: str) -> str:
    raw = f"{source}|{url}|{title}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def parse_datetime(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        return value


def child_text(node: ET.Element, names: tuple[str, ...]) -> str:
    for child in list(node):
        tag = child.tag.rsplit("}", 1)[-1].lower()
        if tag in names:
            return "".join(child.itertext()).strip()
    return ""


def child_attr(node: ET.Element, name: str, attr: str) -> str:
    for child in list(node):
        tag = child.tag.rsplit("}", 1)[-1].lower()
        if tag == name and child.attrib.get(attr):
            return child.attrib[attr].strip()
    return ""


def feed_title(root: ET.Element, feed_url: str) -> str:
    channel = next((child for child in list(root) if child.tag.rsplit("}", 1)[-1].lower() == "channel"), root)
    title = child_text(channel, ("title",))
    if title:
        return strip_html(title)
    host = urllib.parse.urlparse(feed_url).netloc
    return host.replace("www.", "")


def parse_feed(feed_url: str, raw_xml: bytes, max_results: int) -> list[NewsItem]:
    root = ET.fromstring(raw_xml)
    source = feed_title(root, feed_url)
    root_name = root.tag.rsplit("}", 1)[-1].lower()

    if root_name == "rss":
        channel = next((child for child in list(root) if child.tag.rsplit("}", 1)[-1].lower() == "channel"), root)
        entries = [child for child in list(channel) if child.tag.rsplit("}", 1)[-1].lower() == "item"]
    else:
        entries = [child for child in list(root) if child.tag.rsplit("}", 1)[-1].lower() == "entry"]

    items: list[NewsItem] = []
    for entry in entries[:max_results]:
        title = strip_html(child_text(entry, ("title",)))
        summary = strip_html(child_text(entry, ("description", "summary", "content", "encoded")))
        link = child_text(entry, ("link",)) or child_attr(entry, "link", "href")
        guid = child_text(entry, ("guid", "id")) or link or title
        published = parse_datetime(child_text(entry, ("pubdate", "published", "updated", "date")))
        if not title or not link:
            continue
        items.append(
            NewsItem(
                item_id=stable_id(source, guid, title),
                source=source,
                title=title,
                summary=truncate(summary, 260),
                published_at=published,
                url=link,
                score=0,
                reasons=["原始顺序"],
            )
        )
    return items


def load_feed_urls() -> list[str]:
    configured = os.environ.get("RSS_FEEDS", "").strip()
    if not configured:
        return DEFAULT_RSS_FEEDS
    if configured.startswith("["):
        parsed = json.loads(configured)
        return [str(item).strip() for item in parsed if str(item).strip()]
    parts = re.split(r"[\n|,]+", configured)
    return [part.strip() for part in parts if part.strip()]


def fetch_rss_items(feed_urls: list[str], max_results: int) -> tuple[list[NewsItem], list[str]]:
    items: list[NewsItem] = []
    errors: list[str] = []
    for feed_url in feed_urls:
        try:
            raw = request_bytes(feed_url)
            items.extend(parse_feed(feed_url, raw, max_results))
        except Exception as exc:
            errors.append(f"{feed_url}: {exc}")
    return items, errors


def score_practical_item(title: str, summary: str, source: str) -> tuple[int, list[str]]:
    text = f"{title} {summary}".lower()
    score = 0
    reasons: list[str] = []

    if AI_RELEVANCE_PATTERN.search(text) or any(name in source.lower() for name in ("openai", "anthropic", "google", "microsoft", "meta", "hugging", "perplexity")):
        score += 18
        reasons.append("AI相关")

    for keyword, weight in PRACTICAL_KEYWORDS.items():
        if contains_keyword(text, keyword):
            score += weight
            reasons.append(keyword)

    for keyword, weight in LOWER_PRIORITY_KEYWORDS.items():
        if contains_keyword(text, keyword):
            score += weight
            reasons.append(f"降权:{keyword}")

    if re.search(r"\b(you can|users can|available to|try|use|create|build|help you|get started)\b", text):
        score += 12
        reasons.append("可直接使用")
    pricing_text = text.replace("encoder-free", "encoder free")
    if re.search(r"\b(price|pricing|free tier|free plan|paid|plan|subscription)\b", pricing_text):
        score += 10
        reasons.append("价格/套餐相关")
    if re.search(r"\b(work|school|study|write|search|code|meeting|email|presentation|document)\b", text):
        score += 10
        reasons.append("日常场景")
    if re.search(r"\b(enterprise|partner|partnership|aws|oracle|cloud commitment|procurement)\b", text):
        score -= 12
        reasons.append("偏企业/云服务")
    topic_labels = classify_item_text(text)
    if topic_labels:
        score += min(20, len(topic_labels) * 6)
        reasons.extend(topic_labels)
    if len(strip_html(summary)) < 50:
        score -= 4
        reasons.append("摘要较短")

    return max(score, 0), list(dict.fromkeys(reasons))[:8]


def contains_keyword(text: str, keyword: str) -> bool:
    if re.fullmatch(r"[a-z0-9]+", keyword):
        return re.search(rf"\b{re.escape(keyword)}\b", text) is not None
    return keyword in text


def classify_item_text(text: str) -> list[str]:
    labels: list[str] = []
    for label, keywords in TOPIC_KEYWORDS.items():
        if any(contains_keyword(text, keyword) for keyword in keywords):
            labels.append(label)
    return labels


def fetch_recent_tweets(bearer_token: str, query: str, max_results: int) -> dict[str, Any]:
    params = {
        "query": query,
        "max_results": str(max(10, min(max_results, 100))),
        "sort_order": "recency",
        "tweet.fields": "created_at,author_id,public_metrics,lang,entities,context_annotations",
        "expansions": "author_id",
        "user.fields": "username,name,verified,verified_type,public_metrics",
    }
    url = f"{X_SEARCH_URL}?{urllib.parse.urlencode(params)}"
    return request_json(url, headers={"Authorization": f"Bearer {bearer_token}"})


def score_x_tweet(tweet: dict[str, Any], author: dict[str, Any]) -> tuple[int, list[str]]:
    text = strip_html(tweet.get("text", ""))
    score, reasons = score_practical_item(text, "", author.get("name", "X"))
    metrics = tweet.get("public_metrics", {}) or {}
    likes = int(metrics.get("like_count", 0) or 0)
    retweets = int(metrics.get("retweet_count", 0) or 0)
    engagement_score = min(20, likes // 30 + retweets // 10)
    if engagement_score:
        score += engagement_score
        reasons.append(f"互动+{engagement_score}")
    return score, reasons[:8]


def build_x_items(payload: dict[str, Any]) -> list[NewsItem]:
    users = {user["id"]: user for user in payload.get("includes", {}).get("users", []) if user.get("id")}
    items: list[NewsItem] = []
    for tweet in payload.get("data", []) or []:
        author = users.get(tweet.get("author_id"), {})
        username = author.get("username", "unknown")
        tweet_id = tweet["id"]
        text = strip_html(tweet.get("text", ""))
        items.append(
            NewsItem(
                item_id=stable_id("X", tweet_id, text),
                source=f"X / @{username}",
                title=truncate(text, 90),
                summary="",
                published_at=tweet.get("created_at", ""),
                url=f"https://x.com/{username}/status/{tweet_id}",
                score=0,
                reasons=["原始顺序"],
                kind="x",
            )
        )
    return items


def collect_webbridge_x_posts(limit: int) -> list[dict[str, str]]:
    ensure_webbridge_ready()
    timeline_url = os.environ.get("WEBBRIDGE_X_URL", DEFAULT_WEBBRIDGE_X_URL).strip() or DEFAULT_WEBBRIDGE_X_URL
    session = webbridge_run_session()
    min_text_chars = int(os.environ.get("WEBBRIDGE_X_MIN_TEXT_CHARS", str(DEFAULT_WEBBRIDGE_X_MIN_TEXT_CHARS)))
    max_scrolls = int(os.environ.get("WEBBRIDGE_X_MAX_SCROLLS", str(DEFAULT_WEBBRIDGE_X_MAX_SCROLLS)))
    refresh_attempts = int(os.environ.get("WEBBRIDGE_X_REFRESH_ATTEMPTS", str(DEFAULT_WEBBRIDGE_X_REFRESH_ATTEMPTS)))
    require_article_body = os.environ.get("WEBBRIDGE_REQUIRE_ARTICLE_BODY", "1").strip() != "0"
    webbridge_command(
        "navigate",
        {"url": timeline_url, "newTab": True, "group_title": "X 首页摘要"},
        session=session,
        timeout=45,
    )

    posts: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for refresh_index in range(refresh_attempts + 1):
        stagnant_rounds = 0
        last_count = len(posts)
        for _ in range(max_scrolls):
            time.sleep(2)
            extracted = extract_webbridge_x_visible_posts(session)
            for post in extracted:
                if not isinstance(post, dict):
                    continue
                url = str(post.get("url", "")).strip()
                text = strip_html(str(post.get("text", "")))
                has_video = bool(post.get("has_video"))
                article = extract_x_article_card(post)
                long_post = extract_x_long_post(post, min_text_chars)
                content = article or long_post
                article_key = content.get("article_status_url") or url
                if not url or not content or (has_video and not article) or article_key in seen_urls:
                    continue
                seen_urls.add(article_key)
                article_page_url = content.get("article_page_url") or content.get("article_status_url") or normalize_x_url(url)
                item = {
                    "author": strip_html(str(post.get("author", ""))),
                    "handle": strip_html(str(post.get("handle", ""))),
                    "text": text,
                    "url": normalize_x_url(url),
                    "article_url": article_page_url,
                    "status_url": normalize_x_url(url),
                    "article_title": content.get("title", ""),
                    "article_text": content.get("text", ""),
                    "article_body": "",
                    "fetch_status": "使用X卡片文本",
                    "author_follow_status": "未识别",
                    "content_kind": content.get("kind", "article"),
                    "published_at": strip_html(str(post.get("published_at", ""))),
                }
                if os.environ.get("WEBBRIDGE_FETCH_ARTICLES", "1").strip() != "0":
                    enrich_webbridge_post_from_visible_card(item, session, min_text_chars)
                if require_article_body and not has_full_article_body(item, min_text_chars):
                    continue
                posts.append(item)
                if len(posts) >= limit:
                    return enrich_webbridge_articles(posts[:limit], session, min_text_chars)

            stagnant_rounds = stagnant_rounds + 1 if len(posts) == last_count else 0
            last_count = len(posts)
            scroll_page_down(session)
            if stagnant_rounds >= 8:
                break

        if len(posts) >= limit or refresh_index >= refresh_attempts:
            break
        webbridge_command(
            "navigate",
            {"url": timeline_url, "newTab": False},
            session=session,
            timeout=45,
        )
    return enrich_webbridge_articles(posts[:limit], session, min_text_chars)


def has_full_article_body(post: dict[str, str], min_text_chars: int) -> bool:
    body = strip_html(str(post.get("article_body", "")))
    return bool(body and len(body) >= min_text_chars and post.get("fetch_status") == "成功")


def enrich_webbridge_articles(posts: list[dict[str, str]], session: str, min_text_chars: int) -> list[dict[str, str]]:
    if os.environ.get("WEBBRIDGE_FETCH_ARTICLES", "1").strip() == "0":
        return posts
    for post in posts:
        if post.get("article_body") or post.get("fetch_status") == "详情页打开失败":
            continue
        article_url = post.get("article_url", "")
        if not article_url:
            continue
        article = read_webbridge_article(article_url, session, min_text_chars)
        if not article:
            continue
        post["article_title"] = article.get("title") or post.get("article_title", "")
        post["article_body"] = article.get("text", "")
        post["article_url"] = article.get("url") or article_url
        post["author_follow_status"] = normalize_author_follow_status(article.get("author_follow_status", ""))
        post["fetch_status"] = "成功"
    return posts


def enrich_webbridge_post_from_visible_card(post: dict[str, str], session: str, min_text_chars: int) -> None:
    article_url = post.get("article_url", "")
    status_url = article_url if is_x_status_url(article_url) else post.get("status_url") or post.get("url") or article_url
    if not is_x_status_url(status_url):
        return
    article = read_x_status_from_visible_card(status_url, session, min_text_chars)
    if not article:
        post["fetch_status"] = "详情页打开失败"
        return
    post["article_title"] = article.get("title") or post.get("article_title", "")
    post["article_body"] = article.get("text", "")
    post["article_url"] = article.get("url") or status_url
    post["author_follow_status"] = normalize_author_follow_status(article.get("author_follow_status", ""))
    post["fetch_status"] = "成功"


def read_x_status_from_visible_card(status_url: str, session: str, min_text_chars: int) -> dict[str, str] | None:
    status_id = x_status_id(status_url)
    if not status_id:
        return None
    try:
        result = webbridge_command(
            "evaluate",
            {"code": WEBBRIDGE_X_CLICK_VISIBLE_STATUS_JS.replace("__STATUS_ID__", status_id)},
            session=session,
            timeout=30,
        )
        value = result.get("value")
        clicked = {}
        if isinstance(value, str):
            try:
                clicked = json.loads(value)
            except json.JSONDecodeError:
                clicked = {}
        elif isinstance(value, dict):
            clicked = value
        if not clicked.get("clicked"):
            return None
        time.sleep(5)
        if not webbridge_current_url_matches_status(session, status_url):
            return None
        webbridge_command(
            "evaluate",
            {"code": WEBBRIDGE_X_STATUS_EXPAND_JS},
            session=session,
            timeout=30,
        )
        time.sleep(1)
        result = webbridge_command(
            "evaluate",
            {"code": WEBBRIDGE_X_STATUS_EXTRACT_JS},
            session=session,
            timeout=45,
        )
        value = result.get("value")
        article = json.loads(value) if isinstance(value, str) else value if isinstance(value, dict) else {}
        title = strip_html(str(article.get("title", "")))
        text = strip_html_preserve_lines(str(article.get("text", "")))
        resolved_url = str(article.get("url", "")).strip() or status_url
        author_follow_status = normalize_author_follow_status(article.get("author_follow_status", ""))
        if not webbridge_url_matches_status(resolved_url, status_url):
            return None
        if text_char_count(text) < min_text_chars:
            return None
        nested = read_nested_x_article_from_current_status(
            resolved_url,
            session,
            min_text_chars,
            text_char_count(text),
        )
        if nested:
            return nested
        return {"title": title, "text": text, "url": resolved_url, "author_follow_status": author_follow_status}
    except Exception:
        return None
    finally:
        try:
            webbridge_command(
                "evaluate",
                {"code": "history.back(); 'ok';"},
                session=session,
                timeout=15,
            )
            time.sleep(2)
        except Exception:
            try:
                webbridge_command(
                    "navigate",
                    {"url": os.environ.get("WEBBRIDGE_X_URL", DEFAULT_WEBBRIDGE_X_URL), "newTab": False},
                    session=session,
                    timeout=45,
                )
                time.sleep(2)
            except Exception:
                pass


def read_nested_x_article_from_current_status(
    parent_url: str,
    session: str,
    min_text_chars: int,
    current_chars: int,
) -> dict[str, str] | None:
    try:
        result = webbridge_command(
            "evaluate",
            {"code": WEBBRIDGE_X_CLICK_NESTED_ARTICLE_CARD_JS},
            session=session,
            timeout=30,
        )
        value = result.get("value")
        clicked = json.loads(value) if isinstance(value, str) else value if isinstance(value, dict) else {}
        if not clicked.get("clicked"):
            return None
        time.sleep(6)
        current_url = str(
            webbridge_command("evaluate", {"code": "location.href"}, session=session, timeout=15).get("value", "")
        )
        if not is_x_status_url(current_url) or webbridge_url_matches_status(current_url, parent_url):
            return None
        webbridge_command(
            "evaluate",
            {"code": WEBBRIDGE_X_STATUS_EXPAND_JS},
            session=session,
            timeout=30,
        )
        time.sleep(1)
        result = webbridge_command(
            "evaluate",
            {"code": WEBBRIDGE_X_STATUS_EXTRACT_JS},
            session=session,
            timeout=45,
        )
        value = result.get("value")
        article = json.loads(value) if isinstance(value, str) else value if isinstance(value, dict) else {}
        title = strip_html(str(article.get("title", "")))
        text = strip_html_preserve_lines(str(article.get("text", "")))
        resolved_url = str(article.get("url", "")).strip() or current_url
        author_follow_status = normalize_author_follow_status(article.get("author_follow_status", ""))
        text_chars = text_char_count(text)
        if not webbridge_url_matches_status(resolved_url, current_url):
            return None
        if text_chars < min_text_chars or text_chars <= current_chars + 200:
            return None
        return {"title": title, "text": text, "url": resolved_url, "author_follow_status": author_follow_status}
    except Exception:
        return None
    finally:
        try:
            webbridge_command("evaluate", {"code": "history.back(); 'ok';"}, session=session, timeout=15)
            time.sleep(1)
        except Exception:
            pass


def webbridge_run_session() -> str:
    base = os.environ.get("WEBBRIDGE_SESSION", DEFAULT_WEBBRIDGE_SESSION).strip() or DEFAULT_WEBBRIDGE_SESSION
    if os.environ.get("WEBBRIDGE_REUSE_SESSION", "").strip() == "1":
        return base
    suffix = datetime.now().strftime("%Y%m%d%H%M%S")
    return f"{base}-{suffix}"


def extract_webbridge_x_visible_posts(session: str) -> list[Any]:
    result = webbridge_command(
        "evaluate",
        {"code": WEBBRIDGE_X_EXTRACT_JS},
        session=session,
        timeout=45,
    )
    value = result.get("value")
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        return parsed if isinstance(parsed, list) else []
    return value if isinstance(value, list) else []


def scroll_page_down(session: str) -> None:
    webbridge_command(
        "evaluate",
        {"code": "window.scrollBy(0, Math.max(900, Math.floor(window.innerHeight * 0.95))); 'ok';"},
        session=session,
        timeout=20,
    )


def extract_x_article_card(post: dict[str, Any]) -> dict[str, str]:
    article_text = strip_html(str(post.get("article_text", "")))
    if not article_text:
        visible = strip_html(str(post.get("full_visible_text", "")))
        article_text = text_after_article_marker(visible)
    if not article_text:
        return {}
    title = strip_html(str(post.get("article_title", "")))
    if not title:
        title = truncate(article_text, 80)
    return {
        "title": title,
        "text": article_text,
        "article_status_url": normalize_x_url(str(post.get("article_status_url", "")).strip()),
        "article_page_url": normalize_x_url(str(post.get("article_url", "")).strip()),
        "kind": "article",
    }


def extract_x_long_post(post: dict[str, Any], min_text_chars: int) -> dict[str, str]:
    text = strip_html(str(post.get("text", "")))
    if text_char_count(text) < min_text_chars:
        return {}
    title = truncate(text, 80)
    return {
        "title": title,
        "text": text,
        "article_status_url": normalize_x_url(str(post.get("url", "")).strip()),
        "kind": "long-post",
    }


def text_after_article_marker(value: str) -> str:
    value = strip_html(value)
    match = re.search(r"\bArticle\b\s+(.+)", value)
    if not match:
        return ""
    text = match.group(1).strip()
    text = re.sub(r"(\s+(?:\d+|[\d.]+[KMW])){2,8}$", "", text)
    return text.strip()


def debug_webbridge_x_candidates() -> int:
    session = os.environ.get("WEBBRIDGE_SESSION", DEFAULT_WEBBRIDGE_SESSION).strip() or DEFAULT_WEBBRIDGE_SESSION
    try:
        webbridge_command(
            "find_tab",
            {"url": os.environ.get("WEBBRIDGE_X_URL", DEFAULT_WEBBRIDGE_X_URL), "active": True},
            session=session,
            timeout=15,
        )
    except Exception as exc:
        raise RuntimeError(
            "No active X home tab was found. Please open https://x.com/home in the browser, "
            "make it the active tab, then run the debug command again."
        ) from exc
    result = webbridge_command(
        "evaluate",
        {"code": WEBBRIDGE_X_DEBUG_JS},
        session=session,
        timeout=45,
    )
    value = result.get("value")
    if isinstance(value, str):
        print(value)
    else:
        print(json.dumps(value, ensure_ascii=False, indent=2))
    return 0


def debug_webbridge_x_status(url: str) -> int:
    ensure_webbridge_ready()
    session = webbridge_run_session()
    min_text_chars = int(os.environ.get("WEBBRIDGE_X_MIN_TEXT_CHARS", str(DEFAULT_WEBBRIDGE_X_MIN_TEXT_CHARS)))
    webbridge_command(
        "navigate",
        {"url": url, "newTab": True, "group_title": "X正文抓取调试"},
        session=session,
        timeout=45,
    )
    time.sleep(6)
    article = read_webbridge_article(url, session, min_text_chars)
    print(json.dumps(article or {}, ensure_ascii=False, indent=2))
    return 0


def read_webbridge_article(article_url: str, session: str, min_text_chars: int) -> dict[str, str] | None:
    if not article_url:
        return None
    read_urls = [article_url]
    if is_x_status_url(article_url):
        parsed = urllib.parse.urlparse(normalize_x_url(article_url))
        twitter_url = urllib.parse.urlunparse(parsed._replace(netloc="twitter.com"))
        read_urls.append(twitter_url)
    read_urls = list(dict.fromkeys(url for url in read_urls if url))
    try:
        for index, read_url in enumerate(read_urls):
            webbridge_command(
                "navigate",
                {"url": read_url, "newTab": index == 0},
                session=session,
                timeout=45,
            )
            time.sleep(6)
            if is_x_status_url(read_url):
                if not webbridge_current_url_matches_status(session, article_url):
                    continue
                webbridge_command(
                    "evaluate",
                    {"code": WEBBRIDGE_X_STATUS_EXPAND_JS},
                    session=session,
                    timeout=30,
                )
                time.sleep(1)
            result = webbridge_command(
                "evaluate",
                {"code": WEBBRIDGE_X_STATUS_EXTRACT_JS if is_x_status_url(read_url) else WEBBRIDGE_ARTICLE_EXTRACT_JS},
                session=session,
                timeout=45,
            )
            value = result.get("value")
            if isinstance(value, str):
                article = json.loads(value)
            elif isinstance(value, dict):
                article = value
            else:
                article = {}
            title = strip_html(str(article.get("title", "")))
            text = strip_html_preserve_lines(str(article.get("text", "")))
            resolved_url = str(article.get("url", "")).strip() or read_url
            author_follow_status = normalize_author_follow_status(article.get("author_follow_status", ""))
            if is_x_status_url(read_url) and not webbridge_url_matches_status(resolved_url, article_url):
                continue
            if text_char_count(text) < min_text_chars:
                continue
            nested = read_nested_x_article_from_current_status(
                resolved_url,
                session,
                min_text_chars,
                text_char_count(text),
            ) if is_x_status_url(read_url) else None
            if nested:
                return nested
            return {"title": title, "text": text, "url": resolved_url, "author_follow_status": author_follow_status}
        return None
    except Exception:
        return None
    finally:
        restored = False
        try:
            webbridge_command("close_tab", {}, session=session, timeout=15)
        except Exception:
            pass
        try:
            webbridge_command(
                "find_tab",
                {"url": os.environ.get("WEBBRIDGE_X_URL", DEFAULT_WEBBRIDGE_X_URL), "active": False},
                session=session,
                timeout=15,
            )
            restored = True
        except Exception:
            pass
        if not restored:
            try:
                webbridge_command(
                    "navigate",
                    {"url": os.environ.get("WEBBRIDGE_X_URL", DEFAULT_WEBBRIDGE_X_URL), "newTab": True},
                    session=session,
                    timeout=45,
                )
            except Exception:
                pass


WEBBRIDGE_X_EXTRACT_JS = r"""
(() => {
  const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const textLength = (value) => clean(value).replace(/\s/g, '').length;
  const hasVideo = (article) => {
    if (article.querySelector('video')) return true;
    if (article.querySelector('[data-testid="videoPlayer"], [data-testid="previewInterstitial"]')) return true;
    return [...article.querySelectorAll('[aria-label], [role="button"], a')]
      .some((node) => /video|play video|播放视频|播放/.test((node.getAttribute('aria-label') || node.textContent || '').toLowerCase()));
  };
  const statusHref = (article) => {
    const links = [...article.querySelectorAll('a[href*="/status/"]')];
    const link = links.find((item) => {
      const href = item.getAttribute('href') || '';
      return /\/status\/\d+/.test(href)
        && !href.includes('/analytics')
        && !href.includes('/photo/')
        && !href.includes('/quotes')
        && !href.includes('/retweets')
        && !href.includes('/likes');
    });
    return link ? link.href : '';
  };
  const statusLinks = (article) => [...article.querySelectorAll('a[href*="/status/"]')]
    .map((item) => item.href)
    .filter((href) => /\/status\/\d+/.test(href)
      && !href.includes('/analytics')
      && !href.includes('/photo/')
      && !href.includes('/quotes')
      && !href.includes('/retweets')
      && !href.includes('/likes'));
  const afterArticle = (text) => {
    const marker = ' Article ';
    const index = text.indexOf(marker);
    if (index < 0) return '';
    return text.slice(index + marker.length).trim();
  };
  const isArticleLink = (url) => {
    try {
      const parsed = new URL(url, location.href);
      const host = parsed.hostname.replace(/^www\./, '');
      const path = parsed.pathname;
      if (/\/status\/\d+/.test(path)) return false;
      if (host === 'x.com' || host === 'twitter.com') {
        return path.startsWith('/i/article') || path.includes('/articles/');
      }
      if (host === 't.co') return true;
      return !['pic.x.com'].includes(host);
    } catch {
      return false;
    }
  };
  const articleLink = (article) => {
    const links = [...article.querySelectorAll('a[href]')]
      .map((item) => ({
        href: item.href,
        text: clean(item.innerText || item.textContent || ''),
      }))
      .filter((item) => isArticleLink(item.href));
    const withText = links.find((item) => item.text && item.text.length > 8);
    return withText || links[0] || {href: '', text: ''};
  };
  const readAuthor = (article) => {
    const userLink = [...article.querySelectorAll('a[href^="/"], a[href^="https://x.com/"]')]
      .find((item) => {
        const href = item.getAttribute('href') || '';
        return href && !href.includes('/status/') && !href.includes('/i/') && !href.includes('/hashtag/');
      });
    const handleNode = [...article.querySelectorAll('[dir="ltr"]')]
      .find((item) => /^@[\w_]+$/.test(clean(item.textContent)));
    return {
      author: clean(userLink ? userLink.textContent : ''),
      handle: clean(handleNode ? handleNode.textContent : ''),
    };
  };
  return JSON.stringify([...document.querySelectorAll('article[data-testid="tweet"]')]
    .map((article) => {
      const textNodes = [...article.querySelectorAll('[data-testid="tweetText"]')];
      const text = clean(textNodes.map((node) => node.innerText || node.textContent || '').join('\n'));
      const timeNode = article.querySelector('time');
      const author = readAuthor(article);
      const attachedArticle = articleLink(article);
      const visible = clean(article.innerText || article.textContent || '');
      const status_urls = statusLinks(article);
      const article_text = afterArticle(visible);
      return {
        ...author,
        text,
        full_visible_text: visible,
        article_text,
        article_status_url: status_urls.find((href) => href !== statusHref(article)) || '',
        text_chars: textLength(text),
        has_video: hasVideo(article),
        url: statusHref(article),
        article_url: attachedArticle.href,
        article_title: attachedArticle.text || article_text.split(/[。.!?！？]/)[0] || '',
        published_at: timeNode ? (timeNode.getAttribute('datetime') || clean(timeNode.textContent)) : '',
      };
    })
    .filter((post) => post.url && (post.text || post.article_url || post.article_text)));
})()
"""


WEBBRIDGE_ARTICLE_EXTRACT_JS = r"""
(() => {
  const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const badSelector = 'script,style,noscript,svg,canvas,iframe,nav,header,footer,aside,form,button,video,audio';
  const candidates = [...document.querySelectorAll('article, main, [role="main"], .article, .post, .entry-content')]
    .filter((node) => clean(node.innerText || node.textContent).length > 100);
  const root = candidates
    .sort((a, b) => clean(b.innerText || b.textContent).length - clean(a.innerText || a.textContent).length)[0]
    || document.body;
  const clone = root.cloneNode(true);
  clone.querySelectorAll(badSelector).forEach((node) => node.remove());
  const paragraphs = [...clone.querySelectorAll('h1,h2,h3,p,li,blockquote')]
    .map((node) => clean(node.innerText || node.textContent || ''))
    .filter((text) => text.length > 20);
  const text = paragraphs.length ? paragraphs.join('\n') : clean(clone.innerText || clone.textContent || '');
  const canonical = document.querySelector('link[rel="canonical"]')?.href || location.href;
  const title = clean(document.querySelector('meta[property="og:title"]')?.content || document.title || '');
  return JSON.stringify({title, text, url: canonical});
})()
"""


WEBBRIDGE_X_STATUS_EXPAND_JS = r"""
(() => {
  const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const statusId = (() => {
    const match = location.pathname.match(/(?:\/status\/|\/i\/web\/status\/)(\d+)/);
    return match ? match[1] : '';
  })();
  const articles = [...document.querySelectorAll('article[data-testid="tweet"]')];
  const article = articles.find((node) => statusId && [...node.querySelectorAll('a[href*="/status/"]')]
    .some((item) => (item.href || '').includes(`/status/${statusId}`))) || articles[0] || document.body;
  const buttons = [...article.querySelectorAll('[role="button"], button, span')]
    .filter((node) => /^show more$|^显示更多$|^查看更多$|^展开$/.test(clean(node.innerText || node.textContent || '').toLowerCase()));
  buttons.slice(0, 8).forEach((node) => {
    try { node.click(); } catch {}
  });
  return JSON.stringify({clicked: buttons.length, href: location.href});
})()
"""


WEBBRIDGE_X_CLICK_VISIBLE_STATUS_JS = r"""
(() => {
  const statusId = "__STATUS_ID__";
  const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const articles = [...document.querySelectorAll('article[data-testid="tweet"]')];
  for (const article of articles) {
    const links = [...article.querySelectorAll('a[href*="/status/"]')]
      .filter((item) => {
        const href = item.href || '';
        return href.includes(`/status/${statusId}`) && !href.includes('/analytics') && !href.includes('/photo/');
      });
    const link = links.find((item) => item.querySelector('time')) || links[0];
    if (link) {
      link.click();
      return JSON.stringify({clicked: true, href: link.href, text: clean(article.innerText || article.textContent || '').slice(0, 240)});
    }
  }
  return JSON.stringify({clicked: false, href: location.href});
})()
"""


WEBBRIDGE_X_CLICK_NESTED_ARTICLE_CARD_JS = r"""
(() => {
  const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const statusId = (() => {
    const match = location.pathname.match(/(?:\/status\/|\/i\/web\/status\/)(\d+)/);
    return match ? match[1] : '';
  })();
  const articles = [...document.querySelectorAll('article[data-testid="tweet"]')];
  const article = articles.find((node) => statusId && [...node.querySelectorAll('a[href*="/status/"]')]
    .some((item) => (item.href || '').includes(`/status/${statusId}`))) || articles[0];
  if (!article) return JSON.stringify({clicked: false, reason: 'no article'});
  const nodes = [...article.querySelectorAll('*')]
    .map((node) => ({node, text: clean(node.innerText || node.textContent || '')}))
    .filter((item) => /(^|\s)Article(\s|$)/i.test(item.text) && item.text.length > 80 && item.text.length < 900)
    .sort((a, b) => a.text.length - b.text.length);
  for (const item of nodes) {
    let clickNode = item.node;
    for (let depth = 0; clickNode && depth < 8; depth += 1, clickNode = clickNode.parentElement) {
      const rect = clickNode.getBoundingClientRect();
      if (rect.width > 120 && rect.height > 40) {
        clickNode.click();
        return JSON.stringify({
          clicked: true,
          text: item.text.slice(0, 360),
          tag: clickNode.tagName,
          role: clickNode.getAttribute('role') || '',
        });
      }
    }
  }
  return JSON.stringify({clicked: false, reason: 'no nested article card'});
})()
"""


WEBBRIDGE_X_STATUS_EXTRACT_JS = r"""
(() => {
  const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const cleanLine = (value) => (value || '').replace(/[\t\r\f\v ]+/g, ' ').trim();
  const statusId = (() => {
    const match = location.pathname.match(/(?:\/status\/|\/i\/web\/status\/)(\d+)/);
    return match ? match[1] : '';
  })();
  const statusUrlFor = (article) => {
    const link = [...article.querySelectorAll('a[href*="/status/"]')]
      .find((item) => (item.href || '').includes(`/status/${statusId}`));
    return link ? link.href : '';
  };
  const articles = [...document.querySelectorAll('article[data-testid="tweet"]')];
  const article = articles.find((node) => statusId && statusUrlFor(node)) || articles[0] || document.body;
  const authorHandle = clean([...article.querySelectorAll('[dir="ltr"]')]
    .map((node) => node.textContent || '')
    .find((value) => /^@[\w_]+$/.test(clean(value))) || '');
  const followStatusFromButton = (button) => {
    const label = clean(button.innerText || button.textContent || button.getAttribute('aria-label') || '');
    if (/^(Following|已关注)\b/i.test(label)) return '已关注';
    if (/^(Follow|关注)\b/i.test(label)) return '未关注';
    return '';
  };
  const statusFromTextNearHandle = (value) => {
    const text = clean(value);
    if (!authorHandle || !text.includes(authorHandle)) return '';
    const escapedHandle = authorHandle.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    if (new RegExp(`${escapedHandle}[^\\n]{0,160}\\bFollowing\\b`, 'i').test(text)) return '已关注';
    if (new RegExp(`${escapedHandle}[^\\n]{0,160}\\bFollow\\b`, 'i').test(text)) return '未关注';
    if (new RegExp(`\\bFollowing\\b[^\\n]{0,80}${escapedHandle}`, 'i').test(text)) return '已关注';
    if (new RegExp(`\\bFollow\\b[^\\n]{0,80}${escapedHandle}`, 'i').test(text)) return '未关注';
    return '';
  };
  const author_follow_status = (() => {
    const buttons = [...document.querySelectorAll('button, [role="button"]')];
    const candidates = buttons
      .map((button) => {
        const status = followStatusFromButton(button);
        if (!status) return null;
        const aria = clean(button.getAttribute('aria-label') || '');
        const container = button.closest('article, aside, section, div') || button.parentElement || button;
        return {
          status,
          aria,
          label: clean(button.innerText || button.textContent || aria),
          text: clean(container.innerText || container.textContent || '')
        };
      })
      .filter(Boolean);
    const authorCandidate = candidates.find((item) => authorHandle && (item.aria.includes(authorHandle) || item.label.includes(authorHandle) || item.text.includes(authorHandle)));
    if (authorCandidate) return authorCandidate.status;
    const relevantHeading = [...document.querySelectorAll('span, div, h1, h2, h3')]
      .find((node) => /^(Relevant people|相关用户|相关的人)$/i.test(clean(node.innerText || node.textContent || '')));
    if (relevantHeading) {
      const relevantContainer = relevantHeading.closest('aside, section, div') || relevantHeading.parentElement;
      const relevantText = clean(relevantContainer ? (relevantContainer.innerText || relevantContainer.textContent || '') : '');
      const relevantStatus = statusFromTextNearHandle(relevantText);
      if (relevantStatus) return relevantStatus;
      const relevantCandidate = candidates.find((item) => relevantText && (relevantText.includes(item.aria) || relevantText.includes(item.label)));
      if (relevantCandidate) return relevantCandidate.status;
    }
    const bodyStatus = statusFromTextNearHandle(document.body.innerText || document.body.textContent || '');
    if (bodyStatus) return bodyStatus;
    return '未识别';
  })();
  const title = clean(document.querySelector('meta[property="og:title"]')?.content || document.title || '');
  const tweetText = clean([...article.querySelectorAll('[data-testid="tweetText"]')]
    .map((node) => node.innerText || node.textContent || '')
    .join('\n'));
  const rawLines = (article.innerText || article.textContent || '')
    .split(/\n+/)
    .map(cleanLine)
    .filter(Boolean)
  const isMetric = (line) => /^(\d+|[\d,.]+[KMW万]?|[\d,.]+)$/.test(line);
  const isNoise = (line) => (
    /^(@[\w_]+|·|Show more|显示更多|查看更多|Translate post|Post your reply|回复|Quote|Conversation|Article|See new posts)$/i.test(line)
    || /^(Views|likes|reposts|quotes|bookmarks|Made with AI)$/i.test(line)
  );
  const isStop = (line) => (
    /^Want to publish your own Article\?/i.test(line)
    || /^\d{1,2}:\d{2}\s*(AM|PM)\s*·/i.test(line)
    || /^(Relevant|相关用户|相关的人)$/i.test(line)
  );
  const firstHandle = rawLines.findIndex((line) => /^@[\w_]+$/.test(line));
  const startIndex = firstHandle >= 0 ? firstHandle + 1 : 0;
  const visibleLines = [];
  for (const line of rawLines.slice(startIndex)) {
    if (isStop(line)) break;
    if (isNoise(line)) continue;
    if (isMetric(line) && visibleLines.length <= 1) continue;
    visibleLines.push(line);
  }
  while (visibleLines.length && (isMetric(visibleLines[visibleLines.length - 1]) || isNoise(visibleLines[visibleLines.length - 1]))) {
    visibleLines.pop();
  }
  const visible = visibleLines.join('\n');
  const text = tweetText && !visible.includes(tweetText) ? [tweetText, visible].filter(Boolean).join('\n') : visible;
  const canonical = location.href;
  return JSON.stringify({title, text, url: canonical, author_follow_status});
})()
"""


WEBBRIDGE_X_DEBUG_JS = r"""
(() => {
  const clean = (value) => (value || '').replace(/\s+/g, ' ').trim();
  const readAuthor = (article) => {
    const handleNode = [...article.querySelectorAll('[dir="ltr"]')]
      .find((item) => /^@[\w_]+$/.test(clean(item.textContent)));
    const handle = clean(handleNode ? handleNode.textContent : '');
    const profileLinks = [...article.querySelectorAll('a[href^="/"], a[href^="https://x.com/"]')]
      .filter((item) => {
        const href = item.getAttribute('href') || '';
        return href && !href.includes('/status/') && !href.includes('/i/') && !href.includes('/hashtag/') && !href.includes('/analytics');
      });
    const nameLink = profileLinks.find((item) => clean(item.textContent) && clean(item.textContent) !== handle);
    return {
      name: clean(nameLink ? nameLink.textContent : ''),
      handle,
      profile_url: nameLink ? nameLink.href : (profileLinks[0] ? profileLinks[0].href : ''),
    };
  };
  const linksFor = (article) => [...article.querySelectorAll('a[href]')]
    .map((a) => ({
      href: a.href,
      text: clean(a.innerText || a.textContent || ''),
      aria: clean(a.getAttribute('aria-label') || ''),
    }))
    .filter((item, index, list) => item.href && list.findIndex((other) => other.href === item.href && other.text === item.text) === index);
  const hasVideo = (article) => Boolean(article.querySelector('video,[data-testid="videoPlayer"],[data-testid="previewInterstitial"]'));
  const statusHref = (article) => {
    const link = [...article.querySelectorAll('a[href*="/status/"]')]
      .find((item) => /\/status\/\d+/.test(item.getAttribute('href') || ''));
    return link ? link.href : '';
  };
  const cardText = (article) => [...article.querySelectorAll('[data-testid="card.wrapper"], [data-testid="tweetCard"], a[href^="https://t.co/"]')]
    .map((node) => clean(node.innerText || node.textContent || ''))
    .filter(Boolean);
  return JSON.stringify([...document.querySelectorAll('article[data-testid="tweet"]')]
    .map((article, index) => {
      const text = clean([...article.querySelectorAll('[data-testid="tweetText"]')]
        .map((node) => node.innerText || node.textContent || '')
        .join('\n'));
      const author = readAuthor(article);
      const timeNode = article.querySelector('time');
      return {
        index: index + 1,
        author_name: author.name,
        author_handle: author.handle,
        author_profile_url: author.profile_url,
        timestamp_text: timeNode ? clean(timeNode.textContent || '') : '',
        timestamp_datetime: timeNode ? (timeNode.getAttribute('datetime') || '') : '',
        status_url: statusHref(article),
        text,
        text_chars: text.replace(/\s/g, '').length,
        full_visible_text: clean(article.innerText || article.textContent || ''),
        has_video: hasVideo(article),
        photo_count: article.querySelectorAll('a[href*="/photo/"]').length,
        card_text: cardText(article),
        links: linksFor(article),
      };
    }), null, 2);
})()
"""


def text_char_count(value: str) -> int:
    return len(re.sub(r"\s+", "", strip_html(value)))


def normalize_x_url(url: str) -> str:
    if not url:
        return ""
    parsed = urllib.parse.urlparse(url)
    if not parsed.scheme:
        return urllib.parse.urljoin("https://x.com", url)
    if parsed.netloc in {"twitter.com", "www.twitter.com"}:
        return urllib.parse.urlunparse(parsed._replace(netloc="x.com"))
    return url


def x_status_id(url: str) -> str:
    parsed = urllib.parse.urlparse(normalize_x_url(url))
    match = re.search(r"/status/(\d+)", parsed.path)
    if match:
        return match.group(1)
    match = re.search(r"/i/web/status/(\d+)", parsed.path)
    return match.group(1) if match else ""


def normalize_author_follow_status(value: Any) -> str:
    text = strip_html(str(value or "")).lower()
    if text in {"已关注", "following"}:
        return "已关注"
    if text in {"未关注", "follow"}:
        return "未关注"
    return "未识别"


def is_x_status_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(normalize_x_url(url))
    host = parsed.netloc.replace("www.", "")
    return host == "x.com" and bool(x_status_id(url))


def x_web_status_url(url: str) -> str:
    status_id = x_status_id(url)
    if not status_id:
        return ""
    return f"https://x.com/i/web/status/{status_id}"


def webbridge_url_matches_status(candidate_url: str, expected_url: str) -> bool:
    expected_id = x_status_id(expected_url)
    return bool(expected_id and x_status_id(candidate_url) == expected_id)


def webbridge_current_url_matches_status(session: str, expected_url: str) -> bool:
    result = webbridge_command(
        "evaluate",
        {"code": "location.href"},
        session=session,
        timeout=15,
    )
    current = str(result.get("value", "")).strip()
    return webbridge_url_matches_status(current, expected_url)


def build_webbridge_x_items(limit: int) -> list[NewsItem]:
    posts = collect_webbridge_x_posts(limit)
    items: list[NewsItem] = []
    for post in posts:
        handle = post.get("handle") or "unknown"
        author = post.get("author") or handle
        article_title = post.get("article_title", "") or post.get("text", "")
        article_text = post.get("article_text", "")
        article_body = post.get("article_body", "")
        summary_source = article_body or article_text
        text = f"{article_title}\n{summary_source}".strip()
        summary, doc_body = process_article_with_ai(article_title or text, summary_source or text)
        items.append(
            NewsItem(
                item_id=stable_id("X-WebBridge-Article", post.get("article_url", ""), article_title),
                source=f"X 首页 / {author} {handle}".strip(),
                title=truncate(article_title or text, 110),
                summary=summary,
                published_at=post.get("published_at", ""),
                url=post.get("article_url", "") or post.get("url", ""),
                score=0,
                reasons=["全文抓取成功"],
                kind="x-webbridge",
                article_body=article_body or article_text or text,
                fetch_status=post.get("fetch_status", ""),
                original_url=post.get("article_url", "") or post.get("url", ""),
                author_follow_status=normalize_author_follow_status(post.get("author_follow_status", "")),
                doc_body=doc_body,
            )
        )
    return items


def process_article_with_ai(title: str, body: str) -> tuple[str, str]:
    fallback_summary = make_article_summary(body or title)
    fallback_doc_body = body or title
    if os.environ.get("MINIMAX_ENABLE", "1").strip() == "0":
        minimax_processor.log_event(
            "minimax_skipped",
            reason="disabled",
            title=title,
            input_chars=len(body or title),
            fallback_doc_chars=len(fallback_doc_body),
        )
        return fallback_summary, fallback_doc_body
    if not os.environ.get("MINIMAX_API_KEY", "").strip():
        minimax_processor.log_event(
            "minimax_skipped",
            reason="missing_api_key",
            title=title,
            input_chars=len(body or title),
            fallback_doc_chars=len(fallback_doc_body),
        )
        return fallback_summary, fallback_doc_body
    ai_payload = minimax_processor.process_article(title, body)
    if ai_payload.summary_error:
        print(f"MiniMax summary failed for {truncate(title, 80)}, using local summary fallback: {ai_payload.summary_error}", file=sys.stderr)
    if ai_payload.doc_body_error:
        print(f"MiniMax doc formatting failed for {truncate(title, 80)}, using original body fallback: {ai_payload.doc_body_error}", file=sys.stderr)
    summary = strip_html(ai_payload.summary).strip() or fallback_summary
    doc_body = strip_html_preserve_lines(ai_payload.doc_body).strip() or fallback_doc_body
    minimax_processor.log_event(
        "minimax_article_result",
        title=title,
        input_chars=len(body or title),
        summary_chars=len(summary),
        doc_body_chars=len(doc_body),
        used_ai_summary=bool(ai_payload.summary.strip()) and not ai_payload.summary_error,
        used_ai_doc_body=bool(ai_payload.doc_body.strip()) and not ai_payload.doc_body_error,
        summary_error=ai_payload.summary_error,
        doc_body_error=ai_payload.doc_body_error,
    )
    return truncate_min_chars(summary, 500, 160), doc_body


def make_article_summary(text: str) -> str:
    text = strip_html(text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return "文章无可提取正文。"
    prefix = "" if re.search(r"[\u4e00-\u9fff]", text) else "这篇文章主要提到："
    return expand_summary(f"{prefix}{text}")


def expand_summary(text: str) -> str:
    text = re.sub(r"(\s+(?:\d+|[\d.]+[KMW])){2,8}$", "", strip_html(text)).strip()
    text = re.sub(r"\s+", " ", text)
    if len(text) >= 200:
        return truncate_min_chars(text, 300, 200)
    detail = (
        " 这条信息的重点在于，它提供了一个可进一步跟进的文章型内容入口，"
        "适合后续结合原文判断方法、案例、工具或商业机会的可复用价值。"
        "摘要基于 X 页面可见文本生成，保留原文核心表述，"
        "不额外展开未在卡片中出现的事实。"
    )
    return truncate_min_chars(f"{text}{detail}", 300, 200)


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


def format_date(value: str) -> str:
    if not value:
        return "时间未知"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone().strftime("%m-%d %H:%M")
    except ValueError:
        return value[:16]


def item_summary(item: NewsItem) -> str:
    text = item.summary or item.title
    text = strip_html(text)
    return truncate_min_chars(text, 260, 200)


def require_complete_article_items(items: list[NewsItem]) -> list[NewsItem]:
    complete_items: list[NewsItem] = []
    for item in items:
        if item.kind != "x-webbridge":
            complete_items.append(item)
            continue
        body = strip_html(item.article_body)
        if body and item.fetch_status == "成功":
            complete_items.append(item)
    return complete_items


def article_keywords(item: NewsItem) -> str:
    text = strip_html(f"{item.title}\n{item.summary}\n{item.article_body}")
    lower = text.lower()
    candidates: list[str] = []
    phrase_keywords = [
        ("ChatGPT", ("chatgpt", "gpt")),
        ("Claude", ("claude", "anthropic")),
        ("Gemini", ("gemini", "deepmind")),
        ("OpenAI", ("openai",)),
        ("AI Agent", ("agent", "智能体")),
        ("Prompt", ("prompt", "提示词")),
        ("AI绘图", ("image", "portrait", "logo", "海报", "绘图", "图像", "摄影", "视觉", "设计")),
        ("AI视频", ("video", "视频", "剪辑")),
        ("AI编程", ("coding", "code", "developer", "cursor", "github", "代码", "编程")),
        ("自动化", ("automation", "workflow", "工作流", "自动化")),
        ("知识管理", ("obsidian", "notion", "知识库", "笔记")),
        ("商业化", ("monetize", "revenue", "business", "副业", "变现", "赚钱", "商业")),
        ("教程", ("tutorial", "guide", "how to", "教程", "指南")),
        ("开源模型", ("open source", "开源", "模型", "参数")),
    ]
    for label, needles in phrase_keywords:
        if any(needle in lower for needle in needles):
            candidates.append(label)

    english_words = re.findall(r"\b[A-Za-z][A-Za-z0-9-]{2,}\b", text)
    english_stop = {
        "the", "and", "for", "with", "from", "this", "that", "your", "you",
        "are", "was", "will", "not", "but", "can", "all", "has", "have",
        "into", "made", "post", "conversation", "quote", "views", "reply",
    }
    word_counts: dict[str, int] = {}
    for word in english_words:
        key = word.strip("-").lower()
        if key in english_stop or len(key) < 4:
            continue
        word_counts[key] = word_counts.get(key, 0) + 1
    for word, _ in sorted(word_counts.items(), key=lambda item_pair: (-item_pair[1], item_pair[0]))[:3]:
        if not any(word == existing.lower() for existing in candidates):
            candidates.append(word[:1].upper() + word[1:])

    chinese_terms = re.findall(r"[\u4e00-\u9fff]{2,8}", text)
    chinese_stop = {"这个", "一个", "没有", "不是", "可以", "还是", "文章", "内容", "生成", "提示词", "使用"}
    chinese_counts: dict[str, int] = {}
    for term in chinese_terms:
        if term in chinese_stop:
            continue
        chinese_counts[term] = chinese_counts.get(term, 0) + 1
    for term, _ in sorted(chinese_counts.items(), key=lambda item_pair: (-item_pair[1], item_pair[0]))[:3]:
        candidates.append(term)

    unique = list(dict.fromkeys(candidate for candidate in candidates if candidate))
    if not unique:
        unique = ["AI资讯"]
    return "、".join(unique[:6])


def lark_cli_path() -> str:
    return os.environ.get("LARK_CLI_PATH", DEFAULT_LARK_CLI_PATH).strip() or DEFAULT_LARK_CLI_PATH


def lark_cli_identity() -> str:
    return os.environ.get("LARK_CLI_AS", "user").strip() or "user"


def run_lark_cli(args: list[str], *, timeout: int = 60) -> dict[str, Any]:
    command = [lark_cli_path(), *args]
    env = os.environ.copy()
    path_parts = ["/opt/homebrew/bin", "/usr/local/bin", env.get("PATH", "")]
    env["PATH"] = ":".join(part for part in path_parts if part)
    result = subprocess.run(command, text=True, capture_output=True, timeout=timeout, env=env)
    output = (result.stdout or "").strip()
    if result.returncode != 0:
        detail = (result.stderr or output or f"exit {result.returncode}").strip()
        raise RuntimeError(f"lark-cli failed: {' '.join(args[:3])}: {truncate(detail, 600)}")
    if not output:
        return {}
    try:
        payload = json.loads(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"lark-cli returned non-JSON output: {truncate(output, 600)}") from exc
    if payload.get("ok") is False:
        raise RuntimeError(f"lark-cli returned error: {truncate(json.dumps(payload, ensure_ascii=False), 600)}")
    return payload


def xml_text(value: str) -> str:
    return html.escape(strip_html(value), quote=True).replace("\n", "<br/>")


def xml_paragraphs(value: str, *, max_paragraphs: int = 24, max_chars: int = 420) -> list[str]:
    text = strip_html(value)
    text = re.sub(r"\s*(?=(?:[一二三四五六七八九十]+、|\\d+[.、]|[-*]\\s))", "\n", text)
    raw_parts = [part.strip() for part in re.split(r"(?:\n+|(?<=[。！？.!?])\s+)", text) if part.strip()]
    paragraphs: list[str] = []
    for part in raw_parts:
        part = re.sub(r"\s+", " ", part).strip()
        while len(part) > max_chars:
            cut = part[:max_chars].rstrip()
            punctuation = max(cut.rfind(mark) for mark in ("。", "！", "？", ".", "!", "?", "；", ";"))
            if punctuation >= 120:
                cut = cut[: punctuation + 1]
            paragraphs.append(cut)
            part = part[len(cut):].strip()
        if part:
            paragraphs.append(part)
        if len(paragraphs) >= max_paragraphs:
            break
    return paragraphs[:max_paragraphs] or [text[:max_chars]]


def flush_doc_list(lines: list[str], ordered: bool, output: list[str]) -> None:
    if not lines:
        return
    tag = "ol" if ordered else "ul"
    items = "".join(f"<li>{xml_text(line)}</li>" for line in lines)
    output.append(f"<{tag}>{items}</{tag}>")
    lines.clear()


def doc_body_xml(value: str) -> str:
    text = strip_html_preserve_lines(value)
    max_paragraphs = int(os.environ.get("LARK_DOC_MAX_PARAGRAPHS", "240"))
    max_chars = int(os.environ.get("LARK_DOC_PARAGRAPH_MAX_CHARS", "600"))
    output: list[str] = []
    list_lines: list[str] = []
    list_ordered = False

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            flush_doc_list(list_lines, list_ordered, output)
            continue

        heading = re.match(r"^(#{1,3})\s+(.+)$", line)
        bullet = re.match(r"^[-*]\s+(.+)$", line)
        numbered = re.match(r"^\d+[.、]\s+(.+)$", line)

        if heading:
            flush_doc_list(list_lines, list_ordered, output)
            level = len(heading.group(1))
            tag = "h2" if level == 1 else "h3"
            output.append(f"<{tag}>{xml_text(heading.group(2))}</{tag}>")
        elif bullet:
            if list_lines and list_ordered:
                flush_doc_list(list_lines, list_ordered, output)
            list_ordered = False
            list_lines.append(bullet.group(1).strip())
        elif numbered:
            if list_lines and not list_ordered:
                flush_doc_list(list_lines, list_ordered, output)
            list_ordered = True
            list_lines.append(numbered.group(1).strip())
        else:
            flush_doc_list(list_lines, list_ordered, output)
            for paragraph in xml_paragraphs(line, max_paragraphs=max_paragraphs, max_chars=max_chars):
                output.append(f"<p>{xml_text(paragraph)}</p>")
        if len(output) >= max_paragraphs:
            break

    flush_doc_list(list_lines, list_ordered, output)
    return "\n".join(output) or f"<p>{xml_text(text[:max_chars])}</p>"


def compact_doc_title(value: str) -> str:
    value = re.sub(r"\s+", " ", strip_html(value)).strip()
    value = re.sub(r"\s*/\s*X$", "", value)
    return truncate(value, 80) or "AI资讯文章"


def lark_doc_meta_table(item: NewsItem) -> str:
    rows = [
        ("来源", item.source or "未知"),
        ("信息标签", article_keywords(item)),
        ("抓取状态", item.fetch_status or ("成功" if item.article_body else "使用X卡片文本")),
        ("是否关注作者", item.author_follow_status or "未识别"),
        ("发布时间", format_date(item.published_at)),
    ]
    row_xml = "\n".join(
        f"<tr><td background-color=\"light-gray\"><b>{xml_text(label)}</b></td><td>{xml_text(value)}</td></tr>"
        for label, value in rows
    )
    return (
        "<table>"
        "<colgroup><col span=\"1\" width=\"120\"/><col span=\"1\" width=\"420\"/></colgroup>"
        f"<tbody>{row_xml}</tbody>"
        "</table>"
    )


def article_detail_text(item: NewsItem) -> str:
    body = item.doc_body or item.article_body or item.summary or item.title
    body = re.sub(r"\s+", " ", strip_html(body)).strip()
    sections = [
        f"标题：{item.title}",
        f"来源：{item.source}",
        f"信息标签：{article_keywords(item)}",
        f"AI摘要：{item_summary(item)}",
        f"正文整理：{truncate_min_chars(body, 1800, 600)}",
    ]
    return "\n".join(sections)


def lark_doc_content(item: NewsItem) -> str:
    title = compact_doc_title(item.title)
    body = item.doc_body or item.article_body or item.summary or item.title
    minimax_processor.log_event(
        "lark_doc_body_selected",
        title=item.title,
        url=item.original_url or item.url,
        has_doc_body=bool(item.doc_body),
        doc_body_chars=len(item.doc_body or ""),
        article_body_chars=len(item.article_body or ""),
        selected_body_chars=len(body),
        selected_body_has_markdown=bool(re.search(r"(?m)^(#{1,3}\s+|[-*]\s+|\d+[.、]\s+)", body or "")),
    )
    body_xml = doc_body_xml(body)
    source_url = item.original_url or item.url
    return "\n".join(
        [
            f"<title>{xml_text(title)}</title>",
            f"<h1>{xml_text(title)}</h1>",
            "<callout emoji=\"📌\" background-color=\"light-blue\" border-color=\"blue\">",
            "<p><b>AI摘要</b></p>",
            f"<p>{xml_text(item_summary(item))}</p>",
            "</callout>",
            "<h2>关键信息</h2>",
            lark_doc_meta_table(item),
            "<h2>正文整理</h2>",
            body_xml,
            "<hr/>",
            "<h2>原始来源</h2>",
            f"<bookmark name=\"打开原始页面\" href=\"{html.escape(source_url, quote=True)}\"></bookmark>" if source_url else "<p>原始链接缺失。</p>",
        ]
    )


def create_lark_doc(item: NewsItem) -> str:
    payload = run_lark_cli(
        [
            "docs",
            "+create",
            "--api-version",
            "v2",
            "--as",
            lark_cli_identity(),
            "--content",
            lark_doc_content(item),
        ],
        timeout=90,
    )
    document = payload.get("data", {}).get("document", {})
    return str(document.get("url", "")).strip()


def base_datetime(value: str) -> str | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def ensure_lark_base_fields(base_token: str, table_id: str) -> None:
    required_fields = {
        "标题",
        "AI摘要",
        "信息标签",
        "来源",
        "发布时间",
        "抓取时间",
        "云文档链接",
        "原始链接",
        "正文整理",
        "原文抓取状态",
        "是否关注作者",
        "归档情况",
    }
    payload = run_lark_cli(
        [
            "base",
            "+field-list",
            "--as",
            lark_cli_identity(),
            "--base-token",
            base_token,
            "--table-id",
            table_id,
        ],
        timeout=60,
    )
    fields = payload.get("data", {}).get("fields", [])
    names = {str(field.get("name", "")) for field in fields if isinstance(field, dict)}
    missing = sorted(required_fields - names)
    if missing:
        raise RuntimeError(f"Lark Base is missing required fields: {', '.join(missing)}")


def publish_to_lark_base(items: list[NewsItem]) -> list[NewsItem]:
    base_token = os.environ.get("LARK_BASE_TOKEN", "").strip()
    table_id = os.environ.get("LARK_TABLE_ID", "").strip()
    if not items or not base_token or not table_id:
        return items

    ensure_lark_base_fields(base_token, table_id)
    create_docs = os.environ.get("LARK_CREATE_DOCS", "1").strip() != "0"
    published_items: list[NewsItem] = []
    for item in items:
        doc_url = ""
        if create_docs:
            doc_url = create_lark_doc(item)
        published_items.append(replace(item, doc_url=doc_url))

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    fields = [
        "标题",
        "AI摘要",
        "信息标签",
        "来源",
        "发布时间",
        "抓取时间",
        "云文档链接",
        "原始链接",
        "正文整理",
        "原文抓取状态",
        "是否关注作者",
        "归档情况",
    ]
    rows = []
    for item in published_items:
        rows.append(
            [
                item.title,
                item_summary(item),
                article_keywords(item),
                item.source,
                base_datetime(item.published_at),
                now,
                item.doc_url or None,
                item.original_url or item.url or None,
                article_detail_text(item),
                item.fetch_status or ("成功" if item.article_body else "使用X卡片文本"),
                item.author_follow_status or "未识别",
                "未归档",
            ]
        )
    run_lark_cli(
        [
            "base",
            "+record-batch-create",
            "--as",
            lark_cli_identity(),
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--json",
            json.dumps({"fields": fields, "rows": rows}, ensure_ascii=False),
        ],
        timeout=90,
    )
    return published_items


def lark_base_url(base_token: str) -> str:
    configured = os.environ.get("LARK_BASE_URL", "").strip()
    if configured:
        return configured
    return f"https://my.feishu.cn/base/{base_token}"


def lark_base_status(written_count: int) -> str:
    base_token = os.environ.get("LARK_BASE_TOKEN", "").strip()
    table_id = os.environ.get("LARK_TABLE_ID", "").strip()
    if not base_token or not table_id:
        return ""
    base_url = lark_base_url(base_token)
    try:
        total = 0
        has_more = False
        latest = ""
        offset = 0
        while True:
            payload = run_lark_cli(
                [
                    "base",
                    "+record-list",
                    "--as",
                    lark_cli_identity(),
                    "--base-token",
                    base_token,
                    "--table-id",
                    table_id,
                    "--field-id",
                    "抓取时间",
                    "--sort-json",
                    '[{"field":"抓取时间","desc":true}]',
                    "--offset",
                    str(offset),
                    "--limit",
                    "200",
                    "--format",
                    "json",
                ],
                timeout=60,
            )
            data = payload.get("data", {})
            rows = data.get("data", []) or []
            if offset == 0 and rows:
                latest = str(rows[0][0] if isinstance(rows[0], list) and rows[0] else "")
            total += len(rows)
            has_more = bool(data.get("has_more"))
            if not has_more or total >= 1000:
                break
            offset += 200
        total_text = f"{total}+ 条" if has_more else f"{total} 条"
        latest_text = latest or "暂无"
        return "\n".join(
            [
                "多维表格：",
                f"- 链接：{base_url}",
                f"- 本轮写入：{written_count} 条",
                f"- 当前记录：{total_text}",
                f"- 最新抓取时间：{latest_text}",
            ]
        )
    except Exception as exc:
        return "\n".join(
            [
                "多维表格：",
                f"- 链接：{base_url}",
                f"- 本轮写入：{written_count} 条",
                f"- 当前数据情况读取失败：{truncate(str(exc), 120)}",
            ]
        )


def digest_title(items: list[NewsItem]) -> str:
    if items and all(item.kind == "x-webbridge" for item in items):
        return "X资讯"
    return "AI 实用资讯简报"


def format_feishu_text(
    items: list[NewsItem],
    errors: list[str],
    wrote_base: bool = False,
    base_status: str = "",
) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    title = digest_title(items)
    if not items:
        lines = [f"{title}（{now}）", "", "本轮没有发现达到阈值的新内容。"]
        if errors:
            lines.extend(["", f"部分来源抓取失败：{len(errors)} 个"])
        return "\n".join(lines)

    lines = [f"{title}（{now}）", ""]
    for index, item in enumerate(items, start=1):
        lines.extend(
            [
                f"No.{index}",
                f"1. 【标题】{item.title}",
                f"2. 【AI摘要】:{item_summary(item)}",
                f"3. 【信息标签】：{article_keywords(item)}",
                "",
            ]
        )
    if wrote_base and items:
        lines.append(f"已写入飞书多维表格：{len(items)} 条。")
    if base_status:
        lines.extend(["", base_status])
    if errors:
        lines.append(f"注：本轮有 {len(errors)} 个来源抓取失败，已自动跳过。")
    return "\n".join(lines).strip()


def feishu_link_text(text: str, href: str) -> dict[str, str]:
    return {"tag": "a", "text": text, "href": href} if href else {"tag": "text", "text": text}


def format_feishu_post_content(
    items: list[NewsItem],
    errors: list[str],
    wrote_base: bool = False,
    base_status: str = "",
) -> dict[str, Any]:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    title = f"{digest_title(items)}（{now}）"
    content: list[list[dict[str, str]]] = []
    if not items:
        content.append([{"tag": "text", "text": "本轮没有发现达到阈值的新内容。"}])
        if errors:
            content.append([{"tag": "text", "text": f"部分来源抓取失败：{len(errors)} 个"}])
        return {"zh_cn": {"title": title, "content": content}}

    for index, item in enumerate(items, start=1):
        title_url = item.doc_url or item.url or item.original_url
        content.extend(
            [
                [{"tag": "text", "text": f"No.{index}"}],
                [
                    {"tag": "text", "text": "1. 【标题】"},
                    feishu_link_text(item.title, title_url),
                ],
                [{"tag": "text", "text": f"2. 【AI摘要】:{item_summary(item)}"}],
                [{"tag": "text", "text": f"3. 【信息标签】：{article_keywords(item)}"}],
                [{"tag": "text", "text": ""}],
            ]
        )
    if wrote_base and items:
        content.append([{"tag": "text", "text": f"已写入飞书多维表格：{len(items)} 条。"}])
    if base_status:
        for line in base_status.splitlines():
            content.append([{"tag": "text", "text": line}])
    if errors:
        content.append([{"tag": "text", "text": f"注：本轮有 {len(errors)} 个来源抓取失败，已自动跳过。"}])
    return {"zh_cn": {"title": title, "content": content}}


def feishu_signature(secret: str, timestamp: str) -> str:
    string_to_sign = f"{timestamp}\n{secret}".encode("utf-8")
    digest = hmac.new(string_to_sign, b"", digestmod=hashlib.sha256).digest()
    return base64.b64encode(digest).decode("utf-8")


def send_to_feishu(webhook_url: str, text: str, secret: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"msg_type": "text", "content": {"text": text}}
    if secret:
        timestamp = str(int(time.time()))
        payload["timestamp"] = timestamp
        payload["sign"] = feishu_signature(secret, timestamp)
    return request_json(webhook_url, method="POST", payload=payload)


def send_post_to_feishu(webhook_url: str, post: dict[str, Any], secret: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"msg_type": "post", "content": {"post": post}}
    if secret:
        timestamp = str(int(time.time()))
        payload["timestamp"] = timestamp
        payload["sign"] = feishu_signature(secret, timestamp)
    return request_json(webhook_url, method="POST", payload=payload)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect practical AI news and X timeline posts, then send to Feishu.")
    parser.add_argument("--env-file", default=".env", help="Path to env file. Default: .env")
    parser.add_argument("--dry-run", action="store_true", help="Print digest without sending Feishu message.")
    parser.add_argument("--limit", type=int, default=None, help="Override MAX_RESULTS per source.")
    parser.add_argument("--min-score", type=int, default=None, help="Deprecated; scoring no longer filters items.")
    parser.add_argument("--include-seen", action="store_true", help="Include already-sent items for testing.")
    parser.add_argument("--webbridge-x", action="store_true", help="Collect the logged-in X home timeline via Kimi WebBridge.")
    parser.add_argument("--no-rss", action="store_true", help="Skip RSS sources.")
    parser.add_argument(
        "--debug-webbridge-x-candidates",
        action="store_true",
        help="Print raw visible X tweet/article candidate data from the active X tab and exit.",
    )
    parser.add_argument(
        "--debug-x-status-url",
        default="",
        help="Open one X status URL, extract its cleaned article body, print JSON, and exit.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    load_dotenv(Path(args.env_file))
    if args.debug_webbridge_x_candidates:
        return debug_webbridge_x_candidates()
    if args.debug_x_status_url:
        return debug_webbridge_x_status(args.debug_x_status_url)

    webhook_url = os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    if not args.dry_run and not webhook_url:
        raise SystemExit("Missing required environment variable: FEISHU_WEBHOOK_URL")

    max_results = args.limit or int(os.environ.get("MAX_RESULTS", "8"))
    db_path = Path(os.environ.get("STATE_DB", str(DEFAULT_STATE_DB))).expanduser()

    errors: list[str] = []
    candidate_items: list[NewsItem] = []

    if not args.no_rss and os.environ.get("ENABLE_RSS", "1").strip() != "0":
        feed_items, feed_errors = fetch_rss_items(load_feed_urls(), max_results)
        candidate_items.extend(feed_items)
        errors.extend(feed_errors)

    if os.environ.get("ENABLE_X", "").strip() == "1":
        bearer_token = required_env("X_BEARER_TOKEN")
        x_payload = fetch_recent_tweets(
            bearer_token,
            os.environ.get("X_QUERY", DEFAULT_X_QUERY),
            int(os.environ.get("X_MAX_RESULTS", str(max_results))),
        )
        candidate_items.extend(build_x_items(x_payload))

    if args.webbridge_x or os.environ.get("ENABLE_WEBBRIDGE_X", "").strip() == "1":
        webbridge_limit = int(os.environ.get("WEBBRIDGE_X_LIMIT", "3"))
        candidate_items.extend(build_webbridge_x_items(webbridge_limit))

    default_output_limit = "3"
    output_limit = int(os.environ.get("OUTPUT_LIMIT", default_output_limit))

    with init_db(db_path) as conn:
        if args.include_seen:
            fresh_items = candidate_items
        else:
            already_seen = seen_item_ids(conn, [item.item_id for item in candidate_items])
            fresh_items = [item for item in candidate_items if item.item_id not in already_seen]
        fresh_items = require_complete_article_items(fresh_items)[:output_limit]
        wrote_base = False
        base_status = ""
        if not args.dry_run:
            fresh_items = publish_to_lark_base(fresh_items)
            wrote_base = bool(os.environ.get("LARK_BASE_TOKEN", "").strip() and fresh_items)
            if os.environ.get("LARK_BASE_TOKEN", "").strip():
                base_status = lark_base_status(len(fresh_items))
        digest = format_feishu_text(fresh_items, errors, wrote_base=wrote_base, base_status=base_status)
        if args.dry_run:
            print(digest)
        else:
            response = send_post_to_feishu(
                webhook_url,
                format_feishu_post_content(fresh_items, errors, wrote_base=wrote_base, base_status=base_status),
                os.environ.get("FEISHU_SECRET", "").strip() or None,
            )
            print(json.dumps(response, ensure_ascii=False))
        if not args.include_seen:
            mark_seen(conn, fresh_items)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
