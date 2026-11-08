"""Library endpoints: case list/detail, media streaming (Range), Finder reveal."""

import json
import subprocess
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

import cases as cases_mod

router = APIRouter(prefix="/api", tags=["cases"])


def _root(request: Request) -> Path:
    return Path(request.app.state.cases_root)


def _resolve_media(request: Request, rel: str) -> Path:
    root = _root(request).resolve()
    p = (root / rel).resolve()
    if not p.is_relative_to(root):
        raise HTTPException(status_code=403, detail="路径越界")
    if not p.is_file():
        raise HTTPException(status_code=404, detail="文件不存在")
    return p


def _resolve_case(request: Request, case_dir: str) -> Path:
    root = _root(request).resolve()
    p = (root / case_dir).resolve()
    if not p.is_relative_to(root):
        raise HTTPException(status_code=403, detail="路径越界")
    if not p.exists():
        raise HTTPException(status_code=404, detail="case 不存在")
    return p


_REVIEW_STATUSES = ("pending", "approved", "rejected")


@router.put("/cases/storyboard")
def put_storyboard(request: Request, body: dict):
    case = _resolve_case(request, body["case_dir"])
    section_id = body.get("section_id")
    patch = body.get("patch") or {}
    allowed = {"title", "animations", "review_status"}
    illegal = set(patch) - allowed
    if illegal:
        raise HTTPException(status_code=400, detail=f"不允许的字段: {sorted(illegal)}(行编辑请用讲稿工作台)")
    if "animations" in patch and (not isinstance(patch["animations"], list)
                                  or not all(isinstance(a, str) and a.strip() for a in patch["animations"])):
        raise HTTPException(status_code=400, detail="animations 必须为非空字符串数组")
    if "review_status" in patch and patch["review_status"] not in _REVIEW_STATUSES:
        raise HTTPException(status_code=400, detail=f"review_status 取值 {_REVIEW_STATUSES}")

    sb_path = case / "storyboard.json"
    data = json.loads(sb_path.read_text(encoding="utf-8"))
    for sec in data.get("sections", []):
        if sec.get("id") == section_id:
            sec.update(patch)
            sb_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            return {"ok": True, "section": sec}
    raise HTTPException(status_code=404, detail=f"storyboard 无 {section_id}")


@router.get("/cases")
def get_cases(request: Request):
    return cases_mod.list_cases(_root(request))


@router.get("/cases/detail")
def get_case_detail(request: Request, path: str):
    p = Path(path).resolve()
    if not p.is_relative_to(_root(request).resolve()):
        raise HTTPException(status_code=403, detail="路径越界")
    if not p.exists():
        raise HTTPException(status_code=404, detail="case 不存在")
    return cases_mod.case_detail(p)


@router.get("/cases/review")
def get_review_frames(request: Request, path: str, section: str):
    p = Path(path).resolve()
    if not p.is_relative_to(_root(request).resolve()):
        raise HTTPException(status_code=403, detail="路径越界")
    if not p.exists():
        raise HTTPException(status_code=404, detail="case 不存在")
    rows = cases_mod.extract_review_frames(p, section)
    if not rows:
        raise HTTPException(status_code=404, detail=f"未找到 {section} 的视频或讲稿行")
    return {"section": section, "rows": rows}


@router.get("/cases-media/{rel_path:path}")
def get_media(rel_path: str, request: Request):
    return FileResponse(_resolve_media(request, rel_path))


@router.post("/cases/reveal")
def reveal(request: Request, body: dict):
    p = Path(body["path"]).resolve()
    if not p.is_relative_to(_root(request).resolve()):
        raise HTTPException(status_code=403, detail="路径越界")
    subprocess.run(["open", "-R", str(p)])
    return {"revealed": str(p)}
