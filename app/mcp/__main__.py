"""Entrypoint stdio — executado como `skill-rag-mcp`.

Para uso HTTP/SSE, o servidor é montado em /mcp pelo FastAPI principal
(ver `app/main.py`).
"""
from __future__ import annotations

from app.mcp.server import mcp


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
