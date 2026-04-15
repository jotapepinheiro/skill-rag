from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import settings


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def ensure_content_dirs() -> None:
    settings.content_dir.mkdir(parents=True, exist_ok=True)
    (settings.content_dir / settings.firecrawl_subdir).mkdir(parents=True, exist_ok=True)


def discover_markdown_files() -> list[Path]:
    if not settings.content_dir.exists():
        return []
    return sorted(p for p in settings.content_dir.rglob("*.md") if p.is_file())


def safe_slug(value: str, default: str = "document") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", value).strip("-").lower()
    return cleaned or default


def _yaml_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _title_already_present(markdown: str, title: str, lookahead_lines: int = 20) -> bool:
    normalized_title = re.sub(r"\s+", " ", title).strip().lower()
    if not normalized_title:
        return False

    lines = markdown.splitlines()[:lookahead_lines]
    for idx, line in enumerate(lines):
        atx = re.match(r"^#+\s+(.*\S)\s*$", line)
        if atx:
            candidate = re.sub(r"\s+", " ", atx.group(1)).strip().lower()
            if candidate.startswith(normalized_title) or normalized_title.startswith(candidate):
                return True
        if idx + 1 < len(lines) and re.fullmatch(r"[=\-]{3,}\s*", lines[idx + 1] or ""):
            candidate = re.sub(r"\s+", " ", line).strip().lower()
            if candidate and (candidate.startswith(normalized_title) or normalized_title.startswith(candidate)):
                return True
    return False


def _build_frontmatter(
    *,
    source_uri: str | None,
    title: str | None,
    description: str | None,
    scraped_at: str,
) -> str:
    lines = ["---", "source_type: firecrawl", f"scraped_at: {scraped_at}"]
    if source_uri:
        lines.append(f'source_uri: "{_yaml_escape(source_uri)}"')
    if title:
        lines.append(f'title: "{_yaml_escape(title)}"')
    if description:
        lines.append(f'description: "{_yaml_escape(description)}"')
    lines.append("---")
    return "\n".join(lines) + "\n"


def save_firecrawl_markdown(
    url: str | None,
    markdown: str,
    *,
    title: str | None = None,
    description: str | None = None,
) -> Path:
    ensure_content_dirs()
    now = datetime.now(UTC)
    stamp = now.strftime("%Y%m%d%H%M%S")
    slug = safe_slug(url or "firecrawl")
    filename = f"{slug}-{stamp}.md"
    target = settings.content_dir / settings.firecrawl_subdir / filename

    frontmatter = _build_frontmatter(
        source_uri=url,
        title=title,
        description=description,
        scraped_at=now.isoformat(timespec="seconds").replace("+00:00", "Z"),
    )
    body = markdown.lstrip()
    heading = f"# {title}\n\n" if title and not _title_already_present(body, title) else ""
    content = f"{frontmatter}\n{heading}{body}"
    target.write_text(content, encoding="utf-8")
    return target
