"""Manual workbench REST: 代码工作台的全 case 视图(HAND 可结构操作,其余 case 只可改码)。"""

import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from scripts_store import InvalidScriptError, load_script

router = APIRouter(prefix="/api/manual", tags=["manual"])

NAME_RE = re.compile(r"^[A-Za-z0-9_\-一-鿿]{1,64}$")
ENGINES = ("manim", "blender", "remotion")
SID_RE = re.compile(r"^section_(\d+)$")
CASE_MARKERS = ("storyboard.json", "narration_script.json", "outline.json")


def _root(request: Request) -> Path:
    return Path(request.app.state.cases_root)


def _case_dir(request: Request, prefix: str, name: str) -> Path:
    if not NAME_RE.match(prefix or "") or not NAME_RE.match(name or ""):
        raise HTTPException(status_code=422, detail=f"非法 case 路径: {prefix}/{name}")
    d = _root(request) / prefix / name
    if not d.is_relative_to(_root(request)):
        raise HTTPException(status_code=422, detail="路径越界")
    return d


def _is_case_dir(d: Path) -> bool:
    return any((d / f).exists() for f in CASE_MARKERS) \
        or bool(list(d.glob("section_*.py"))) or bool(list(d.glob("section_*.tsx")))


def _iter_cases(request: Request) -> list:
    root = _root(request)
    if not root.exists():
        return []
    out = []
    for prefix_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        for d in sorted(p for p in prefix_dir.iterdir() if p.is_dir()):
            if _is_case_dir(d):
                out.append(d)
    return out


def _outline(d: Path) -> dict:
    p = d / "outline.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def _section_files(d: Path) -> list:
    files = sorted(list(d.glob("section_*.py")) + list(d.glob("section_*.tsx")),
                   key=lambda p: p.name)
    return sorted(files, key=lambda p: int(m.group(1)) if (m := re.search(r"(\d+)$", p.stem)) else 10 ** 9)


def _first_glob(d: Path, pattern: str):
    hits = sorted(d.glob(pattern))
    return str(hits[0]) if hits else None


def _summary(d: Path) -> dict:
    bound = d / "narration_script.json"
    bound_topic = None
    if bound.exists():
        try:
            bound_topic = json.loads(bound.read_text(encoding="utf-8")).get("topic")
        except json.JSONDecodeError:
            pass
    return {
        "prefix": d.parent.name,
        "name": d.name,
        "engine": _outline(d).get("engine", "manim"),
        "sections": len(_section_files(d)),
        "bound_topic": bound_topic,
        "silent": _first_glob(d, "*_silent.mp4"),
        "voiced": _first_glob(d, "*_voiced_subbed.mp4"),
        "structural": d.parent.name == "HAND",
    }


def _section_code_file(d: Path, engine: str, sid: str) -> Path:
    ext = ".tsx" if engine == "remotion" else ".py"
    return d / f"{sid}{ext}"


def _lint(code: str, sid: str) -> dict:
    n = SID_RE.match(sid).group(1)
    return {
        "scene_ok": f"Section{n}Scene" in code,
        "has_line_frames": "LINE_FRAMES" in code,
    }


def _template(engine: str, n: int) -> str:
    if engine == "remotion":
        return f'''import React from "react";
import {{ Composition, registerRoot }} from "remotion";
import {{ Teach, useTeach, Label }} from "./skeleton";

const LINES = ["第 {n} 节口播,替换为你的讲稿行"];
const LINE_FRAMES = [90];
const FRAME_END = 99;

const Section{n}Scene = () => {{
  useTeach(LINE_FRAMES);
  return (
    <Teach title="第 {n} 节" lines={{LINES}}>
      <Label x={{420}} y={{240}} text="第 {n} 节" />
    </Teach>
  );
}};

registerRoot(() => (
  <Composition id="Section{n}Scene" component={{Section{n}Scene}}
    width={{854}} height={{480}} fps={{15}} durationInFrames={{FRAME_END}} />
));
'''
    if engine == "blender":
        return f'''LINE_FRAMES = [90]
FRAME_END = 99

import math
import os
import bpy

scene = bpy.context.scene

cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
cam.location = (0, -6, 1)
cam.rotation_euler = (math.pi / 2, 0, 0)
scene.collection.objects.link(cam)
scene.camera = cam

txt = bpy.data.objects.new("Txt", bpy.data.curves.new("Txt", type="FONT"))
txt.data.body = "第 {n} 节"
txt.rotation_euler.x = math.pi / 2  # FONT 默认朝 +Z,正面相机必须翻转
txt.location = (0, 0, 1)
scene.collection.objects.link(txt)

out = "media/videos/section_{n}/480p15/Section{n}Scene.mp4"
os.makedirs(os.path.dirname(out), exist_ok=True)
scene.frame_start = 0
scene.frame_end = FRAME_END
scene.render.engine = "BLENDER_EEVEE"  # 5.x 引擎名无 _NEXT
scene.render.image_settings.media_type = "VIDEO"  # 必须先于 file_format
scene.render.image_settings.file_format = "FFMPEG"
scene.render.filepath = out
'''
    return f'''LINE_FRAMES = [90]
FRAME_END = 99

from manim import *


class Section{n}Scene(Scene):
    def construct(self):
        t = Text("第 {n} 节", font="PingFang SC", color="#FFD700")
        self.play(Write(t), run_time=1)
        self.wait(2)
'''


def _require_exists(d: Path):
    if not d.exists():
        raise HTTPException(status_code=404, detail=f"case 不存在: {d.parent.name}/{d.name}")


def _require_hand(d: Path):
    if d.parent.name != "HAND":
        raise HTTPException(status_code=403, detail="结构操作(加/删节/绑定)仅限 HAND case")


@router.post("/cases", status_code=201)
def create_case(request: Request, body: dict):
    name = body.get("name")
    engine = body.get("engine", "manim")
    if not name or not NAME_RE.match(name):
        raise HTTPException(status_code=422, detail=f"非法 case 名: {name!r}")
    if engine not in ENGINES:
        raise HTTPException(status_code=422, detail=f"engine 必须是 {ENGINES}")
    d = _root(request) / "HAND" / name
    if d.exists():
        raise HTTPException(status_code=409, detail=f"case 已存在: {name}")
    d.mkdir(parents=True)
    (d / "outline.json").write_text(
        json.dumps({"topic": name, "engine": engine}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"name": name, "path": str(d)}


@router.get("/cases")
def list_cases(request: Request):
    return [_summary(d) for d in _iter_cases(request)]


@router.get("/narrations")
def list_narrations(request: Request):
    out = []
    for d in _iter_cases(request):
        p = d / "narration_script.json"
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        out.append({
            "prefix": d.parent.name, "name": d.name,
            "topic": data.get("topic", d.name),
            "sections": len(data.get("sections", [])),
            "lines": sum(len(s.get("lines", [])) for s in data.get("sections", [])),
            "voiced": _first_glob(d, "*_voiced_subbed.mp4") is not None,
        })
    return out


@router.get("/cases/{prefix}/{name}")
def case_detail(request: Request, prefix: str, name: str):
    d = _case_dir(request, prefix, name)
    _require_exists(d)
    info = _summary(d)
    info["sections"] = [
        {"id": p.stem, "file": p.name, "code": p.read_text(encoding="utf-8")}
        for p in _section_files(d)
    ]
    return info


@router.get("/cases/{prefix}/{name}/narration")
def case_narration(request: Request, prefix: str, name: str):
    d = _case_dir(request, prefix, name)
    p = d / "narration_script.json"
    if not p.exists():
        raise HTTPException(status_code=404, detail="该 case 无讲稿快照")
    return json.loads(p.read_text(encoding="utf-8"))


@router.put("/cases/{prefix}/{name}/sections/{sid}")
def put_section(request: Request, prefix: str, name: str, sid: str, body: dict):
    d = _case_dir(request, prefix, name)
    _require_exists(d)
    if not SID_RE.match(sid):
        raise HTTPException(status_code=422, detail=f"非法节 id: {sid!r}(须形如 section_1)")
    code = body.get("code")
    if not isinstance(code, str):
        raise HTTPException(status_code=422, detail="code 必填")
    f = _section_code_file(d, _outline(d).get("engine", "manim"), sid)
    f.write_text(code, encoding="utf-8")
    return {"ok": True, "file": f.name, "lint": _lint(code, sid)}


@router.post("/cases/{prefix}/{name}/sections")
def add_section(request: Request, prefix: str, name: str):
    d = _case_dir(request, prefix, name)
    _require_exists(d)
    _require_hand(d)
    n = max((int(m.group(1)) for p in _section_files(d) if (m := SID_RE.match(p.stem))), default=0) + 1
    sid = f"section_{n}"
    engine = _outline(d).get("engine", "manim")
    f = _section_code_file(d, engine, sid)
    f.write_text(_template(engine, n), encoding="utf-8")
    # delete_section 会同步删 storyboard 条目,加节必须补回,否则 storyboard 空壳致 code_only 无节可渲
    sb = d / "storyboard.json"
    try:
        data = json.loads(sb.read_text(encoding="utf-8")) if sb.exists() else {"sections": []}
    except json.JSONDecodeError:
        data = {"sections": []}
    data.setdefault("sections", []).append(
        {"id": sid, "title": sid, "lecture_lines": [], "animations": []})
    sb.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"id": sid, "file": f.name}


@router.delete("/cases/{prefix}/{name}/sections/{sid}")
def delete_section(request: Request, prefix: str, name: str, sid: str):
    d = _case_dir(request, prefix, name)
    _require_exists(d)
    _require_hand(d)
    if not SID_RE.match(sid):
        raise HTTPException(status_code=422, detail=f"非法节 id: {sid!r}")
    removed = False
    for f in d.glob(f"{sid}.*"):
        f.unlink()
        removed = True
    if not removed:
        raise HTTPException(status_code=404, detail=f"节不存在: {sid}")
    sb = d / "storyboard.json"
    if sb.exists():
        try:
            data = json.loads(sb.read_text(encoding="utf-8"))
            data["sections"] = [s for s in data.get("sections", []) if s.get("id") != sid]
            sb.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except json.JSONDecodeError:
            pass
    return {"ok": True}


def _line_count_warnings(d: Path, sections: list) -> list:
    """软警告:讲稿行数 vs 代码 LINE_FRAMES 条数(无常量的自由代码不比对)。"""
    warnings = []
    for s in sections:
        code_file = _section_code_file(d, _outline(d).get("engine", "manim"), s["id"])
        if not code_file.exists():
            continue
        m = re.search(r"LINE_FRAMES\s*=\s*\[([^\]]*)\]", code_file.read_text(encoding="utf-8"))
        if not m:
            continue
        n_frames = len([x for x in m.group(1).split(",") if x.strip()])
        n_lines = len(s.get("lines", []))
        if n_frames != n_lines:
            warnings.append(f"{s['id']}: 讲稿 {n_lines} 行 vs LINE_FRAMES {n_frames} 条,行级时间轴将不对齐")
    return warnings


@router.post("/cases/{prefix}/{name}/bind")
def bind_script(request: Request, prefix: str, name: str, body: dict):
    d = _case_dir(request, prefix, name)
    _require_exists(d)
    _require_hand(d)
    script_name = body.get("script_name")
    try:
        script = load_script(Path(request.app.state.store_dir), script_name)
    except InvalidScriptError as e:
        raise HTTPException(status_code=422, detail=str(e))
    n_code = len(_section_files(d))
    n_script = len(script["sections"])
    if n_script != n_code:
        raise HTTPException(
            status_code=422,
            detail=f"讲稿 {n_script} 节 vs 代码 {n_code} 节,请先加/删节对齐后再绑定")
    (d / "narration_script.json").write_text(
        json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    (d / "storyboard.json").write_text(json.dumps(
        {"sections": [{"id": s["id"], "title": s.get("title", s["id"]),
                       "lecture_lines": s.get("lines", []), "animations": []}
                      for s in script["sections"]]},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "sections": n_script, "warnings": _line_count_warnings(d, script["sections"])}


@router.put("/cases/{prefix}/{name}/narration")
def put_narration(request: Request, prefix: str, name: str, body: dict):
    """编辑 case 讲稿快照(写 narration_script.json + 同步 storyboard 行/标题;改后需重新配音)。"""
    d = _case_dir(request, prefix, name)
    _require_exists(d)
    sections = body.get("sections")
    if not isinstance(sections, list) or not sections:
        raise HTTPException(status_code=422, detail="sections 必须为非空数组")
    for i, s in enumerate(sections):
        if not isinstance(s, dict) or not s.get("id") or not isinstance(s.get("lines"), list) \
                or not s["lines"] or not all(isinstance(l, str) and l.strip() for l in s["lines"]):
            raise HTTPException(status_code=422, detail=f"第 {i + 1} 节缺少 id 或存在空行")
    script = {"topic": body.get("topic") or name, "sections": sections}
    (d / "narration_script.json").write_text(
        json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    sb_path = d / "storyboard.json"
    if sb_path.exists():
        try:
            sb = json.loads(sb_path.read_text(encoding="utf-8"))
            for sec in sb.get("sections", []):
                hit = next((s for s in sections if s["id"] == sec.get("id")), None)
                if hit:
                    sec["title"] = hit.get("title", sec.get("title"))
                    sec["lecture_lines"] = hit["lines"]
            sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")
        except json.JSONDecodeError:
            pass
    warnings = _line_count_warnings(d, sections)
    # 逐行时长对账:行数匹配但 TTS 实测与代码预算偏差大 → 直接配音会行级错位(应 retime/重渲)
    try:
        from agent import narration_line_seconds
        for s in sections:
            code_file = _section_code_file(d, _outline(d).get("engine", "manim"), s["id"])
            if not code_file.exists():
                continue
            m = re.search(r"LINE_FRAMES\s*=\s*\[([^\]]*)\]", code_file.read_text(encoding="utf-8"))
            if not m:
                continue
            frames = [x for x in m.group(1).split(",") if x.strip()]
            if len(frames) != len(s["lines"]):
                continue
            secs = narration_line_seconds(s["lines"])
            for j, (f, sec_s) in enumerate(zip(frames, secs)):
                budget_s = int(f) / 15
                if abs(sec_s - budget_s) / max(sec_s, 0.1) > 0.25:
                    warnings.append(
                        f"{s['id']} 第{j + 1}行: 讲稿实测 {sec_s:.1f}s vs 代码预算 {budget_s:.1f}s,"
                        f"直接配音将错位,请 retime 或重渲该节")
    except Exception:
        pass
    return {"ok": True, "warnings": warnings}
