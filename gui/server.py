import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

GUI_DIR = Path(__file__).resolve().parent
REPO_ROOT = GUI_DIR.parent
SRC_DIR = REPO_ROOT / "src"

# GUI 进程按需复用 src 的纯函数模块(如 timeline);append 避免遮蔽 gui 自身模块
if str(SRC_DIR) not in sys.path:
    sys.path.append(str(SRC_DIR))


def create_app(jobs=None, store_dir: Path = None, cases_root: Path = None) -> FastAPI:
    app = FastAPI(title="Code2Video GUI")

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    if jobs is None:
        from jobs import JobManager
        jobs = JobManager(
            venv_py=str(REPO_ROOT / ".venv" / "bin" / "python"),
            src_dir=str(SRC_DIR),
            state_path=SRC_DIR / "gui_state.json",
        )
        jobs.recover()
    app.state.jobs = jobs
    app.state.store_dir = Path(store_dir) if store_dir else SRC_DIR / "scripts"
    app.state.cases_root = Path(cases_root) if cases_root else SRC_DIR / "CASES"
    app.state.venv_py = str(REPO_ROOT / ".venv" / "bin" / "python")

    # API routers must be registered before the catch-all static mount (Starlette matches in order)
    from routers.cases import router as cases_router
    from routers.jobs import router as jobs_router
    from routers.manual import router as manual_router
    from routers.scripts import router as scripts_router
    from routers.settings import router as settings_router
    app.include_router(jobs_router)
    app.include_router(cases_router)
    app.include_router(manual_router)
    app.include_router(scripts_router)
    app.include_router(settings_router)

    # index.html 不带版本号,显式 no-cache 防浏览器缓存旧入口(前端更新后用户刷新即得)
    from fastapi.responses import FileResponse

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(GUI_DIR / "static" / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/", StaticFiles(directory=GUI_DIR / "static", html=True), name="static")
    return app


app = create_app()
