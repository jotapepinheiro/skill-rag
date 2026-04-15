from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "flui-skillrag"
    app_env: str = "dev"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    database_url: str = "postgresql+psycopg://postgres:postgres@postgres:5432/skillrag"
    redis_url: str = "redis://redis:6379/0"

    content_dir: Path = Path("content")
    firecrawl_subdir: str = "firecrawl"

    llm_provider: str = "ollama"
    openai_api_key: str | None = None
    embedding_model: str = "text-embedding-3-small"
    chat_model: str = "gpt-4o-mini"
    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_embed_model: str = "embeddinggemma:latest"
    ollama_chat_model: str = "gemma3:1b"
    embedding_dimensions: int = 768
    chunk_size: int = 768
    chunk_overlap: int = 80
    min_chunk_chars: int = 40
    search_min_tokens: int = 10

    firecrawl_api_key: str | None = None
    firecrawl_api_url: str = "https://api.firecrawl.dev/v1/scrape"

    celery_task_always_eager: bool = Field(default=False)

    mcp_enabled: bool = True
    mcp_sufficient_min_results: int = 2
    mcp_sufficient_min_score: float = 0.5

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        # Permite receber URL padrão `postgresql://` e converter para driver explícito.
        if isinstance(value, str) and value.startswith("postgresql://"):
            value = value.replace("postgresql://", "postgresql+psycopg://", 1)

        if not isinstance(value, str):
            return value

        # Compatibilidade com URLs que usam `?schema=...` (não suportado pelo psycopg).
        # Convertemos para libpq `options=-csearch_path=...`.
        parsed = urlsplit(value)
        query_pairs = parse_qsl(parsed.query, keep_blank_values=True)

        schema_value: str | None = None
        options_indices: list[int] = []
        normalized_pairs: list[tuple[str, str]] = []

        for key, query_value in query_pairs:
            if key == "schema":
                schema_value = query_value
                continue
            if key == "options":
                options_indices.append(len(normalized_pairs))
            normalized_pairs.append((key, query_value))

        if schema_value:
            search_path_option = f"-csearch_path={schema_value}"
            if options_indices:
                option_key, option_value = normalized_pairs[options_indices[0]]
                merged_option = f"{option_value} {search_path_option}".strip()
                normalized_pairs[options_indices[0]] = (option_key, merged_option)
            else:
                normalized_pairs.append(("options", search_path_option))

            value = urlunsplit(
                (
                    parsed.scheme,
                    parsed.netloc,
                    parsed.path,
                    urlencode(normalized_pairs, doseq=True),
                    parsed.fragment,
                )
            )

        return value

    @field_validator("llm_provider", mode="before")
    @classmethod
    def normalize_llm_provider(cls, value: str) -> str:
        if isinstance(value, str):
            return value.strip().lower()
        return value


settings = Settings()
