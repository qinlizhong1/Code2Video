"""Job endpoints: start pipeline/postprocess/regen, list, cancel, SSE stream."""

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from jobs import MutexHeldError

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


def _jobs(request: Request):
    return request.app.state.jobs


def _settings_voice(request: Request) -> str:
    """设置页音色(缺省晓晓);预合成与配音共用,否则预算与配音语速不一致。"""
    try:
        from routers.settings import _load_gui
        return _load_gui(request).get("tts_voice") or "zh-CN-XiaoxiaoNeural"
    except Exception:
        return "zh-CN-XiaoxiaoNeural"


def _resolve_case(request: Request, case_dir: str) -> str:
    """Resolve a case dir inside the CASES root; reject escapes."""
    root = Path(request.app.state.cases_root).resolve()
    p = (root / case_dir).resolve()
    if not p.is_relative_to(root):
        raise HTTPException(status_code=403, detail="路径越界")
    return str(p)


@router.post("/pipeline")
def start_pipeline(request: Request, body: dict):
    script = request.app.state.store_dir / body["script_name"]
    if not script.exists():
        raise HTTPException(status_code=404, detail=f"讲稿不存在: {body['script_name']}")
    prefix = body.get("prefix") or "GUI"
    feedback = body.get("feedback", True)
    engine = body.get("engine") or "manim"
    cmd = [
        request.app.state.venv_py, "agent.py",
        "--API", "claude",
        "--folder_prefix", prefix,
        "--script_file", str(script),
        "--parallel", "--no_assets",
        "--use_feedback" if feedback else "--no_feedback",
    ]
    if engine != "manim":
        cmd += ["--engine", engine]
    resolution = body.get("resolution") or "480p"
    if resolution != "480p":
        cmd += ["--resolution", resolution]
    effort = body.get("reasoning_effort") or "default"
    if effort != "default":
        cmd += ["--reasoning_effort", effort]
    voice = _settings_voice(request)
    if voice != "zh-CN-XiaoxiaoNeural":
        cmd += ["--tts_voice", voice]
    if body.get("lecture_panel"):
        cmd += ["--lecture_panel"]
    try:
        job_id = _jobs(request).start("pipeline", cmd, mutex="pipeline")
    except MutexHeldError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"job_id": job_id}


@router.post("/postprocess")
def start_postprocess(request: Request, body: dict):
    case = _resolve_case(request, body["case_dir"])
    tts_cache = str(Path(request.app.state.cases_root).parent / "tts_cache")
    cmd = [request.app.state.venv_py, "postprocess_voice.py", case, "--tts-cache", tts_cache]
    voice = _settings_voice(request)
    if voice != "zh-CN-XiaoxiaoNeural":
        cmd += ["--voice", voice]
    try:
        job_id = _jobs(request).start("postprocess", cmd, mutex="postprocess")
    except MutexHeldError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"job_id": job_id}


@router.post("/code_only")
def start_code_only(request: Request, body: dict):
    case = _resolve_case(request, body["case_dir"])
    case_path = Path(case)
    if not case_path.exists():
        raise HTTPException(status_code=404, detail=f"case 不存在: {body['case_dir']}")
    engine = "manim"
    resolution = "480p"
    outline = case_path / "outline.json"
    if outline.exists():
        try:
            data = json.loads(outline.read_text(encoding="utf-8"))
            engine = data.get("engine") or "manim"
            resolution = data.get("resolution") or "480p"
        except json.JSONDecodeError:
            pass
    cmd = [
        request.app.state.venv_py, "agent.py",
        "--code_only", "--case_dir", case,
        "--engine", engine,
    ]
    if resolution != "480p":
        cmd += ["--resolution", resolution]
    if body.get("force"):
        cmd += ["--force_code_render"]
    try:
        job_id = _jobs(request).start("code_only", cmd, mutex="pipeline")
    except MutexHeldError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"job_id": job_id}


@router.post("/retime")
def start_retime(request: Request, body: dict):
    case = _resolve_case(request, body["case_dir"])
    frames = ",".join(str(int(f)) for f in body["line_frames"])
    cmd = [
        request.app.state.venv_py, "agent.py",
        "--retime_section", body["section_id"],
        "--line_frames", frames,
        "--case_dir", case,
        "--engine", body.get("engine") or "manim",
    ]
    if body.get("lecture_panel"):
        cmd += ["--lecture_panel"]
    try:
        job_id = _jobs(request).start("retime", cmd, mutex="pipeline")
    except MutexHeldError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"job_id": job_id}


@router.post("/patch")
def start_patch(request: Request, body: dict):
    """B3 行块局部 patch:只重写指定问题行(依赖契约+回归检查兜底)。"""
    case = _resolve_case(request, body["case_dir"])
    cmd = [
        request.app.state.venv_py, "agent.py",
        "--patch_line", f"{body['section_id']}:{int(body['line_no'])}",
        "--case_dir", case,
        "--no_feedback",
    ]
    if body.get("lecture_panel"):
        cmd += ["--lecture_panel"]
    if body.get("instruction"):
        cmd += ["--instruction", str(body["instruction"])]
    try:
        job_id = _jobs(request).start("patch", cmd, mutex="pipeline")
    except MutexHeldError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"job_id": job_id}


@router.post("/regen")
def start_regen(request: Request, body: dict):
    case = _resolve_case(request, body["case_dir"])
    cmd = [
        request.app.state.venv_py, "agent.py",
        "--regen_section", body["section_id"],
        "--case_dir", case,
        "--no_feedback",
    ]
    if body.get("lecture_panel"):
        cmd += ["--lecture_panel"]
    if body.get("instruction"):
        cmd += ["--instruction", str(body["instruction"])]
    try:
        job_id = _jobs(request).start("regen", cmd, mutex="pipeline")
    except MutexHeldError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"job_id": job_id}


@router.get("")
def list_jobs(request: Request):
    return _jobs(request).list()


@router.get("/{job_id}")
def get_job(job_id: str, request: Request):
    job = _jobs(request).get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    return job


@router.post("/{job_id}/cancel")
def cancel_job(job_id: str, request: Request):
    ok = _jobs(request).cancel(job_id)
    return {"cancelled": ok}


@router.delete("/{job_id}")
def delete_job(job_id: str, request: Request):
    result = _jobs(request).remove(job_id)
    if result == "missing":
        raise HTTPException(status_code=404, detail="job not found")
    if result == "running":
        raise HTTPException(status_code=409, detail="任务运行中,请先取消再删除")
    return {"ok": True}


@router.get("/{job_id}/log")
def job_log(job_id: str, request: Request, n: int = 400):
    """轮询版日志尾巴:替代 SSE 长连接——应用层零长连接后,浏览器对 localhost
    的 6 连接槽不再被多标签页占满,刷新永远拿得到槽(根治"标签栏转圈")。"""
    from progress import parse_line
    mgr = _jobs(request)
    if not mgr.get(job_id):
        raise HTTPException(status_code=404, detail="job not found")
    out = []
    for line in mgr.log_tail(job_id, n):
        out.append({"log": line})
        ev = parse_line(line)
        if ev:
            out.append({"event": ev})
    return out


@router.get("/{job_id}/events")
def job_events(job_id: str, request: Request):
    mgr = _jobs(request)
    if not mgr.get(job_id):
        raise HTTPException(status_code=404, detail="job not found")

    def stream():
        for msg in mgr.events(job_id):
            yield f"data: {json.dumps(msg, ensure_ascii=False)}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")
