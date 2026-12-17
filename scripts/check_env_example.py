"""Fail if the code reads an environment variable that .env.example doesn't document."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
READS = re.compile(
    r"""(?:os\.environ(?:\.get)?\s*[\[(]\s*|os\.getenv\(\s*|env_bool\(\s*|env_list\(\s*)["']([A-Z][A-Z0-9_]+)["']"""
)
# In .env.example but not read by Django: DATABASE_URL is only used by .mcp.json.
NOT_READ_BY_DJANGO = {"DATABASE_URL"}

documented = set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)=", (ROOT / ".env.example").read_text(), flags=re.M))

used = {}
for path in (ROOT / "backend").rglob("*.py"):
    if "migrations" in path.parts or path.name == "tests.py" or path.name.startswith("test_"):
        continue
    for name in READS.findall(path.read_text(encoding="utf-8")):
        used.setdefault(name, set()).add(str(path.relative_to(ROOT)))

missing = sorted(set(used) - documented)
unused = sorted(documented - set(used) - NOT_READ_BY_DJANGO)

if unused:
    print("Documented in .env.example but never read by the backend (check for typos):", ", ".join(unused))
if missing:
    print("Read by the code but MISSING from .env.example:")
    for name in missing:
        print(f"  {name}  <- {', '.join(sorted(used[name]))}")
    sys.exit(1)
print(f"OK: all {len(used)} environment variables the backend reads are documented.")
