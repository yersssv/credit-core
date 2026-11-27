from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from scp import events
from scp.api.routes import router as api_router
from scp.config import settings
from scp.db import init_db
from scp.scoring.model import get_model
from scp.web.routes import router as web_router

WEB_DIR = Path(__file__).parent / "web"


@asynccontextmanager
async def lifespan(_):
    init_db()
    get_model()
    events.install_default_subscribers()
    yield


def create_app():
    app = FastAPI(
        title="Smart Credit Pipeline",
        version="0.3.0",
        lifespan=lifespan,
        description="Прототип цифрового кредитного конвейера для малого бизнеса (синтетические данные).",
    )
    app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, same_site="lax", https_only=settings.cookie_https_only)
    app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")
    app.include_router(api_router)
    app.include_router(web_router)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()
