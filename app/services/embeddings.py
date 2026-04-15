from __future__ import annotations

import hashlib
import logging
import struct

from openai import AsyncOpenAI

from app.core.config import settings
from app.services.ollama import OllamaClient


class EmbeddingService:
    _warned_fallback = False

    def __init__(self) -> None:
        self._provider = settings.llm_provider
        self._openai_client = (
            AsyncOpenAI(api_key=settings.openai_api_key)
            if self._provider == "openai" and settings.openai_api_key
            else None
        )
        self._ollama_client = OllamaClient() if self._provider == "ollama" else None

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        if self._provider == "ollama" and self._ollama_client is not None:
            return await self._ollama_client.embed_texts(texts)

        if self._openai_client is None:
            if not EmbeddingService._warned_fallback:
                logging.getLogger(__name__).warning(
                    "Embeddings em modo fallback determinístico (sem semântica). "
                    "Configure OPENAI_API_KEY ou use LLM_PROVIDER=ollama."
                )
                EmbeddingService._warned_fallback = True
            return [self._deterministic_embedding(t) for t in texts]

        response = await self._openai_client.embeddings.create(model=settings.embedding_model, input=texts)
        return [item.embedding for item in response.data]

    async def embed_query(self, query: str) -> list[float]:
        vectors = await self.embed_texts([query])
        return vectors[0]

    def _deterministic_embedding(self, text: str) -> list[float]:
        raw = hashlib.sha256(text.encode("utf-8")).digest()
        vec: list[float] = []
        for i in range(settings.embedding_dimensions):
            seed = raw[i % len(raw)]
            packed = struct.unpack("b", bytes([seed]))[0]
            vec.append(packed / 128.0)
        return vec
