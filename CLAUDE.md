# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.
Sempre me responda em Portugues BR.

## Project

flui-skillrag is a FastAPI + Celery RAG service that ingests Markdown (local `content/` dir, Firecrawl webhook, or manual) and stores embeddings in PostgreSQL + pgvector. Skills query it via `/v1/search` or `/v1/skills/{skill_id}/ask`, or via the MCP server mounted at `/mcp` (Streamable HTTP) and exposed as `skill-rag-mcp` (stdio). Embeddings and chat can be served by either Ollama (default) or OpenAI.

## Common commands

Dev stack runs via Docker Compose against externally hosted Postgres and Redis (see `docker-compose.yml` — defaults point at `postgres.proxy-dev.orb.local` and `redis.proxy-dev.orb.local`).

```bash
make up              # build + start api and worker detached
make down            # stop
make logs-api        # tail API logs
make logs-worker     # tail worker logs
make health          # GET /v1/health
make scan-local      # POST /v1/ingestion/local/scan
make reindex-local   # same with force_reindex=true
make search q="..."  # POST /v1/search
make ask q="..." [SKILL_ID=...]   # POST /v1/skills/{skill_id}/ask
make check           # python3 -m compileall app tests
```

Override API port: `API_PORT=8010 docker compose up --build`.

Tests (pytest is a dev extra; install with `pip install -e '.[dev]'`):

```bash
pytest                         # full suite
pytest tests/test_chunking.py  # single file
pytest -k firecrawl            # single test by name
ruff check .                   # lint
```

Run API locally without Docker: `uvicorn app.main:app --reload`. Worker: `celery -A app.tasks.celery_app.celery_app worker -l info`.

## Architecture

Request lifecycle is split across a FastAPI API process and a Celery worker. Both share the same Postgres DB and the `app/` code; ingestion is always async via Redis broker.

- `app/main.py` — FastAPI app; `lifespan` calls `ensure_content_dirs()` and `init_db()` (SQLAlchemy `create_all`, no migration system — restart API to pick up model changes in `app/db/models.py`). When `MCP_ENABLED=true` (default), the MCP `session_manager` is started inside the lifespan and `build_mcp_app()` is mounted at `/mcp`.
- `app/mcp/server.py` — `FastMCP` server named `skill-rag`, expõe `search` e `ask` (definidas em `app/mcp/tools.py`) e envia `INSTRUCTIONS` com as regras de consumo (sempre consultar o RAG, tratar `sufficient_context=false`, não inventar fatos, citar `source_path`). `app/mcp/__main__.py` serve como entrypoint stdio via `skill-rag-mcp`. Sufficiency thresholds: `MCP_SUFFICIENT_MIN_RESULTS` e `MCP_SUFFICIENT_MIN_SCORE`.
- `app/api/routes.py` — all HTTP endpoints under `/v1`. Ingestion routes upsert a `Document`, create an `IngestionJob`, commit, then `process_ingestion_job.delay(job_id)`. Search/ask routes call `RagService` directly.
- `app/services/ingestion.py` — document dedup by `content_path` then by `content_hash` (SHA-256 of file bytes). Unchanged files are skipped unless `force_reindex=true`.
- `app/tasks/workers.py` — the one Celery task: load markdown, chunk via `chunk_markdown` (`chunk_size`/`chunk_overlap`/`min_chunk_chars` from settings), embed, delete+reinsert all `DocumentChunk` rows for the doc, mark job/document `completed` or `failed`. Validates embedding dimension against `settings.embedding_dimensions` before writing.
- `app/services/embeddings.py`, `ollama.py`, `rag.py` — provider-agnostic embedding/chat layer selected by `LLM_PROVIDER` (`ollama` | `openai`). When `openai` is selected but `OPENAI_API_KEY` is missing, a deterministic local fallback is used — useful for dev but will not match prod vectors.
- `app/services/firecrawl.py` — scrape client + `extract_markdown_from_webhook` tolerates markdown at `markdown`, `data.markdown`, etc.
- `app/services/storage.py` — `content/` filesystem layout, `firecrawl/` subdir for webhook dumps, SHA-256 hashing.
- `app/clients/skillrag_adapter.py` — ready-to-use HTTP client (`search` / `ask`) consumed by external skills; `examples/skill_adapter_example.py` demonstrates it.
- `app/core/config.py` — pydantic-settings; normalizes `postgresql://...?schema=X` URLs to `postgresql+psycopg://...?options=-csearch_path=X` because psycopg doesn't accept `schema` query param.

## Cross-cutting gotchas

- **Changing embedding provider/model/dimension requires reindexing.** After editing `LLM_PROVIDER`, `EMBEDDING_MODEL`/`OLLAMA_EMBED_MODEL`, or `EMBEDDING_DIMENSIONS`, run `make reindex-local`. The worker raises on dimension mismatch.
- Default `EMBEDDING_DIMENSIONS=768` matches `embeddinggemma:latest` (Ollama). Use `1536` for OpenAI `text-embedding-3-small`.
- No Alembic: schema changes in `app/db/models.py` take effect on API restart via `create_all` (additive only — destructive changes need manual SQL).
- Tests import from `app.*`; `pyproject.toml` sets `pythonpath = ["."]` so run pytest from repo root.
