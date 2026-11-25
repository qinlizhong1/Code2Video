"""Narration script REST: library CRUD, draft generation jobs, TTS preview, paintability check."""

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from scripts_store import InvalidScriptError, delete_script, list_scripts, load_script, save_script
from tts_cache import synthesize

router = APIRouter(prefix="/api/scripts", tags=["scripts"])

TTS_CACHE_DIR = Path(__file__).resolve().parent.parent.parent / "src" / "tts_cache"
SECONDS_PER_SECTION = 33

PAINTABILITY_PROMPT = """你是教学视频讲稿审查员。判断下面讲稿的每一行是否是「可画出的视觉事件」:
句中必须有明确的视觉主体(箭头/方块/圆/数轴/表格等)和可观察的动作(出现/移动/变大/连线/高亮等);
纯抽象陈述(如「XX 非常重要」「XX 是 XX 的基础」)不可画。忽略语气词与美术质量。

讲稿:
{lines}

只输出 JSON 数组(长度等于行数,顺序一致):
[{{"idx": 0, "ok": true/false, "issue": "不可画原因(ok=true 留空)", "suggestion": "改成什么可视动作(ok=true 留空)"}}, ...]"""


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


@router.delete("/{filename}")
def del_script(filename: str, request: Request):
    try:
        existed = delete_script(_store(request), filename)
    except InvalidScriptError as e:
        raise HTTPException(status_code=422, detail=str(e))
    if not existed:
        raise HTTPException(status_code=404, detail=f"讲稿不存在: {filename}")
    return {"deleted": filename}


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


@router.post("/{name}/paintability")
def paintability(name: str, request: Request):
    try:
        script = load_script(_store(request), f"{name}.json")
    except InvalidScriptError as e:
        raise HTTPException(status_code=422, detail=str(e))
    rows = [(sec_i, l_i, l) for sec_i, sec in enumerate(script["sections"])
            for l_i, l in enumerate(sec["lines"])]
    numbered = "\n".join(f"  第{i + 1}行: {l}" for i, (_, _, l) in enumerate(rows))
    try:
        from gpt_request import request_claude_token  # src 模块延迟导入(sys.path 由 server 修)
        from utils import extract_json_from_markdown
        completion, _ = request_claude_token(PAINTABILITY_PROMPT.format(lines=numbered), max_tokens=4000)
        verdicts = json.loads(extract_json_from_markdown(completion.choices[0].message.content))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"体检调用失败: {e}")
    out = []
    for v in verdicts:
        i = int(v.get("idx", 0))
        if not 0 <= i < len(rows):
            continue
        item = {"idx": i, "line": rows[i][2], "ok": bool(v.get("ok"))}
        if not item["ok"]:
            item["issue"] = v.get("issue", "")
            item["suggestion"] = v.get("suggestion", "")
        out.append(item)
    return out
