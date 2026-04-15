from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.core.config import settings
from app.db.init_db import init_db
from app.services.storage import ensure_content_dirs
from app.web.router import router as web_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_content_dirs()
    init_db()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(router)
app.include_router(web_router)


@app.get("/", include_in_schema=False)
def root():
    from fastapi.responses import RedirectResponse

    return RedirectResponse(url="/ui/")
