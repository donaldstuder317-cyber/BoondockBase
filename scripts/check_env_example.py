"""Fail if the code reads an environment variable that .env.example or .env.prod.example doesn't document."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
READS = re.compile(
    r"""(?:os\.environ(?:\.get)?\s*[\[(]\s*|os\.getenv\(\s*|env_bool\(\s*|env_list\(\s*)["']([A-Z][A-Z0-9_]+)["']"""
)
# Documented but not read by Django: DATABASE_URL is only used by .mcp.json; the rest are read by
# Docker Compose, Nginx or the shell scripts.
NOT_READ_BY_DJANGO = {
    "DATABASE_URL",
    "DOMAIN",
    "REDIS_PASSWORD",
    "ADMIN_ALLOW_IP",
    "HSTS_SECONDS",
    "CERTS_DIR",
    "BACKUP_BUCKET",
}


def documented(filename):
    return set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)=", (ROOT / filename).read_text(), flags=re.M))


used = {}
for path in (ROOT / "backend").rglob("*.py"):
    if "migrations" in path.parts or path.name == "tests.py" or path.name.startswith("test_"):
        continue
    for name in READS.findall(path.read_text(encoding="utf-8")):
        used.setdefault(name, set()).add(str(path.relative_to(ROOT)))

failed = False
for filename in (".env.example", ".env.prod.example"):
    docs = documented(filename)
    unused = sorted(docs - set(used) - NOT_READ_BY_DJANGO)
    missing = sorted(set(used) - docs)
    if unused:
        print(f"Documented in {filename} but never read by the backend (check for typos):", ", ".join(unused))
    if missing:
        failed = True
        print(f"Read by the code but MISSING from {filename}:")
        for name in missing:
            print(f"  {name}  <- {', '.join(sorted(used[name]))}")

if not re.search(r"^DEBUG=False\s*$", (ROOT / ".env.prod.example").read_text(), flags=re.M):
    failed = True
    print(".env.prod.example must contain the line DEBUG=False")

if failed:
    sys.exit(1)
print(f"OK: all {len(used)} environment variables the backend reads are documented in both example files.")
