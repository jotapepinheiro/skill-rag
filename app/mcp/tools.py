from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.rag import RagService

_rag_service: RagService | None = None


def _get_rag() -> RagService:
    global _rag_service
    if _rag_service is None:
        _rag_service = RagService()
    return _rag_service


def _evaluate_sufficiency(results: list[dict[str, Any]]) -> bool:
    if len(results) < settings.mcp_sufficient_min_results:
        return False
    if results[0]["score"] < settings.mcp_sufficient_min_score:
        return False
    return True


async def search(
    query: str,
    top_k: int = 5,
    source_types: list[str] | None = None,
) -> dict[str, Any]:
    """Busca semântica na base RAG local.

    Args:
        query: pergunta ou termos de busca em linguagem natural.
        top_k: número de chunks a retornar (1-20).
        source_types: filtro opcional por tipo de fonte (ex: ['local', 'firecrawl']).

    Returns:
        Dict com:
            results: lista de chunks {chunk_id, content, score, source_path, source_uri, exact_match}.
            total: total de resultados após deduplicação por documento.
            sufficient_context: bool indicando se o contexto é suficientemente relevante
                para fundamentar uma resposta; quando False o chamador deve pedir refinamento.
    """
    if not 1 <= top_k <= 20:
        raise ValueError("top_k deve estar entre 1 e 20")

    rag = _get_rag()
    with SessionLocal() as session:
        raw = await rag.semantic_search(
            session,
            query=query,
            top_k=top_k,
            source_types=source_types,
        )

    results = [
        {
            "chunk_id": r["chunk_id"],
            "content": r["content"],
            "score": round(r["score"], 4),
            "source_path": r["content_path"],
            "source_uri": r.get("source_uri"),
            "exact_match": r.get("exact_match", False),
        }
        for r in raw
    ]

    return {
        "query": query,
        "results": results,
        "total": len(results),
        "sufficient_context": _evaluate_sufficiency(raw),
    }


async def ask(
    query: str,
    skill_id: str,
    top_k: int = 5,
) -> dict[str, Any]:
    """Busca + síntese da resposta já com citações, escopada por skill.

    Args:
        query: pergunta do usuário em linguagem natural.
        skill_id: identificador da skill que está consumindo o RAG (ex: 'laura-copywriting').
        top_k: número de chunks de contexto a recuperar (1-20).

    Returns:
        Dict com:
            skill_id: id da skill repassado.
            answer: resposta sintetizada em pt-BR pelo provedor de LLM configurado.
            citations: lista de {source_path, source_uri, score} usadas na resposta.
            sufficient_context: bool indicando se havia contexto suficientemente relevante.
    """
    if not 1 <= top_k <= 20:
        raise ValueError("top_k deve estar entre 1 e 20")

    rag = _get_rag()
    with SessionLocal() as session:
        contexts = await rag.semantic_search(session, query=query, top_k=top_k)

    answer = await rag.answer_with_context(skill_id, query, contexts)

    citations = [
        {
            "source_path": c["content_path"],
            "source_uri": c.get("source_uri"),
            "score": round(c["score"], 4),
        }
        for c in contexts
    ]

    return {
        "skill_id": skill_id,
        "answer": answer,
        "citations": citations,
        "sufficient_context": _evaluate_sufficiency(contexts),
    }
