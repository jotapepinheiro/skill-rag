from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.core.config import settings
from app.db.init_db import init_db
from app.services.storage import ensure_content_dirs
from app.web.router import router as web_router

if settings.mcp_enabled:
    from app.mcp.server import build_mcp_app, mcp as mcp_server
else:
    build_mcp_app = None
    mcp_server = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_content_dirs()
    init_db()
    if settings.mcp_enabled and mcp_server is not None:
        async with mcp_server.session_manager.run():
            yield
    else:
        yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(router)
app.include_router(web_router)

if settings.mcp_enabled and build_mcp_app is not None:
    app.mount("/mcp", build_mcp_app())


@app.get("/", include_in_schema=False)
def root():
    from fastapi.responses import RedirectResponse

    return RedirectResponse(url="/ui/")
