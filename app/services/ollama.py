from __future__ import annotations

from typing import Any

import httpx

from app.core.config import settings


class OllamaClient:
    def __init__(self) -> None:
        self.base_url = settings.ollama_base_url.rstrip("/")

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        async with httpx.AsyncClient(timeout=60.0) as client:
            for text in texts:
                vector = await self._embed_one(client, text)
                vectors.append(vector)
        return vectors

    async def chat(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": settings.ollama_chat_model,
            "messages": messages,
            "stream": False,
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(f"{self.base_url}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()

        message = data.get("message") if isinstance(data, dict) else None
        if isinstance(message, dict) and isinstance(message.get("content"), str):
            return message["content"]

        fallback = data.get("response") if isinstance(data, dict) else None
        if isinstance(fallback, str):
            return fallback

        raise ValueError("Resposta inesperada do Ollama em /api/chat")

    async def _embed_one(self, client: httpx.AsyncClient, text: str) -> list[float]:
        payload = {"model": settings.ollama_embed_model, "input": text}

        # Endpoint novo.
        response = await client.post(f"{self.base_url}/api/embed", json=payload)
        if response.status_code >= 400:
            # Fallback para endpoint legado.
            legacy = await client.post(
                f"{self.base_url}/api/embeddings",
                json={"model": settings.ollama_embed_model, "prompt": text},
            )
            legacy.raise_for_status()
            return self._extract_embedding(legacy.json())

        response.raise_for_status()
        return self._extract_embedding(response.json())

    @staticmethod
    def _extract_embedding(payload: Any) -> list[float]:
        if not isinstance(payload, dict):
            raise ValueError("Payload inválido do Ollama")

        embeddings = payload.get("embeddings")
        if isinstance(embeddings, list) and embeddings:
            first = embeddings[0]
            if isinstance(first, list):
                return [float(x) for x in first]

        embedding = payload.get("embedding")
        if isinstance(embedding, list):
            return [float(x) for x in embedding]

        raise ValueError("Embedding não encontrado na resposta do Ollama")
