from app.clients.skillrag_adapter import SkillRagAdapter, SkillRagAdapterConfig


def run_existing_skill_flow() -> None:
    adapter = SkillRagAdapter(
        SkillRagAdapterConfig(
            base_url="http://localhost:8000",
            timeout_seconds=20,
            retries=3,
            backoff_seconds=0.5,
        )
    )

    if not adapter.healthcheck():
        raise RuntimeError("SkillRAG indisponível")

    # 1) Buscar contexto para a skill usar internamente.
    contexts = adapter.search(query="como funciona pgvector", top_k=5)
    print("Top contexto:", contexts[0] if contexts else None)

    # 2) Delegar resposta final para o serviço RAG.
    answer = adapter.ask(skill_id="minha-skill", query="Como funciona pgvector?")
    print("Resposta:", answer.get("answer"))
    print("Citações:", answer.get("citations"))


if __name__ == "__main__":
    run_existing_skill_flow()
