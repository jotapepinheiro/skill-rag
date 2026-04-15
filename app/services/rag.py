from __future__ import annotations

import json
from typing import Any

from openai import AsyncOpenAI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.embeddings import EmbeddingService
from app.services.ollama import OllamaClient


class RagService:
    def __init__(self) -> None:
        self.provider = settings.llm_provider
        self.embeddings = EmbeddingService()
        self.openai_client = (
            AsyncOpenAI(api_key=settings.openai_api_key)
            if self.provider == "openai" and settings.openai_api_key
            else None
        )
        self.ollama_client = OllamaClient() if self.provider == "ollama" else None

    @staticmethod
    def _vector_literal(vector: list[float]) -> str:
        return "[" + ",".join(f"{value:.8f}" for value in vector) + "]"

    EXACT_MATCH_BONUS = 0.07
    MAX_CHUNKS_PER_DOCUMENT = 2

    async def semantic_search(
        self,
        session: Session,
        *,
        query: str,
        top_k: int = 5,
        source_types: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        query_embedding = await self.embeddings.embed_query(query)
        vector_str = self._vector_literal(query_embedding)

        conditions = ""
        fetch_limit = max(top_k * 3, top_k + 5)
        params: dict[str, Any] = {
            "embedding": vector_str,
            "query": query,
            "fetch_limit": fetch_limit,
            "min_tokens": settings.search_min_tokens,
            "exact_bonus": self.EXACT_MATCH_BONUS,
        }
        if source_types:
            conditions = "AND d.source_type = ANY(:source_types)"
            params["source_types"] = source_types

        sql = text(
            f"""
            SELECT
                dc.id,
                dc.document_id,
                dc.chunk_text,
                dc.token_count,
                dc.metadata_json,
                d.source_type,
                d.source_uri,
                d.content_path,
                (lower(dc.chunk_text) LIKE '%' || lower(:query) || '%') AS exact_match,
                (1 - (dc.embedding <=> CAST(:embedding AS vector)))
                  + CASE
                      WHEN lower(dc.chunk_text) LIKE '%' || lower(:query) || '%' THEN :exact_bonus
                      ELSE 0
                    END AS score
            FROM document_chunks dc
            JOIN documents d ON d.id = dc.document_id
            WHERE dc.token_count >= :min_tokens {conditions}
            ORDER BY score DESC
            LIMIT :fetch_limit
            """
        )

        rows = session.execute(sql, params).mappings().all()

        per_document: dict[str, int] = {}
        results: list[dict[str, Any]] = []
        for row in rows:
            doc_id = str(row["document_id"])
            if per_document.get(doc_id, 0) >= self.MAX_CHUNKS_PER_DOCUMENT:
                continue
            per_document[doc_id] = per_document.get(doc_id, 0) + 1
            results.append(
                {
                    "chunk_id": str(row["id"]),
                    "document_id": doc_id,
                    "content": row["chunk_text"],
                    "token_count": row["token_count"],
                    "metadata": row["metadata_json"] if isinstance(row["metadata_json"], dict) else {},
                    "source_type": row["source_type"],
                    "source_uri": row["source_uri"],
                    "content_path": row["content_path"],
                    "exact_match": bool(row["exact_match"]),
                    "score": float(row["score"]),
                }
            )
            if len(results) >= top_k:
                break
        return results

    async def answer_with_context(self, skill_id: str, query: str, contexts: list[dict[str, Any]]) -> str:
        if not contexts:
            return "Não encontrei contexto relevante na base RAG para responder com segurança."

        compact_context = [
            {
                "source": ctx.get("source_uri") or ctx.get("content_path"),
                "score": round(ctx.get("score", 0.0), 4),
                "content": ctx.get("content", ""),
            }
            for ctx in contexts
        ]

        if self.provider == "ollama" and self.ollama_client is not None:
            prompt = (
                "Responda em pt-BR com objetividade usando somente o contexto fornecido. "
                "Se faltar contexto, diga explicitamente."
            )
            content = (
                f"skill_id: {skill_id}\n"
                f"pergunta: {query}\n"
                f"contexto_json: {json.dumps(compact_context, ensure_ascii=False)}"
            )
            return await self.ollama_client.chat(
                [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": content},
                ]
            )

        if self.openai_client is None:
            top = compact_context[0]
            return (
                f"[fallback local] Skill `{skill_id}` encontrou contexto em `{top['source']}`. "
                f"Trecho mais relevante: {top['content'][:600]}"
            )

        prompt = (
            "Responda em pt-BR com objetividade usando apenas o contexto fornecido. "
            "Se faltar contexto, diga explicitamente."
        )

        response = await self.openai_client.responses.create(
            model=settings.chat_model,
            input=[
                {"role": "system", "content": prompt},
                {
                    "role": "user",
                    "content": (
                        f"skill_id: {skill_id}\n"
                        f"pergunta: {query}\n"
                        f"contexto_json: {json.dumps(compact_context, ensure_ascii=False)}"
                    ),
                },
            ],
        )
        return response.output_text
