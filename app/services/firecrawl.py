from __future__ import annotations

from dataclasses import dataclass

import httpx

from app.core.config import settings


@dataclass
class FirecrawlResult:
    url: str
    markdown: str
    title: str | None = None
    description: str | None = None


def _extract_meta(meta: dict | None) -> tuple[str | None, str | None]:
    meta = meta or {}
    title = meta.get("title") or meta.get("ogTitle") or meta.get("og:title")
    description = meta.get("description") or meta.get("ogDescription") or meta.get("og:description")
    return title, description


class FirecrawlClient:
    async def scrape_url(self, url: str) -> FirecrawlResult:
        if not settings.firecrawl_api_key:
            raise ValueError("FIRECRAWL_API_KEY não configurada")

        headers = {
            "Authorization": f"Bearer {settings.firecrawl_api_key}",
            "Content-Type": "application/json",
        }
        payload = {"url": url, "formats": ["markdown"]}

        async with httpx.AsyncClient(timeout=45.0) as client:
            response = await client.post(settings.firecrawl_api_url, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()

        markdown = (
            data.get("data", {}).get("markdown")
            or data.get("markdown")
            or data.get("content", {}).get("markdown")
            or ""
        )
        if not markdown.strip():
            raise ValueError("Firecrawl não retornou markdown para a URL")

        meta = data.get("data", {}).get("metadata", {}) or {}
        result_url = meta.get("sourceURL") or url
        title, description = _extract_meta(meta)
        return FirecrawlResult(url=result_url, markdown=markdown, title=title, description=description)


def extract_markdown_from_webhook(payload: dict) -> FirecrawlResult:
    url = payload.get("url") or payload.get("data", {}).get("url") or ""
    markdown = (
        payload.get("markdown")
        or payload.get("data", {}).get("markdown")
        or payload.get("content", {}).get("markdown")
        or ""
    )
    if not markdown and isinstance(payload.get("data"), list):
        pieces = [item.get("markdown", "") for item in payload["data"] if isinstance(item, dict)]
        markdown = "\n\n".join([p for p in pieces if p])

    meta = (
        payload.get("data", {}).get("metadata")
        if isinstance(payload.get("data"), dict)
        else None
    ) or payload.get("metadata") or {}
    title, description = _extract_meta(meta)
    return FirecrawlResult(url=url, markdown=markdown, title=title, description=description)
