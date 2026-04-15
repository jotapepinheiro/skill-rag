# flui-skillrag

Plataforma de Skills + RAG com ingestão de Markdown local e Firecrawl,
persistindo embeddings em PostgreSQL + pgvector.

## Stack

- FastAPI
- Celery + Redis
- PostgreSQL 18 + pgvector
- OpenAI ou Ollama (embeddings/chat)
- Firecrawl

## Endpoints

- `POST /v1/ingestion/local/scan`
- `POST /v1/ingestion/firecrawl/webhook`
- `POST /v1/ingestion/manual`
- `POST /v1/search`
- `POST /v1/skills/{skill_id}/ask`
- `GET /v1/documents`
- `GET /v1/jobs/{job_id}`
- `MCP` montado em `/mcp` (Streamable HTTP) quando `MCP_ENABLED=true`

## Servidor MCP

O skill-rag expõe um servidor MCP (Model Context Protocol) que permite a
clientes compatíveis (ex.: Claude Code, Claude Desktop) consultar a base RAG
como ferramentas nativas, sem precisar chamar a API HTTP manualmente.

Ferramentas expostas:

- `search(query, top_k=5, source_types=None)` — busca semântica bruta;
  retorna `results` (chunks com `score`, `source_path`, `source_uri`,
  `exact_match`), `total` e `sufficient_context`.
- `ask(query, skill_id, top_k=5)` — busca + síntese da resposta com
  citações, escopada por `skill_id`; retorna `answer`, `citations` e
  `sufficient_context`.

Heurística de `sufficient_context` (configurável via env):

- `MCP_SUFFICIENT_MIN_RESULTS` (padrão `2`)
- `MCP_SUFFICIENT_MIN_SCORE` (padrão `0.5`)

Desligar o servidor MCP: `MCP_ENABLED=false`.

### Modos de transporte

1. **Streamable HTTP** (recomendado para dev local, montado no próprio FastAPI):

   ```
   http://localhost:8000/mcp/
   ```

   Exemplo de configuração em um cliente MCP HTTP:

   ```json
   {
     "mcpServers": {
       "skill-rag": {
         "url": "http://localhost:8000/mcp/"
       }
     }
   }
   ```

2. **stdio** (para integração local com Claude Desktop/Code sem subir a API):

   ```bash
   pip install -e .
   skill-rag-mcp
   ```

   Configuração do cliente:

   ```json
   {
     "mcpServers": {
       "skill-rag": {
         "command": "skill-rag-mcp"
       }
     }
   }
   ```

### Contrato de uso pelas skills

O servidor envia `instructions` para o cliente com as regras de consumo:

1. Sempre consultar o RAG antes de responder.
2. Se `sufficient_context=false`, responder com fallback transparente e
   pedir refinamento.
3. Nunca inventar fatos fora dos `results`/`citations` retornados.
4. Citar em `Fontes:` os `source_path` utilizados.

## Executar com Docker

```bash
docker compose up --build
```

Se houver conflito da porta da API local:

```bash
API_PORT=8010 docker compose up --build
```

Observação: este `docker-compose` usa Postgres e Redis externos.
Padrão atual:

- Postgres:
  `postgresql://proxydev:proxydev@postgres.proxy-dev.orb.local:5432/skillrag?schema=public`
- Redis:
  `redis://:proxydev@redis.proxy-dev.orb.local:6379/3`

## Provider de LLM/Embeddings

- `LLM_PROVIDER=ollama` (padrão) usa Ollama local/remoto via `OLLAMA_BASE_URL`.
- `LLM_PROVIDER=openai` usa `OPENAI_API_KEY`.
- Ajuste `EMBEDDING_DIMENSIONS` conforme o provider/modelo:
  - `768` para `embeddinggemma:latest` (Ollama)
  - `1536` para `text-embedding-3-small` (OpenAI)
- Chunking padrão:
  - `CHUNK_SIZE=768`
  - `CHUNK_OVERLAP=80` (aplicado entre todos os chunks)
  - `MIN_CHUNK_CHARS=40` (descarta chunks curtos demais na indexação)
  - `SEARCH_MIN_TOKENS=10` (ignora chunks muito curtos na busca)

Exemplo com Ollama:

```bash
LLM_PROVIDER=ollama \
OLLAMA_BASE_URL=http://host.docker.internal:11434 \
OLLAMA_EMBED_MODEL=embeddinggemma:latest \
OLLAMA_CHAT_MODEL=gemma3:1b \
docker compose up --build
```

Observação: em `LLM_PROVIDER=ollama`, o `OPENAI_API_KEY` não é necessário.
Após trocar provider/modelo/dimensão de embedding, rode nova varredura
(`make scan-local`) para reindexar os chunks com os novos vetores.

## Schema do Banco

A API cria/atualiza as tabelas automaticamente no startup
usando SQLAlchemy `create_all`, sem fluxo de migração formal.

Se você alterar modelos em `app/db/models.py`, reinicie a API para
aplicar mudanças compatíveis automaticamente.

## Fluxo

1. Markdown entra por `content/` ou webhook/manual (Firecrawl).
2. Documento recebe hash e deduplicação.
3. Job é enfileirado.
4. Worker faz chunking + embeddings + upsert em `document_chunks`.
5. Skills consultam `/v1/search` ou `/v1/skills/{skill_id}/ask`.

## Exemplo rápido

```bash
curl -X POST http://localhost:8000/v1/ingestion/local/scan

curl -X POST http://localhost:8000/v1/search \
  -H 'content-type: application/json' \
  -d '{"query":"o que é ...", "top_k":5}'
```

## Adicionei arquivo em `content/`, e agora?

Fluxo recomendado depois de criar ou editar um `.md` na pasta `content/`:

1. Garanta que API e worker estão rodando.
2. Dispare a varredura local.
3. Confira o job de ingestão.
4. Valide a recuperação semântica.

Via Makefile:

```bash
make up
make scan-local
make search q="termo que existe no novo markdown"
```

Reindexação forçada (ex.: após trocar provider/modelo de embedding):

```bash
make reindex-local
```

Via API (curl):

```bash
curl -X POST http://localhost:8000/v1/ingestion/local/scan
```

Resposta esperada do scan:

- `queued_jobs > 0`: encontrou arquivo novo/alterado e enfileirou processamento.
- `queued_jobs = 0` e `skipped > 0`: não houve mudança (deduplicação por hash).

Para acompanhar um job específico:

```bash
curl http://localhost:8000/v1/jobs/<job_id>
```

Status esperados:

- `pending` -> `processing` -> `completed`
- Em caso de erro, `failed` com detalhe em `error`.

Para validar que o conteúdo foi indexado:

```bash
curl -X POST http://localhost:8000/v1/search \
  -H 'content-type: application/json' \
  -d '{"query":"termo do documento novo","top_k":5}'
```

Se retornar resultado com `content_path` do arquivo novo, a ingestão funcionou.

## Notebook de Desenvolvimento

- Playground pronto: `examples/skillrag_dev_playground.ipynb`
- Cobre healthcheck, ingestão local, consulta de jobs, busca semântica,
  ask da skill e listagem de documentos.

## Usando com Skill Pré-existente

Você pode integrar de duas formas:

1. Skill consulta contexto e monta a resposta localmente.

   ```bash
   curl -X POST http://localhost:8000/v1/search \
     -H 'content-type: application/json' \
     -d '{"query":"pergunta da skill", "top_k":5}'
   ```

2. Skill delega resposta completa para o serviço RAG.

   ```bash
   curl -X POST http://localhost:8000/v1/skills/minha-skill/ask \
     -H 'content-type: application/json' \
     -d '{"query":"pergunta da skill", "top_k":5}'
   ```

Exemplo de cliente Python para skill existente:

```python
import httpx


def ask_rag(skill_id: str, question: str) -> dict:
    resp = httpx.post(
        f"http://localhost:8000/v1/skills/{skill_id}/ask",
        json={"query": question, "top_k": 5},
        timeout=30.0,
    )
    resp.raise_for_status()
    return resp.json()
```

### Adapter pronto (recomendado)

Use o adapter reutilizável já incluso no projeto:
`app/clients/skillrag_adapter.py`.

Exemplo direto:

```python
from app.clients.skillrag_adapter import SkillRagAdapter, SkillRagAdapterConfig

adapter = SkillRagAdapter(
    SkillRagAdapterConfig(
        base_url="http://localhost:8000",
        timeout_seconds=20,
        retries=3,
        backoff_seconds=0.5,
    )
)

contexts = adapter.search("pergunta da skill", top_k=5)
response = adapter.ask("minha-skill", "pergunta da skill", top_k=5)
```

Exemplo executável completo:
`python examples/skill_adapter_example.py`

## Observações

- Se `LLM_PROVIDER=openai` e `OPENAI_API_KEY` não estiver definido,
  embeddings/resposta usam fallback local determinístico (útil para dev/testes).
- Webhook Firecrawl aceita payload com `markdown` em níveis diferentes
  (`markdown`, `data.markdown`, etc).
