from __future__ import annotations

import re

_FRONTMATTER = re.compile(r"\A---\s*\n.*?\n---\s*\n?", re.DOTALL)
_CODE_FENCE = re.compile(r"(```.*?```|~~~.*?~~~)", re.DOTALL)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_EMPTY_LINK = re.compile(r"\[\s*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_ESCAPED_PUNCT = re.compile(r"\\([.\-*_`#+!()\[\]])")
_SETEXT_H1 = re.compile(r"^(?P<title>\S[^\n]*?)\n=+\s*$", re.MULTILINE)
_SETEXT_H2 = re.compile(r"^(?P<title>\S[^\n]*?)\n-+\s*$", re.MULTILINE)
_DELIMITER_LINE = re.compile(r"^\s*[=\-_*]{3,}\s*$", re.MULTILINE)
_EMPTY_HEADER = re.compile(r"^#+\s*$", re.MULTILINE)
_ATX_HEADER = re.compile(r"^(#+)\s+(.*\S)\s*$", re.MULTILINE)
_MULTIPLE_NEWLINES = re.compile(r"\n{3,}")
_TRAILING_WS = re.compile(r"[ \t]+$", re.MULTILINE)


def _strip_frontmatter(text: str) -> str:
    return _FRONTMATTER.sub("", text, count=1)


def _normalize_header_hierarchy(text: str) -> str:
    headers = list(_ATX_HEADER.finditer(text))
    if not headers:
        return text

    out: list[str] = []
    cursor = 0
    prev_level = 0
    for match in headers:
        start, end = match.span()
        out.append(text[cursor:start])
        level = len(match.group(1))
        new_level = min(level, prev_level + 1) if prev_level > 0 else 1
        new_level = max(1, new_level)
        out.append(f"{'#' * new_level} {match.group(2)}")
        prev_level = new_level
        cursor = end
    out.append(text[cursor:])
    return "".join(out)


def _clean_prose(text: str) -> str:
    text = _HTML_COMMENT.sub("", text)
    text = _IMAGE.sub("", text)
    text = _EMPTY_LINK.sub("", text)
    text = _LINK.sub(r"\1", text)
    text = _ESCAPED_PUNCT.sub(r"\1", text)
    text = _SETEXT_H1.sub(lambda m: f"# {m.group('title').strip()}", text)
    text = _SETEXT_H2.sub(lambda m: f"## {m.group('title').strip()}", text)
    text = _DELIMITER_LINE.sub("", text)
    text = _EMPTY_HEADER.sub("", text)
    text = _TRAILING_WS.sub("", text)
    text = _MULTIPLE_NEWLINES.sub("\n\n", text)
    return text


def clean_markdown(text: str) -> str:
    if not text:
        return ""

    text = _strip_frontmatter(text)

    parts = _CODE_FENCE.split(text)
    cleaned = [part if part.startswith(("```", "~~~")) else _clean_prose(part) for part in parts]
    merged = "".join(cleaned)

    merged = _normalize_header_hierarchy(merged)
    merged = _MULTIPLE_NEWLINES.sub("\n\n", merged)
    return merged.strip()
