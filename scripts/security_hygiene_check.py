"""Read-only repository security hygiene & secret-leak scanner (Phase 12F).

Checks tracked files without ever printing matching secret values.
Exits non-zero if any secret pattern, committed .env, or private key is found.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# Patterns for real secrets (NEVER print matched values!)
_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("PRIVATE_KEY_HEADER", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GITHUB_PAT", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{36,}\b")),
    ("RAZORPAY_LIVE_KEY", re.compile(r"\brzp_live_[A-Za-z0-9]{14,}\b")),
    ("HARDCODED_JWT_BEARER", re.compile(r"\beyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\b")),
]

_SKIP_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".pdf", ".svg", ".ico", ".woff", ".woff2", ".jar", ".zip"})
_MAX_FILE_BYTES = 2_000_000


def _tracked_files() -> list[Path]:
    proc = subprocess.run(
        ["git", "ls-files"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    out: list[Path] = []
    for line in proc.stdout.splitlines():
        rel = line.strip()
        if not rel or rel == "MyCineBook":
            continue
        out.append(REPO_ROOT / rel)
    return out


def main() -> int:
    findings: list[str] = []
    files = _tracked_files()

    for path in files:
        rel = path.relative_to(REPO_ROOT).as_posix()
        # Reject any committed real .env file (allow *.example)
        name = path.name
        if (name == ".env" or name.startswith(".env.")) and not name.endswith(".example"):
            findings.append(f"COMMITTED_ENV_FILE: {rel}")
            continue
        if name.endswith((".dump", ".sql.gz", ".bak", ".pem", ".key", ".p12", ".jks")):
            findings.append(f"SENSITIVE_ARTIFACT_TRACKED: {rel}")
            continue
        if not path.is_file() or path.suffix.lower() in _SKIP_SUFFIXES:
            continue
        if path.stat().st_size > _MAX_FILE_BYTES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for rule, pattern in _SECRET_PATTERNS:
            if pattern.search(text):
                findings.append(f"{rule}: {rel}")

    # Verify backend/.env.example contains placeholders only
    env_ex = REPO_ROOT / "backend" / ".env.example"
    if env_ex.exists():
        content = env_ex.read_text(encoding="utf-8")
        if "REPLACE_WITH_STRONG_PASSWORD" not in content or "REPLACE_WITH_MIN_32_CHAR_RANDOM_SECRET" not in content:
            findings.append("ENV_EXAMPLE_MISSING_PLACEHOLDERS: backend/.env.example")

    if findings:
        print(f"SECURITY_HYGIENE_FAILED ({len(findings)} issue(s)):")
        for f in findings:
            print(f"  - {f}")
        return 1

    print(f"SECURITY_HYGIENE_OK (scanned {len(files)} tracked files; 0 secret matches; .env.example clean)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
