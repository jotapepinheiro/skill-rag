from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from app.mcp import tools

INSTRUCTIONS = (
    "Servidor MCP do skill-rag. Ferramentas disponíveis:\n"
    "- `search`: busca semântica bruta; retorna chunks com score e source_path.\n"
    "- `ask`: busca + síntese de resposta com citações, escopada por skill_id.\n"
    "\n"
    "Regras para o consumidor:\n"
    "1. Sempre consulte o RAG antes de responder.\n"
    "2. Se `sufficient_context=false`, responda com fallback transparente e peça refinamento.\n"
    "3. Nunca invente fatos fora dos `results`/`citations` retornados.\n"
    "4. Cite em `Fontes:` os `source_path` usados."
)

mcp = FastMCP(name="skill-rag", instructions=INSTRUCTIONS, streamable_http_path="/")

mcp.tool()(tools.search)
mcp.tool()(tools.ask)


def build_mcp_app():
    """ASGI app (Streamable HTTP) para mount em FastAPI."""
    return mcp.streamable_http_app()
