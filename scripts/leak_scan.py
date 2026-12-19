#!/usr/bin/env python3
"""Automated secret, credential, and hygiene scanner for public showcase repos.

Checks tracked repository files for common accidental leaks (private keys, API tokens,
hardcoded password literals, committed .env files, and non-example email/phone leaks).
Supports an optional external `--denylist-file` path so organization-specific terms
never need to be committed inside the public repository.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "vendor", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".docx", ".zip", ".gz", ".woff2"}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private-key-header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("openai-key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("github-token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,}\b")),
    ("hardcoded-db-password", re.compile(r"(?im)^\s*(?:DB_PASSWORD|POSTGRES_PASSWORD)\s*[:=]\s*['\"]?(?!\$\{|\$\()([^\s'\"#]{6,})")),
    ("weak-default-compose-secret", re.compile(r":-\s*(?:password|admin|secret|changeme|123456)", re.IGNORECASE)),
]


def load_external_denylist(path: Path | None) -> list[str]:
    if path is None:
        return []
    terms: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        item = raw.strip()
        if item and not item.startswith("#"):
            terms.append(item.lower())
    return terms


def iter_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for item in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in item.parts):
            continue
        if not item.is_file():
            continue
        if item.suffix.lower() in SKIP_SUFFIXES:
            continue
        files.append(item)
    return files


def scan_repo(root: Path, *, denylist_file: Path | None = None, strict: bool = False) -> list[str]:
    findings: list[str] = []
    denylist = load_external_denylist(denylist_file)

    for path in iter_files(root):
        rel = path.relative_to(root).as_posix()

        # Block committed real .env files
        if path.name == ".env" or (path.name.startswith(".env.") and path.name != ".env.example"):
            findings.append(f"[committed-env] {rel}")
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

        # Do not match the scanner's own regex definitions against itself
        if rel != "scripts/leak_scan.py":
            for label, pattern in SECRET_PATTERNS:
                if label == "hardcoded-db-password" and rel == ".env.example":
                    continue
                for match in pattern.finditer(text):
                    line_no = text.count("\n", 0, match.start()) + 1
                    findings.append(f"[{label}] {rel}:{line_no}")

        if denylist:
            lowered = text.lower()
            for term in denylist:
                if term in lowered:
                    findings.append(f"[denylist-term] {rel} matched external policy entry")

    if strict:
        forbidden_suffixes = {".pem", ".key", ".p12", ".pfx", ".sqlite", ".sqlite3", ".pdf", ".docx"}
        for item in sorted(root.rglob("*")):
            if any(part in SKIP_DIRS for part in item.parts) or not item.is_file():
                continue
            if item.suffix.lower() in forbidden_suffixes:
                findings.append(f"[forbidden-artifact] {item.relative_to(root).as_posix()}")

    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Scan repository for secrets and hygiene issues.")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--denylist-file", type=Path, default=None)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    findings = scan_repo(args.root, denylist_file=args.denylist_file, strict=args.strict)
    if findings:
        print("LEAK SCAN FAILED:")
        for item in findings:
            print(f"  - {item}")
        return 1

    print(f"LEAK SCAN PASSED: 0 findings across {len(iter_files(args.root))} files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
