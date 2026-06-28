#!/usr/bin/env python3
"""Sync the development checkout into the macOS launchd runtime directory."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import stat
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUNTIME_DIR = Path.home() / ".ai-news-workflow"
CODE_FILES = [
    Path("ai_x_news_workflow.py"),
    Path("minimax_processor.py"),
    Path("ai_news_workflow/__init__.py"),
    Path("ai_news_workflow/__main__.py"),
    Path("ai_news_workflow/cli.py"),
    Path("ai_news_workflow/minimax_processor.py"),
]
REMOVED_ENV_KEYS = {"MINIMAX_REASONING_SPLIT"}
SECRET_KEY_PATTERNS = ("API_KEY", "ACCESS_TOKEN", "BEARER_TOKEN", "SECRET", "WEBHOOK")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync repo code and .env into the launchd runtime directory.",
    )
    parser.add_argument("--runtime-dir", default=str(DEFAULT_RUNTIME_DIR), help="Runtime directory. Default: ~/.ai-news-workflow")
    parser.add_argument("--env-file", default=str(ROOT / ".env"), help="Development .env file to sync.")
    parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files.")
    parser.add_argument("--check", action="store_true", help="Only check whether runtime code matches the repo.")
    parser.add_argument("--no-backup", action="store_true", help="Do not create .env backups before writing.")
    return parser.parse_args()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def runtime_path(runtime_dir: Path, rel: Path) -> Path:
    return runtime_dir / rel


def check_code(runtime_dir: Path) -> bool:
    ok = True
    for rel in CODE_FILES:
        src = ROOT / rel
        dst = runtime_path(runtime_dir, rel)
        if not src.exists():
            print(f"MISSING source {rel}")
            ok = False
            continue
        if not dst.exists():
            print(f"MISSING runtime {dst}")
            ok = False
            continue
        same = sha256(src) == sha256(dst)
        print(f"{'OK  ' if same else 'DIFF'} {rel}")
        ok = ok and same
    return ok


def copy_code(runtime_dir: Path, dry_run: bool) -> None:
    for rel in CODE_FILES:
        src = ROOT / rel
        dst = runtime_path(runtime_dir, rel)
        if dry_run:
            print(f"would copy {rel} -> {dst}")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        print(f"copied {rel}")


def split_env_line(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in line:
        return None
    key, value = line.split("=", 1)
    return key.strip(), value.strip()


def redact_value(key: str, value: str) -> str:
    key_upper = key.upper()
    if any(part in key_upper for part in SECRET_KEY_PATTERNS) or (key_upper.endswith("_TOKEN") and not key_upper.endswith("_TOKENS")):
        return "<set>" if value else "<empty>"
    return value


def sync_env(env_file: Path, runtime_dir: Path, dry_run: bool, no_backup: bool) -> None:
    if not env_file.exists():
        raise SystemExit(f"Missing env file: {env_file}")

    dst = runtime_dir / ".env"
    runtime_state_db = runtime_dir / "ai_news_state.sqlite3"
    runtime_minimax_log = runtime_dir / "minimax_debug.jsonl"
    forced_values = {
        "STATE_DB": str(runtime_state_db),
        "MINIMAX_LOG_ENABLE": "1",
        "MINIMAX_LOG_PATH": str(runtime_minimax_log),
        "MINIMAX_LOG_MAX_CHARS": "20000",
    }

    seen: set[str] = set()
    output: list[str] = []
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        parsed = split_env_line(raw)
        if parsed is None:
            output.append(raw)
            continue
        key, _ = parsed
        if key in REMOVED_ENV_KEYS:
            print(f"removed deprecated env key: {key}")
            continue
        if key in forced_values:
            output.append(f"{key}={forced_values[key]}")
        else:
            output.append(raw)
        seen.add(key)

    for key, value in forced_values.items():
        if key not in seen:
            output.append(f"{key}={value}")

    if dry_run:
        print(f"would write {dst}")
    else:
        runtime_dir.mkdir(parents=True, exist_ok=True)
        if dst.exists() and not no_backup:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = runtime_dir / f".env.bak-{stamp}"
            shutil.copy2(dst, backup)
            print(f"backed up runtime .env -> {backup}")
        dst.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")
        dst.chmod(stat.S_IRUSR | stat.S_IWUSR)
        print(f"wrote {dst}")

    print("runtime env summary:")
    for line in output:
        parsed = split_env_line(line)
        if parsed is None:
            continue
        key, value = parsed
        if key in forced_values or key.startswith(("MINIMAX_", "ENABLE_", "WEBBRIDGE_", "LARK_", "STATE_DB")):
            print(f"  {key}={redact_value(key, value)}")


def main() -> int:
    args = parse_args()
    runtime_dir = Path(args.runtime_dir).expanduser()
    env_file = Path(args.env_file).expanduser()

    if args.check:
        return 0 if check_code(runtime_dir) else 1

    print(f"repo: {ROOT}")
    print(f"runtime: {runtime_dir}")
    sync_env(env_file, runtime_dir, args.dry_run, args.no_backup)
    copy_code(runtime_dir, args.dry_run)

    if not args.dry_run:
        ok = check_code(runtime_dir)
        if not ok:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
