"""Narration script REST: library CRUD, draft generation jobs, TTS preview."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from scripts_store import InvalidScriptError, list_scripts, load_script, save_script
from tts_cache import synthesize

router = APIRouter(prefix="/api/scripts", tags=["scripts"])

TTS_CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "src" / "tts_cache"
SECONDS_PER_SECTION = 33


def _store(request: Request) -> Path:
    return Path(request.app.state.store_dir)


def _jobs(request: Request):
    return request.app.state.jobs


@router.get("")
def get_scripts(request: Request):
    return list_scripts(_store(request))


@router.get("/tts-preview")
def tts_preview(request: Request, text: str, voice: str = "zh-CN-XiaoxiaoNeural"):
    try:
        path = synthesize(text, voice, TTS_CACHE_DIR)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"TTS 失败: {e}")
    return FileResponse(path, media_type="audio/mpeg")


@router.get("/{filename}")
def get_script(filename: str, request: Request):
    try:
        return load_script(_store(request), filename)
    except InvalidScriptError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.put("/{name}")
def put_script(name: str, request: Request, data: dict):
    try:
        save_script(_store(request), name, data)
    except InvalidScriptError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"saved": f"{name}.json"}


def _gen_cmd(request: Request, topic: str, name: str, sections: int, audience: str, from_section: int | None):
    venv_py = request.app.state.venv_py
    out = _store(request) / f"{name}.json"
    cmd = [venv_py, "gen_script.py", topic, "-o", str(out),
           "--sections", str(sections), "--audience", audience]
    if from_section is not None:
        cmd += ["--from", str(from_section)]
    return cmd


@router.post("/generate")
def generate_draft(request: Request, body: dict):
    topic = body.get("topic")
    name = body.get("name")
    if not topic or not name:
        raise HTTPException(status_code=422, detail="topic 与 name 必填")
    sections = body.get("sections")
    if sections is None:
        minutes = body.get("minutes", 3)
        sections = max(1, round(minutes * 60 / SECONDS_PER_SECTION))
    audience = body.get("audience", "高中生及以上、具备基本函数与坐标系知识")
    cmd = _gen_cmd(request, topic, name, int(sections), audience, None)
    job_id = _jobs(request).start("script_gen", cmd, mutex=None)
    return {"job_id": job_id}


@router.post("/generate/resume")
def resume_draft(request: Request, body: dict):
    name = body.get("name")
    if not name:
        raise HTTPException(status_code=422, detail="name 必填")
    try:
        existing = load_script(_store(request), f"{name}.json")
    except InvalidScriptError as e:
        raise HTTPException(status_code=422, detail=str(e))
    sections = len(existing["sections"])
    audience = existing.get("target_audience", "高中生及以上")
    cmd = _gen_cmd(request, existing.get("topic", name), name, sections, audience, int(body["from_section"]))
    job_id = _jobs(request).start("script_gen", cmd, mutex=None)
    return {"job_id": job_id}
