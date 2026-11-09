"""Manual workbench REST: hand-code cases under CASES/HAND (code_only 路线的 GUI 通道)."""

import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/api/manual", tags=["manual"])

NAME_RE = re.compile(r"^[A-Za-z0-9_\-一-鿿]{1,64}$")
ENGINES = ("manim", "blender", "remotion")


def _hand_root(request: Request) -> Path:
    return Path(request.app.state.cases_root) / "HAND"


def _case_dir(request: Request, name: str) -> Path:
    if not NAME_RE.match(name or ""):
        raise HTTPException(status_code=422, detail=f"非法 case 名: {name!r}")
    d = _hand_root(request) / name
    if not d.is_relative_to(_hand_root(request)):
        raise HTTPException(status_code=422, detail="路径越界")
    return d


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


@router.post("/cases", status_code=201)
def create_case(request: Request, body: dict):
    name = body.get("name")
    engine = body.get("engine", "manim")
    if not name or not NAME_RE.match(name):
        raise HTTPException(status_code=422, detail=f"非法 case 名: {name!r}")
    if engine not in ENGINES:
        raise HTTPException(status_code=422, detail=f"engine 必须是 {ENGINES}")
    d = _hand_root(request) / name
    if d.exists():
        raise HTTPException(status_code=409, detail=f"case 已存在: {name}")
    d.mkdir(parents=True)
    (d / "outline.json").write_text(
        json.dumps({"topic": name, "engine": engine}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"name": name, "path": str(d)}


def _summary(request: Request, d: Path) -> dict:
    name = d.name
    outline = _outline(d)
    bound = d / "narration_script.json"
    bound_topic = None
    if bound.exists():
        try:
            bound_topic = json.loads(bound.read_text(encoding="utf-8")).get("topic")
        except json.JSONDecodeError:
            pass
    return {
        "name": name,
        "engine": outline.get("engine", "manim"),
        "sections": len(_section_files(d)),
        "bound_topic": bound_topic,
        "silent": _first_glob(d, "*_silent.mp4"),
        "voiced": _first_glob(d, "*_voiced_subbed.mp4"),
    }


@router.get("/cases")
def list_cases(request: Request):
    root = _hand_root(request)
    if not root.exists():
        return []
    return [_summary(request, d) for d in sorted(p for p in root.iterdir() if p.is_dir())]


@router.get("/cases/{name}")
def case_detail(request: Request, name: str):
    d = _case_dir(request, name)
    if not d.exists():
        raise HTTPException(status_code=404, detail=f"case 不存在: {name}")
    info = _summary(request, d)
    info["sections"] = [
        {"id": p.stem, "file": p.name, "code": p.read_text(encoding="utf-8")}
        for p in _section_files(d)
    ]
    return info
