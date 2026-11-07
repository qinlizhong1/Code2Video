from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

GUI_DIR = Path(__file__).resolve().parent


def create_app() -> FastAPI:
    app = FastAPI(title="Code2Video GUI")

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    # API routers must be registered before the catch-all static mount (Starlette matches in order)
    app.mount("/", StaticFiles(directory=GUI_DIR / "static", html=True), name="static")
    return app


app = create_app()
