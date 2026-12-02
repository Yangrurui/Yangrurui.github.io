#!/usr/bin/env python3
"""Scan notes/**/*.html and generate manifest.json for the personal homepage.

Zero third-party dependencies (Python 3 standard library only).
Supports optional <meta> tags inside any standalone HTML note:
  <meta name="note-title" content="...">
  <meta name="description" content="...">
  <meta name="category" content="...">
  <meta name="tags" content="Humanoid, RL, Flow Matching">
  <meta name="date" content="2026-12-02">
  <meta name="arxiv" content="2611.41517">
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
NOTES_DIR = ROOT / "notes"
CATEGORIES_FILE = ROOT / "categories.json"
MANIFEST_FILE = ROOT / "manifest.json"

SKIP_TAGS = {"script", "style", "svg", "noscript"}
SUBTITLE_CLASSES = {"subtitle", "top-sub", "abstract", "lead", "paper-subtitle"}
ARXIV_RE = re.compile(r"\b(?:arXiv[:\s]*)?(\d{4}\.\d{4,5})(?:v\d+)?\b", re.I)
WHITESPACE_RE = re.compile(r"\s+")


class NoteMetaParser(HTMLParser):
    """Lightweight single-pass extractor for standalone HTML notes."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.title = ""
        self.h1 = ""
        self.subtitle = ""
        self.headings: list[str] = []
        self.paragraphs: list[str] = []
        self.body_chunks: list[str] = []

        self._skip_depth = 0
        self._in_body = False
        self._capture_tag: str | None = None
        self._capture_buf: list[str] = []
        self._in_subtitle = False
        self._subtitle_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if tag in SKIP_TAGS:
            self._skip_depth += 1
            return
        if tag == "body":
            self._in_body = True
        if tag == "meta":
            name = attr_map.get("name", "").strip().lower()
            content = attr_map.get("content", "").strip()
            if name and content:
                self.meta[name] = content
            return

        if self._skip_depth > 0:
            return

        classes = set(attr_map.get("class", "").split())
        if not self.subtitle and classes & SUBTITLE_CLASSES:
            self._in_subtitle = True
            self._subtitle_buf = []

        if tag in {"title", "h1", "h2", "p"} and self._capture_tag is None:
            self._capture_tag = tag
            self._capture_buf = []

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if tag == "body":
            self._in_body = False

        if self._in_subtitle and tag in {"p", "div", "span"}:
            text = _clean(self._subtitle_buf)
            if text:
                self.subtitle = text
            self._in_subtitle = False
            self._subtitle_buf = []

        if tag == self._capture_tag:
            text = _clean(self._capture_buf)
            self._commit_captured(tag, text)
            self._capture_tag = None
            self._capture_buf = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_body:
            self.body_chunks.append(data)
        if self._in_subtitle:
            self._subtitle_buf.append(data)
        if self._capture_tag is not None:
            self._capture_buf.append(data)

    def _commit_captured(self, tag: str, text: str) -> None:
        if not text:
            return
        if tag == "title" and not self.title:
            self.title = text
        elif tag == "h1" and not self.h1:
            self.h1 = text
        elif tag == "h2" and len(self.headings) < 20:
            self.headings.append(text)
        elif tag == "p" and len(self.paragraphs) < 5 and len(text) >= 24:
            self.paragraphs.append(text)


def _clean(chunks: list[str]) -> str:
    return WHITESPACE_RE.sub(" ", "".join(chunks)).strip()


def _truncate(text: str, limit: int = 160) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _load_categories() -> dict[str, str]:
    if not CATEGORIES_FILE.exists():
        return {}
    return json.loads(CATEGORIES_FILE.read_text(encoding="utf-8"))


def _git_date(rel_path: str) -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "log", "-1", "--format=%cs", "--", rel_path],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return out or None
    except (OSError, subprocess.CalledProcessError):
        return None


def _file_date(path: Path, rel_path: str, meta_date: str | None) -> str:
    if meta_date:
        return meta_date
    git_dt = _git_date(rel_path)
    if git_dt:
        return git_dt
    return dt.date.fromtimestamp(path.stat().st_mtime).isoformat()


def _estimate_read_minutes(text: str) -> int:
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin_words = len(re.findall(r"[A-Za-z0-9_]+", text))
    minutes = cjk_chars / 350.0 + latin_words / 220.0
    return max(1, round(minutes))


def _extract_arxiv(meta: dict[str, str], *candidates: str) -> str:
    if meta.get("arxiv"):
        return meta["arxiv"]
    for text in candidates:
        if not text:
            continue
        match = ARXIV_RE.search(text)
        if match:
            return match.group(1)
    return ""


def _pick_summary(parser: NoteMetaParser, title: str) -> str:
    if parser.meta.get("description"):
        return _truncate(parser.meta["description"])
    if parser.subtitle:
        return _truncate(parser.subtitle)
    if parser.h1 and parser.h1.lower() != title.lower() and parser.h1 not in title:
        return _truncate(parser.h1)
    if parser.paragraphs:
        return _truncate(parser.paragraphs[0])
    return ""


def parse_note(path: Path, category_map: dict[str, str]) -> dict[str, Any]:
    html = path.read_text(encoding="utf-8", errors="ignore")
    parser = NoteMetaParser()
    parser.feed(html)

    rel_path = path.relative_to(ROOT).as_posix()
    rel_to_notes = path.relative_to(NOTES_DIR).parts
    folder_slug = rel_to_notes[0] if len(rel_to_notes) > 1 else "notes"

    title = (
        parser.meta.get("note-title")
        or parser.title
        or parser.h1
        or path.stem.replace("-", " ").replace("_", " ")
    )
    category = parser.meta.get("category") or category_map.get(folder_slug, folder_slug)
    raw_tags = parser.meta.get("tags", "")
    tags = [t.strip() for t in re.split(r"[,，]", raw_tags) if t.strip()]
    arxiv = _extract_arxiv(parser.meta, title, parser.h1, path.name)
    date = _file_date(path, rel_path, parser.meta.get("date"))
    body_text = _clean(parser.body_chunks)

    return {
        "title": title,
        "summary": _pick_summary(parser, title),
        "path": rel_path,
        "category": category,
        "categorySlug": folder_slug,
        "tags": tags,
        "arxiv": arxiv,
        "date": date,
        "readMinutes": _estimate_read_minutes(body_text),
        "headings": parser.headings,
    }


def main() -> None:
    category_map = _load_categories()
    notes: list[dict[str, Any]] = []

    if NOTES_DIR.exists():
        for html_file in sorted(NOTES_DIR.rglob("*.html")):
            if html_file.name.startswith("_"):
                continue
            notes.append(parse_note(html_file, category_map))

    notes.sort(key=lambda item: (item["date"], item["title"]), reverse=True)

    payload = {
        "generatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(notes),
        "notes": notes,
    }
    MANIFEST_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Generated {MANIFEST_FILE.name}: {len(notes)} notes")


if __name__ == "__main__":
    main()
