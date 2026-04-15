from sqlalchemy import text

from app.core.config import settings
from app.db.models import Base
from app.db.session import engine


def init_db() -> None:
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        current_type = conn.execute(
            text(
                """
                SELECT format_type(a.atttypid, a.atttypmod) AS embedding_type
                FROM pg_attribute a
                JOIN pg_class c ON a.attrelid = c.oid
                JOIN pg_namespace n ON c.relnamespace = n.oid
                WHERE c.relname = 'document_chunks'
                  AND n.nspname = current_schema()
                  AND a.attname = 'embedding'
                  AND a.attnum > 0
                  AND NOT a.attisdropped
                """
            )
        ).scalar_one_or_none()

        expected_type = f"vector({settings.embedding_dimensions})"
        if current_type and current_type != expected_type:
            # Sem migração formal: garantimos consistência local do tipo do vetor.
            conn.execute(text("TRUNCATE TABLE document_chunks"))
            conn.execute(
                text(
                    f"ALTER TABLE document_chunks ALTER COLUMN embedding TYPE vector({settings.embedding_dimensions})"
                )
            )
