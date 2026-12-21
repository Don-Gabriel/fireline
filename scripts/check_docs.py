"""Check that every link to a file inside this repository, in every Markdown document, leads somewhere.

    python scripts/check_docs.py

Links to the web are listed but not followed (the check has to work offline). Exit code 1 if a file is missing.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {".venv", ".venv-run", "node_modules", ".git", "outputs", ".next", "out", ".pytest_cache", ".claude"}
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|<img[^>]+src=\"([^\"]+)\"")


def documents() -> list[Path]:
    docs = []
    for directory, dirs, files in os.walk(ROOT):
        dirs[:] = [name for name in dirs if name not in SKIP]
        docs.extend(Path(directory) / name for name in files if name.endswith(".md"))
    return sorted(docs)


def broken(doc: Path) -> tuple[list[str], int, int]:
    """Links in `doc` that lead to no file, and how many local and web links it has."""
    text = re.sub(r"```.*?```", "", doc.read_text(encoding="utf-8"), flags=re.S)       # commands are not links
    missing, local, web = [], 0, 0
    for a, b in LINK.findall(text):
        target = a or b
        if target.startswith(("http://", "https://", "mailto:", "geo:")):
            web += 1
            continue
        if target.startswith("#"):
            continue
        local += 1
        path = target.split("#")[0]
        if not (doc.parent / path).exists():
            missing.append(target)
    return missing, local, web


def main() -> int:
    bad = 0
    total_local = total_web = 0
    docs = documents()
    for doc in docs:
        missing, local, web = broken(doc)
        total_local += local
        total_web += web
        for target in missing:
            bad += 1
            print(f"{doc.relative_to(ROOT).as_posix()}: no such file: {target}")
    print(f"Documents: {len(docs)}. Links to files checked: {total_local}. Links to the web, not followed: {total_web}. Broken: {bad}.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
